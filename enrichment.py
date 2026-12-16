"""Real bid-team headcount from a paid people tool (Clay, Sales Navigator, Apollo, ZoomInfo, Cognism) overrides the estimate.

Standard library only. Works without any paid account: it reads a CSV that the tool exports.
Two CSV shapes are accepted (columns are case-insensitive):
  1. account level: company, bid_team_headcount [, ch_number, domain, source, as_of]
  2. people level (one row per person found): company, title [, ch_number, domain, source, as_of]
     -> people whose title matches BID_TITLE and not EXCLUDE_TITLE are counted per company.
The estimate from public award data stays as a prior and sanity check: the enriched count wins when present,
and a large gap between the two is flagged for a human to look at (wrong company match, or a hidden private-sector team).
"""
import csv, math, re

BID_TITLE = re.compile(r"\b(bids?|tenders?|tendering|proposals?|capture|pursuits?|work ?winning|pre-?sales? writer)\b", re.I)
ROLE_WORD = re.compile(r"\b(writer|manager|coordinator|co-ordinator|director|head|lead|specialist|executive|officer|consultant|analyst|support|administrator|editor|designer|strategist)\b", re.I)
EXCLUDE_TITLE = re.compile(r"\b(sales director|account manager|estimator|quantity surveyor|bidder|grant|auction)\b", re.I)
GAP_RATIO = 2.0   # flag when enriched / estimate >= 2 or <= 1/2 ...
GAP_MIN_ABS = 3   # ... and they differ by at least this many people


def norm(n):
    n = re.sub(r"[^a-z0-9 ]+", " ", (n or "").lower().replace("&", " and "))
    n = re.sub(r"\b(ltd|limited|plc|llp|uk|group|holdings)\b", " ", n)
    return re.sub(r"\s+", "", n)


def norm_ch(c):
    c = re.sub(r"\s+", "", (c or "").upper())
    return c.zfill(8) if c.isdigit() else c


def is_bid_role(title):
    t = title or ""
    return bool(BID_TITLE.search(t) and ROLE_WORD.search(t) and not EXCLUDE_TITLE.search(t))


def load_headcount(path):
    """{('ch', no) or ('name', norm): dict(headcount, source, as_of, people, sample)} from an account- or people-level CSV."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    if not rows: return {}
    cols = set(rows[0])
    if "company" not in cols: raise SystemExit(f"{path}: needs a 'company' column")
    people_level = "bid_team_headcount" not in cols
    if people_level and "title" not in cols: raise SystemExit(f"{path}: needs 'bid_team_headcount' (account level) or 'title' (people level)")
    agg = {}
    for r in rows:
        key = ("ch", norm_ch(r["ch_number"])) if r.get("ch_number") else ("name", norm(r["company"]))
        e = agg.setdefault(key, dict(company=r["company"], headcount=0, source=r.get("source", ""), as_of=r.get("as_of", ""), people=[], sample=False))
        e["sample"] = e["sample"] or "SAMPLE" in (r.get("source", "") + r["company"]).upper()
        if people_level:
            if is_bid_role(r["title"]): e["headcount"] += 1; e["people"].append(r["title"])
        else:
            try: e["headcount"] = int(float(r["bid_team_headcount"]))
            except ValueError: raise SystemExit(f"{path}: bid_team_headcount '{r['bid_team_headcount']}' for {r['company']} is not a number")
    return agg


def match(acc, table):
    for c in acc.get("cohs") or ([acc["coh"]] if acc.get("coh") else []):
        if ("ch", norm_ch(c)) in table: return table[("ch", norm_ch(c))]
    return table.get(("name", norm(acc["supplier"])))


def gap_flag(est, real):
    if real is None or est is None: return None
    if est == 0 and real >= GAP_MIN_ABS: return f"public data shows no competitive wins but {real} bid staff found: likely private-sector bidding or wrong company match"
    if est and abs(real - est) >= GAP_MIN_ABS and (real / est >= GAP_RATIO or real / est <= 1 / GAP_RATIO):
        return f"enriched {real} vs estimated {est}: check the company match and the bids-per-writer assumption"
    return None


def apply_headcount(accounts, table, cfg, basis="writers"):
    """Override writers/seats/deal/size/band/priority in place where an enriched headcount matches. Returns matched count."""
    from fetch_and_score import log_scale  # lazy: avoid a cycle at import time
    C, hit = cfg, 0
    for a in accounts:
        a.setdefault("writers_est", a["writers"]); a.setdefault("headcount", None); a.setdefault("headcount_source", "estimate")
        a.setdefault("headcount_flag", None); a.setdefault("headcount_sample", False)
        e = match(a, table)
        if not e: continue
        hit += 1; real = e["headcount"]
        a.update(headcount=real, headcount_source=(e["source"] or "import") + (f" {e['as_of']}" if e["as_of"] else ""),
                 headcount_flag=gap_flag(a["writers_est"], real), headcount_sample=e["sample"])
        writers = min(int(C["bt_cap"]), real)
        a["writers"] = writers
        a["band"] = "none" if not writers else "small" if writers <= 3 else "mid" if writers <= 15 else "large"
        if basis != "bids":  # seat-priced seller: the real team sets the deal
            a["seats"] = max(int(C["bt_min_seats"]), writers) if writers else 0
            a["units"] = a["seats"]; a["deal_gbp"] = round(a["seats"] * C["bt_price_per_seat"])
            a["size"] = round(100 * log_scale(writers, 1, C["bt_writers_full"]), 1)
        sme = a.get("sme")
        a["priority"] = round(a["fit"] * a["timing"] / 100 * (C["bt_size_floor"] + (1 - C["bt_size_floor"]) * a["size"] / 100)
                              * min(C["band_mult_" + a["band"]], C["nonsme_mult"] if sme is False else C["band_mult_mid"] if sme is None else 1), 2)
        tag = "SAMPLE " if e["sample"] else ""
        a["why"] = f"{tag}bid team {real} found via {e['source'] or 'import'} (estimate was {a['writers_est']})" + (f" - CHECK: {a['headcount_flag']}" if a["headcount_flag"] else "") + "; " + a["why"]
        if "numbers" in a:  # numbers.est_writers stays the model's estimate; the rest follow the value in use
            a["numbers"].update(seats=a["seats"], deal_gbp=a["deal_gbp"], size=a["size"], band=a["band"], bid_team_headcount=real)
    accounts.sort(key=lambda a: (-a["priority"], -a.get("retender_value", 0), -a.get("total", 0), a["supplier"]))
    return hit
