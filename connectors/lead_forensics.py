"""Lead Forensics connector: website visits -> one row per company. Standard library only.

Row: {company, ch_number, site_visits_30d, pricing_page_visit 0/1, source, as_of}.
Live (key LEAD_FORENSICS_KEY): GET /visits?days=30 with a bearer key. The endpoint path and the
response shape ({"visits":[{company, ch_number, page_url, visits}]}) are assumptions to confirm
against the account's API docs. CSV (--csv) accepts per-visit rows (company, page_url) or
pre-counted rows (company, site_visits_30d, pricing_page_visit). No key -> sample.
"""
import datetime as dt
import sys

from . import base
from .base import ConnectorError, to_int

NAME = "lead_forensics"
KEY = "LEAD_FORENSICS_KEY"
BASE_URL = "https://api.leadforensics.com/v1"


def aggregate(items, today=None):
    today = today or dt.date.today().isoformat()
    acc = {}
    for r in items:
        r = {(k or "").strip().lower(): (str(v) if v is not None else "").strip() for k, v in r.items()}
        company = r.get("company", "")
        if not company:
            continue
        key = r.get("ch_number") or company.lower()
        e = acc.setdefault(key, {"company": company, "ch_number": r.get("ch_number", ""), "n": 0, "pricing": 0,
                                 "source": r.get("source") or NAME, "as_of": ""})
        if r.get("source", "").upper().startswith("SAMPLE"):
            e["source"] = "SAMPLE"
        e["n"] += to_int(r.get("site_visits_30d") or r.get("visits") or 1, 1)
        if to_int(r.get("pricing_page_visit")) or "pricing" in r.get("page_url", "").lower():
            e["pricing"] = 1
        e["as_of"] = max(e["as_of"], r.get("as_of", ""))
    return [{"company": e["company"], "ch_number": e["ch_number"], "site_visits_30d": e["n"],
             "pricing_page_visit": e["pricing"], "source": e["source"], "as_of": e["as_of"] or today}
            for e in acc.values()]


def make_client(transport=None):
    key = base.env(KEY)
    if not key:
        return None
    return base.Http(BASE_URL, headers={"Authorization": "Bearer " + key}, secret=key, transport=transport)


def fetch(sample=False, client=None, path=None):
    if path:
        return aggregate(base.read_csv(path))
    if sample:
        return aggregate(base.load_sample(NAME))
    client = client or make_client()
    if client is None:
        return aggregate(base.load_sample(NAME))
    payload = client.request("GET", "/visits", params={"days": 30})
    items = payload.get("visits", []) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise ConnectorError("lead_forensics: unexpected response shape")
    return aggregate(items)


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=True)


if __name__ == "__main__":
    sys.exit(main())
