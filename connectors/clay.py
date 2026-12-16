"""Clay connector: people export -> one row per account. Standard library only.

Input shapes (columns case-insensitive):
  people level:  company, ch_number, name, title, email [, source, as_of]
  account level: company, ch_number, bid_team_headcount [, source, as_of]
Only bid titles count (enrichment.is_bid_role: BID_TITLE and a role word, not EXCLUDE_TITLE).
Output row: {company, ch_number, bid_team_headcount, contacts:[{name,title,email}], source, as_of}.

Live: Clay has no public read API on low plans. Live mode is only a webhook-table pull:
set CLAY_API_KEY and CLAY_TABLE_URL (the table's HTTP endpoint). Otherwise use --csv <export>.
"""
import datetime as dt
import sys

from . import base
from .base import ConnectorError, to_int

sys.path.insert(0, str(base.DEMO))
import enrichment  # noqa: E402

NAME = "clay"
KEY = "CLAY_API_KEY"
URL_VAR = "CLAY_TABLE_URL"


def aggregate(rows, default_source, today=None):
    """People- or account-level rows -> per-account rows. Shared with salesnav."""
    today = today or dt.date.today().isoformat()
    acc = {}
    for r in rows:
        r = {(k or "").strip().lower(): (str(v) if v is not None else "").strip() for k, v in r.items()}
        company = r.get("company", "")
        if not company:
            continue
        ch = enrichment.norm_ch(r.get("ch_number", ""))
        key = ("ch", ch) if ch else ("name", enrichment.norm(company))
        e = acc.setdefault(key, {"company": company, "ch_number": ch, "given": None, "contacts": [],
                                 "source": r.get("source") or default_source, "as_of": ""})
        if r.get("source", "").upper().startswith("SAMPLE"):
            e["source"] = "SAMPLE"
        if r.get("as_of", "") > e["as_of"]:
            e["as_of"] = r["as_of"]
        if r.get("bid_team_headcount", "") != "":
            e["given"] = to_int(r["bid_team_headcount"])
        title = r.get("title", "")
        if title and enrichment.is_bid_role(title):
            e["contacts"].append({"name": r.get("name", ""), "title": title, "email": r.get("email", "")})
    out = []
    for e in acc.values():
        n = e["given"] if e["given"] is not None else len(e["contacts"])
        out.append({"company": e["company"], "ch_number": e["ch_number"], "bid_team_headcount": n,
                    "contacts": e["contacts"], "source": e["source"], "as_of": e["as_of"] or today})
    return out


def make_client(transport=None):
    url, key = base.env(URL_VAR), base.env(KEY)
    if not (url and key):
        return None
    return base.Http(url, headers={"x-clay-webhook-auth": key}, secret=[key, url], transport=transport)


def fetch(sample=False, client=None, path=None):
    if path:
        return aggregate(base.read_csv(path), NAME)
    if sample:
        return aggregate(base.load_sample(NAME), NAME)
    client = client or make_client()
    if client is None:
        if not base.env(KEY):
            return aggregate(base.load_sample(NAME), NAME)
        raise ConnectorError("Clay has no public read API: set %s for a webhook-table pull, or use --csv <export>" % URL_VAR)
    payload = client.request("GET", "")
    items = payload.get("rows", []) if isinstance(payload, dict) else payload
    return aggregate(items, NAME)


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
