"""Tussell connector: tender activity per supplier. Standard library only.

Row: {company, ch_number, est_bids_tussell (tenders entered, last 12 months), frameworks_held,
framework_expiry (earliest ISO date), source, as_of}.
Main route: --csv <export from the Tussell portal>. Header names vary by export, so common variants are
accepted, case-insensitive (see ALIASES). Tussell sells its API by quote, so there is no public spec:
live (key TUSSELL_API_KEY + TUSSELL_API_URL, the endpoint they give you) does GET <url> with a bearer key and
expects {"suppliers":[...]} or a plain list with the same column names as the CSV. Both are assumptions to
confirm against the quoted API docs. No key and no --csv -> sample.
"""
import datetime as dt
import re
import sys

from . import base
from .base import ConnectorError, to_int

NAME = "tussell"
KEY = "TUSSELL_API_KEY"
URL_VAR = "TUSSELL_API_URL"

ALIASES = {
    "company": ("company", "supplier name", "supplier", "company name", "organisation", "organisation name"),
    "ch_number": ("ch_number", "companies house number", "company number", "companies house no",
                  "companies house id", "registration number", "ch number"),
    "est_bids_tussell": ("est_bids_tussell", "tenders_entered_12m", "tenders bid (12m)", "tenders entered (12m)",
                         "tenders entered", "tenders bid", "bids (12m)", "bids 12m"),
    "frameworks_held": ("frameworks_held", "frameworks held", "frameworks", "number of frameworks", "framework count"),
    "framework_expiry": ("framework_expiry", "framework expiry", "earliest framework expiry", "next framework expiry",
                         "framework end date", "earliest framework end date"),
    "as_of": ("as_of", "as of", "export date", "date"),
    "source": ("source",),
}
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y", "%Y/%m/%d")


def pick(row, field, aliases=None):
    """First non-empty value among the header variants for `field` (row keys already lower-case)."""
    for a in (aliases or ALIASES)[field]:
        v = row.get(a)
        if v not in (None, ""):
            return str(v).strip()
    return ""


def norm_ch(v):
    v = str(v or "").strip().replace(" ", "")
    return v.zfill(8) if v.isdigit() else v.upper()


def parse_date(s):
    s = str(s or "").strip()
    if len(s) > 10 and s[:4].isdigit() and s[4] == "-":
        s = s[:10]
    for f in DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            continue
    return None


def earliest_date(v):
    """Earliest ISO date in a value that may hold several dates separated by ; , or |. '' if none parse."""
    ds = [d for d in (parse_date(p) for p in re.split(r"[;|]", str(v or ""))) if d]
    return min(ds).isoformat() if ds else ""


def count_frameworks(v):
    """A number, or a list of framework names separated by ; or |."""
    v = str(v or "").strip()
    if not v:
        return 0
    if re.fullmatch(r"[\d,\.]+", v):
        return to_int(v)
    return len([p for p in re.split(r"[;|]", v) if p.strip()])


def aggregate(items, name=NAME, aliases=None, today=None):
    today = today or dt.date.today().isoformat()
    acc = {}
    for r in items:
        r = {(k or "").strip().lower(): (str(v) if v is not None else "").strip() for k, v in r.items()}
        company = pick(r, "company", aliases)
        if not company:
            continue
        ch = norm_ch(pick(r, "ch_number", aliases))
        e = acc.setdefault(ch or company.lower(), {"company": company, "ch_number": ch, "bids": 0, "fw": 0,
                                                   "exp": "", "source": pick(r, "source", aliases) or name, "as_of": ""})
        if pick(r, "source", aliases).upper().startswith("SAMPLE"):
            e["source"] = "SAMPLE"
        e["bids"] += to_int(pick(r, "est_bids_tussell", aliases))
        e["fw"] += count_frameworks(pick(r, "frameworks_held", aliases))
        exp = earliest_date(pick(r, "framework_expiry", aliases))
        if exp and (not e["exp"] or exp < e["exp"]):
            e["exp"] = exp
        d = parse_date(pick(r, "as_of", aliases))
        if d:
            e["as_of"] = max(e["as_of"], d.isoformat())
    return [{"company": e["company"], "ch_number": e["ch_number"], "est_bids_tussell": e["bids"],
             "frameworks_held": e["fw"], "framework_expiry": e["exp"], "source": e["source"],
             "as_of": e["as_of"] or today} for e in acc.values()]


def make_client(transport=None, key_var=KEY, url_var=URL_VAR):
    key = base.env(key_var)
    if not key:
        return None
    url = base.env(url_var)
    if not url:
        raise ConnectorError("%s is set but %s is not: put the endpoint from the quote in connectors/.env" % (key_var, url_var))
    return base.Http(url, headers={"Authorization": "Bearer " + key}, secret=key, transport=transport)


def fetch_with(name, aliases, key_var, url_var, sample=False, client=None, path=None):
    if path:
        return aggregate(base.read_csv(path), name, aliases)
    if sample:
        return aggregate(base.load_sample(name), name, aliases)
    client = client or make_client(key_var=key_var, url_var=url_var)
    if client is None:
        return aggregate(base.load_sample(name), name, aliases)
    payload = client.request("GET", "")
    items = payload.get("suppliers", payload.get("results", [])) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ConnectorError("%s: unexpected response shape" % name)
    return aggregate(items, name, aliases)


def fetch(sample=False, client=None, path=None):
    return fetch_with(NAME, ALIASES, KEY, URL_VAR, sample, client, path)


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
