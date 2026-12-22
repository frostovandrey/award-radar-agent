#!/usr/bin/env python3
"""Data layer: gzip JSON cache of OCDS releases (Find a Tender = fts, Contracts Finder = cf), incremental refresh,
history backfill, open tenders. Standard library only. Only reads public APIs, sends nothing.

Cache: cache/{fts,cf}_{award,tender}.json.gz  = {release id: release}, newer release for the same id wins.
Coverage: cache/coverage.json = {"fts_award": "YYYY-MM-DD", ...} earliest day already asked for (so empty days are not refetched).
Public: refresh(), load_awards(days), load_open_tenders(now)."""
import contextlib, gzip, http.client, json, os, re, sys, time, urllib.request, urllib.error
import zlib
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.environ.get("GTM_CACHE_DIR") or os.path.join(HERE, "cache")  # override for tests
FTS_BASE = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
CF_BASE = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"
FTS_URL = "https://www.find-tender.service.gov.uk/Notice/{}"
CF_URL = "https://www.contractsfinder.service.gov.uk/Notice/{}"
NAMES = {"fts": "Find a Tender", "cf": "Contracts Finder"}
SLICE_DAYS = 7           # one question covers a week; if the answer looks cut short, fetch_slice asks for smaller pieces
PAGE = 100               # notices on a full page
SMALLEST = timedelta(seconds=1)  # a question is halved down to this before giving up
OVERLAP_DAYS = 2         # incremental refresh restarts this many days before the newest cached release
TENDER_DAYS = 60

def log(*a): print(*a, file=sys.stderr, flush=True)

def pdate(s):
    try: return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception: return None

# ---------- http ----------
def _retry_after(e):
    v = e.headers.get("Retry-After", "10")
    try: return max(int(v), 1)
    except ValueError:
        try: return max(int((parsedate_to_datetime(v) - datetime.now(timezone.utc)).total_seconds()), 1)
        except Exception: return 10

MAX_WAITS = 30           # rate-limit pauses for one page (the site asks for 2 minutes each) before giving up

def get(url, tries=7):
    """One page. A rate limit (429) is a pause, not a failure; errors, cut-off and garbled answers are retried for about two minutes."""
    i = waits = 0
    while i < tries:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "award-radar-agent"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and waits < MAX_WAITS:
                waits += 1; wait = _retry_after(e); log(f"429, waiting {wait}s"); time.sleep(wait + 1); continue
            if e.code < 500 and e.code != 429: raise
            log(f"HTTP {e.code}, backoff {2 ** i}s")
        except (OSError, http.client.HTTPException, ValueError) as e:  # no connection, timeout, half a page, not JSON
            log(f"{type(e).__name__}, backoff {2 ** i}s")
        time.sleep(2 ** i); i += 1
    raise RuntimeError("fetch failed: " + url)

def paged(url, max_pages, label):
    """All pages of one question. Returns (releases, True if there was more). The "next" link can lead round in circles for ever:
    a page with a next link and not one new notice counts as "there was more", so the caller asks again in smaller pieces.
    So does a full last page without a next link: both sites sometimes stop there although more notices exist, and say nothing."""
    rels, pages, seen, full = [], 0, set(), False
    while url and pages < max_pages:
        d = get(url); pages += 1
        if not isinstance(d, dict) or not isinstance(d.get("releases"), list): raise RuntimeError(f"unexpected answer without a list of notices: {url}")  # an error text must not pass as "no notices"
        part = d["releases"]; ids = {r.get("id") for r in part}
        url = (d.get("links") or {}).get("next")
        circle = bool(url) and ids <= seen; full = len(part) >= PAGE
        rels += part; seen |= ids
        log(f"{label} page {pages}: {len(seen)} releases" + (", the site repeats itself" if circle else ", stops at a full page" if full and not url else ""))
        time.sleep(0.5)
        if circle: break
    return rels, bool(url) or full

# ---------- store ----------
def _path(src, stage): return os.path.join(CACHE, f"{src}_{stage}.json.gz")

def _read_gz(p):
    try:
        with gzip.open(p, "rt", encoding="utf-8") as f: return json.load(f)
    except (OSError, EOFError, ValueError, zlib.error) as e:
        raise RuntimeError(f"saved notices are damaged: cache/{os.path.basename(p)} ({type(e).__name__}). Rename that file and run again: "
                           "it downloads the 12 months of that source once more")

@contextlib.contextmanager
def only_one(path, what):
    """Hold a lock file while a run is going. The system frees it when the process ends, even after a crash."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a+")
    try:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"Another {what} is already running. Nothing was changed: wait until it ends.")
        yield
    finally: f.close()

def _write_gz(p, obj):
    os.makedirs(CACHE, exist_ok=True)
    tmp = p + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as f: json.dump(obj, f)
    os.replace(tmp, p)

def _coverage():
    p = os.path.join(CACHE, "coverage.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

def _save_coverage(c):
    json.dump(c, open(os.path.join(CACHE, "coverage.json"), "w", encoding="utf-8"), indent=1)

def load_store(src, stage):
    """{release id: release}. Awards are migrated once from the v1 cache files if the new file does not exist."""
    p = _path(src, stage)
    if os.path.exists(p): return _read_gz(p)
    old = os.path.join(CACHE, "releases.json" if src == "fts" else "cf_releases.json")
    if stage == "award" and os.path.exists(old):
        store = {}
        merge_into(store, json.load(open(old, encoding="utf-8")))
        _write_gz(p, store); log(f"migrated {len(store)} releases from {os.path.basename(old)} to {os.path.basename(p)}")
        return store
    return {}

def merge_into(store, rels):
    """Newer release (by date) wins for the same id. Returns number of ids added or replaced."""
    n = 0
    for r in rels:
        rid = r.get("id")
        if rid is None: continue
        old = store.get(rid)
        if old is None or (r.get("date") or "") >= (old.get("date") or ""):
            store[rid] = r; n += 1
    return n

def date_range(store):
    ds = [d for d in (pdate(r.get("date")) for r in store.values()) if d]
    return (min(ds), max(ds)) if ds else (None, None)

# ---------- fetching ----------
def fetch_slice(src, stage, a, b, max_pages):
    """Every notice between a and b. If the site does not come to an end, or may have stopped early, the two halves are asked for separately."""
    base, word = (FTS_BASE, "updated") if src == "fts" else (CF_BASE, "published")
    url = f"{base}?{word}From={a:%Y-%m-%dT%H:%M:%S}&{word}To={b:%Y-%m-%dT%H:%M:%S}&stages={stage}&limit={PAGE}"
    rels, more = paged(url, max_pages, f"{src.upper()} {stage} {a:%m-%d %H:%M}")
    if not more: return rels
    if b - a <= SMALLEST:
        raise RuntimeError(f"{NAMES[src]} does not come to an end between {a:%Y-%m-%d %H:%M} and {b:%Y-%m-%d %H:%M}, some notices would be missed")
    mid = (a + (b - a) / 2).replace(microsecond=0)
    return fetch_slice(src, stage, a, mid, max_pages) + fetch_slice(src, stage, mid, b, max_pages)

def fetch_range(src, stage, start, end, max_pages):
    """Notices of one stage published/updated between start and end, asked for in 7-day slices."""
    rels, cur = [], start
    while cur < end:
        nxt = min(cur + timedelta(days=SLICE_DAYS), end)
        rels += fetch_slice(src, stage, cur, nxt, max_pages)
        cur = nxt
    return rels

def refresh(src, stage, now, history_days, max_pages=400):
    """Incremental refresh of one store. Returns a stats dict and saves the store.
    First run: fills history_days. Later runs: newest cached date - 2 days to now, plus the older gap if history_days grew."""
    store = load_store(src, stage)
    cov = _coverage(); key = f"{src}_{stage}"
    before = len(store); oldest, newest = date_range(store)
    if newest: newest = min(newest, now)  # one notice with a date in the future must not stop the download
    want = (now - timedelta(days=history_days)).replace(hour=0, minute=0, second=0, microsecond=0)
    fetched, ranges = 0, []
    if newest is None:
        ranges.append((want, now))
    else:
        ranges.append((newest - timedelta(days=OVERLAP_DAYS), now))
        have_from = pdate(cov.get(key) or "") or oldest
        if have_from > want + timedelta(days=1):
            ranges.append((want, have_from + timedelta(days=OVERLAP_DAYS)))
    for a, b in ranges:
        rels = fetch_range(src, stage, a, b, max_pages)  # stops here if anything is missing: nothing is saved, so no hidden gap
        if stage == "tender": rels = [r for r in rels if "tender" in (r.get("tag") or [])]
        fetched += len(rels)
        merge_into(store, rels)
    _write_gz(_path(src, stage), store)
    first = min(a for a, _ in ranges)
    prev = pdate(cov.get(key) or "")
    cov[key] = min(first, prev).strftime("%Y-%m-%d") if prev else (min(first, oldest) if oldest else first).strftime("%Y-%m-%d")
    _save_coverage(cov)
    o, n = date_range(store)
    stats = dict(src=src, stage=stage, before=before, fetched=fetched, after=len(store), oldest=o, newest=n, capped=False)
    print(f"{NAMES[src]} {stage}: before {before}, fetched {fetched}, after {len(store)}, range "
          + (f"{o:%Y-%m-%d} to {n:%Y-%m-%d}" if o else "empty"))
    return stats

def empty_days(now, history_days=365):
    """{source: [days]}: working days with not one award notice on one site while the other published 20 or more.
    A bank holiday is quiet on both sites, so it is not in the list."""
    n = {}
    for src in NAMES:
        n[src] = {}
        for r in load_store(src, "award").values():
            d = pdate(r.get("date"))
            if d: n[src][d.date()] = n[src].get(d.date(), 0) + 1
    out = {src: [] for src in NAMES}
    for src, other in (("fts", "cf"), ("cf", "fts")):
        if not n[src]: continue
        for i in range(1, history_days):  # not today: it is not over
            day = (now - timedelta(days=i)).date()
            if day.weekday() < 5 and not n[src].get(day) and n[other].get(day, 0) >= 20: out[src].append(day)
        out[src].sort()
    return out

def fill_empty_days(now, history_days, max_pages):
    """Ask once more for each empty day. Returns the days that stay empty: {source: [days]}."""
    for src, days in empty_days(now, history_days).items():
        if not days: continue
        store = load_store(src, "award"); before = len(store)
        for day in days:
            a = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
            merge_into(store, fetch_range(src, "award", a, a + timedelta(days=1), max_pages))
        if len(store) > before: _write_gz(_path(src, "award"), store)
        print(f"{NAMES[src]} award: {len(days)} empty working days asked again, {len(store) - before} notices added")
    return empty_days(now, history_days)

def refresh_all(now, history_days=365, tender_days=TENDER_DAYS, max_pages=400, stages=("award", "tender")):
    """Refresh every source and stage. One failing source does not stop the others. Returns {(src, stage): stats or error text}."""
    out = {}
    for stage in stages:
        for src in NAMES:
            try:
                out[(src, stage)] = refresh(src, stage, now, history_days if stage == "award" else tender_days, max_pages)
            except Exception as e:
                out[(src, stage)] = f"failed: {e}"; log(f"{src} {stage} failed: {e}")
    return out

# ---------- reading for scoring ----------
def latest_versions(rels):
    """Contracts Finder republishes a corrected notice as 'awardUpdate' (same notice id, new suffix). Keep only the newest version,
    so a corrected amount replaces the old one. Its date stays the first publication date: a correction is not a fresh award."""
    by = {}
    for r in rels: by.setdefault(re.sub(r"-\d+$", "", r.get("id", "")), []).append(r)
    out = []
    for vs in by.values():
        new = max(vs, key=lambda r: pdate(r.get("date")) or datetime.min.replace(tzinfo=timezone.utc))
        if "awardUpdate" in (new.get("tag") or []):
            ds = [r.get("date") for r in vs] + [a.get("datePublished") for a in new.get("awards", [])]
            ds = [d for d in ds if pdate(d)]
            new = dict(new, tag=["award"], date=min(ds, key=pdate) if ds else new.get("date"))
        out.append(new)
    return out

def load_awards(days=None, now=None):
    """{'fts': [releases], 'cf': [releases]} for award notices dated within the last `days` (None = everything cached)."""
    now = now or datetime.now(timezone.utc)
    cut = now - timedelta(days=days) if days else None
    out = {}
    for src in NAMES:
        rels = list(load_store(src, "award").values())
        if src == "cf": rels = latest_versions(rels)
        rels = [r for r in rels if (pdate(r.get("date")) or now) <= now]   # ignore notices published after the as-of time
        if cut: rels = [r for r in rels if (pdate(r.get("date")) or now) >= cut]
        out[src] = rels
    return out

def _tender_value(t):
    v = (t.get("value") or {}).get("amount")
    if v: return v
    lots = [(l.get("value") or {}).get("amount") for l in t.get("lots") or []]
    lots = [x for x in lots if x]
    return sum(lots) if lots else None

def load_open_tenders(now=None):
    """Tender notices whose tender.tenderPeriod.endDate is after `now`. Newest notice per ocid wins.
    Each item: id, url, buyer, title, value, cpv, deadline (datetime), source, published (datetime)."""
    now = now or datetime.now(timezone.utc)
    latest = {}
    for src in NAMES:
        for r in load_store(src, "tender").values():
            if (pdate(r.get("date")) or now) > now: continue   # published after the as-of time
            k = (src, r.get("ocid") or r.get("id"))
            if k not in latest or (r.get("date") or "") >= (latest[k][1].get("date") or ""): latest[k] = (src, r)
    out = []
    for src, r in latest.values():
        t = r.get("tender") or {}
        dl = pdate((t.get("tenderPeriod") or {}).get("endDate") or "")
        if not dl or dl <= now: continue
        rid = r.get("id", "")
        url = FTS_URL.format(rid) if src == "fts" else CF_URL.format(re.sub(r"-\d+$", "", rid))
        out.append(dict(id=rid, url=url, buyer=(r.get("buyer") or {}).get("name", ""), title=t.get("title", ""),
                        value=_tender_value(t), cpv=(t.get("classification") or {}).get("id", "") or "",
                        deadline=dl, source=NAMES[src], published=pdate(r.get("date"))))
    return sorted(out, key=lambda x: x["deadline"])

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Refresh the cache only (no scoring).")
    ap.add_argument("--history-days", type=int, default=365); ap.add_argument("--max-pages", type=int, default=400)
    a = ap.parse_args(); now = datetime.now(timezone.utc)
    refresh_all(now, a.history_days, TENDER_DAYS, a.max_pages)
    print(f"open tenders: {len(load_open_tenders(now))}")
