"""Reed jobs connector: bid-team job ads per employer. Standard library only.

Row: {company, hiring_bid_roles_90d (unique jobIds posted in the last 90 days), titles, source, as_of}.
Live (key REED_API_KEY): GET https://www.reed.co.uk/api/1.0/search?keywords=...&resultsToTake=100&resultsToSkip=N,
HTTP Basic auth, key as username, blank password. Searches: bid writer, bid manager, bid coordinator, tender
writer; pages of 100 until a short page, max 5 pages per keyword. Keeps jobs whose jobTitle passes
enrichment.is_bid_role. Recruitment agencies post for clients, so employers whose name has recruitment,
recruiting, resourcing, staffing or talent are dropped; the count goes to stderr as "dropped_agency=N".
Job `date` is dd/mm/yyyy. No --csv route. No key -> sample.
NOTE: check the Reed API terms before commercial use (this is a jobseeker API, not licensed for resale).
"""
import base64
import datetime as dt
import re
import sys


from . import base
from .base import ConnectorError
import enrichment  # noqa: E402 (base puts the demo folder on sys.path)

NAME = "reed_jobs"
KEY = "REED_API_KEY"
BASE_URL = "https://www.reed.co.uk/api/1.0"
KEYWORDS = ("bid writer", "bid manager", "bid coordinator", "tender writer")
PAGE = 100
MAX_PAGES = 5
WINDOW_DAYS = 90
SAMPLE_TODAY = dt.date(2026, 12, 10)  # sample dates are fixed, so age them from this day
AGENCY = re.compile(r"\b(recruitment|recruiting|resourcing|staffing|talent)\b", re.I)
LAST_DROPPED_AGENCY = 0


def parse_date(s):
    s = str(s or "").strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s[:10], f).date()
        except ValueError:
            continue
    return None


def is_agency(name):
    return bool(AGENCY.search(name or ""))


def aggregate(jobs, today=None, as_of=None):
    """Group bid-role jobs by employer. Returns (rows, dropped_agency_count)."""
    today = today or dt.date.today()
    cutoff = today - dt.timedelta(days=WINDOW_DAYS)
    groups, agencies, seen = {}, set(), set()
    for j in jobs:
        emp = str(j.get("employerName") or "").strip()
        title = str(j.get("jobTitle") or "").strip()
        if not emp or not enrichment.is_bid_role(title):
            continue
        if is_agency(emp):
            agencies.add(emp.lower())
            continue
        d = parse_date(j.get("date"))
        jid = str(j.get("jobId") or "")
        if d is None or d < cutoff or d > today or (jid and jid in seen):
            continue
        if jid:
            seen.add(jid)
        g = groups.setdefault(emp.lower(), {"company": emp, "n": 0, "titles": set(), "source": NAME})
        g["n"] += 1
        g["titles"].add(title)
        if str(j.get("source", "")).upper().startswith("SAMPLE"):
            g["source"] = "SAMPLE"
    rows = [{"company": g["company"], "hiring_bid_roles_90d": g["n"], "titles": sorted(g["titles"]),
             "source": g["source"], "as_of": as_of or today.isoformat()} for g in groups.values()]
    return rows, len(agencies)


def make_client(transport=None):
    key = base.env(KEY)
    if not key:
        return None
    token = base64.b64encode((key + ":").encode()).decode()
    return base.Http(BASE_URL, headers={"Authorization": "Basic " + token}, secret=key, transport=transport)


def search_all(client, keywords=KEYWORDS):
    jobs = []
    for kw in keywords:
        skip = 0
        for _ in range(MAX_PAGES):
            payload = client.request("GET", "/search", params={"keywords": kw, "resultsToTake": PAGE, "resultsToSkip": skip})
            res = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(res, list):
                raise ConnectorError("reed_jobs: unexpected response shape")
            jobs.extend(res)
            skip += len(res)
            if len(res) < PAGE or skip >= int(payload.get("totalResults") or 0):
                break
    return jobs


def fetch(sample=False, client=None, path=None):
    global LAST_DROPPED_AGENCY
    if sample:
        rows, dropped = aggregate(base.load_sample(NAME), today=SAMPLE_TODAY, as_of="2026-12-10")
    else:
        client = client or make_client()
        if client is None:
            rows, dropped = aggregate(base.load_sample(NAME), today=SAMPLE_TODAY, as_of="2026-12-10")
        else:
            rows, dropped = aggregate(search_all(client))
    LAST_DROPPED_AGENCY = dropped
    print("%s: dropped_agency=%d" % (NAME, dropped), file=sys.stderr)
    return rows


def main(argv=None):
    return base.cli(NAME, fetch, sys.argv[1:] if argv is None else argv, key=KEY, csv_ok=False)


if __name__ == "__main__":
    sys.exit(main())
