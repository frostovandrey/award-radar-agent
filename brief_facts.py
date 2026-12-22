#!/usr/bin/env python3
"""Pick the few facts a brief needs out of output/accounts.json (900 KB) and write them to output/brief-facts.json (a few KB).
Claude writes the briefs from the small file; verify_briefs.py still checks them against the full one.
Every value is copied from the record. Amounts and dates also come ready to paste. Usage: python brief_facts.py [--profile <id>]"""
import argparse, datetime as dt, json, re, sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOP = 3             # briefs are written for ranks 1-3
SOON_DAYS = 183     # "another one ends sooner": look at the next six months first
RECENT = 2          # other fresh wins a draft may open with

def day(s):
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(s or ""))
    return dt.date(int(m[1]), int(m[2]), int(m[3])) if m else None

def long_date(s):
    d = day(s)
    return f"{d.day} {d.strftime('%B')} {d.year}" if d else "not stated"

def full_amount(v):
    if not v: return "not stated"
    v = Decimal(repr(v))
    return f"£{v:,.0f}" if v == v.to_integral_value() else f"£{v:,.2f}"

def short_amount(v):
    """For drafts: £6.9m, £38m, £905,905."""
    if not v: return "not stated"
    v = Decimal(repr(v)); mil = (v / 10**6).quantize(Decimal("0.1"), ROUND_HALF_UP)
    if v < 10**6: return f"£{v.quantize(Decimal(1), ROUND_HALF_UP):,}"
    return f"£{mil:,.0f}m" if mil == mil.to_integral_value() else f"£{mil:,}m"

def contract(n):
    """One contract, ready to quote. `shared`: several firms hold it, so the amount is a maximum."""
    if n is None: return None
    m = re.search(r"\(\d+ of (\d+)\)", n.get("title") or "")
    out = dict(buyer=n["buyer"], title=n["title"], amount=full_amount(n["value"]), amount_in_drafts=short_amount(n["value"]),
               published_date=long_date(n["date"]), end_date=long_date(n["end_date"]), url=n["url"])
    if m or n.get("framework") or (n.get("supplier_count") or 1) > 1:
        out["shared"] = True
        if m: out["firms"] = int(m[1])
    return out

def pick(rec, today, min_value):
    """(contract ending, the biggest one that ends sooner, newest win, other recent wins)"""
    ns = rec["notices"]; months = (rec.get("numbers") or {}).get("end_months")
    left = lambda n: (day(n["end_date"]) - today).days
    ahead = [n for n in ns if n["value"] and n["value"] >= min_value and day(n["end_date"]) and left(n) >= 0]
    # the scorer's own choice: the contract whose months left equal end_months (the signal notice first, then the biggest)
    main = [n for n in ahead if months is not None and abs(left(n) / 30.4 - months) <= 0.1]
    main = min(main, key=lambda n: (n["id"] != rec.get("signal_notice"), -n["value"]), default=None)
    sooner = [n for n in ahead if main and left(n) < left(main)]
    sooner = [n for n in sooner if left(n) <= SOON_DAYS] or sooner
    sooner = max(sooner, key=lambda n: n["value"], default=None)
    fresh = sorted((n for n in ns if day(n["date"])), key=lambda n: day(n["date"]), reverse=True)
    newest = fresh[0] if fresh else None
    other = [n for n in fresh[1:] if n["value"] and n["value"] >= min_value and n["url"] != newest["url"]][:RECENT]
    return main, sooner, newest, other

def facts(data):
    from verify_briefs import lookalikes
    meta = data["meta"]; today = day(meta["run"]); out = []
    for a in data["accounts"][:TOP]:
        main, sooner, newest, other = pick(a, today, meta.get("min_value") or 0)
        nm, wb = a["numbers"], a.get("wins_breakdown") or {}
        out.append(dict(
            rank=a["rank"], company=a["company"],
            contract_ending=main and dict(contract(main), months_away=nm["end_months"]), another_ends_sooner=contract(sooner),
            newest_win=contract(newest), other_recent_wins=[contract(n) for n in other],
            awards_last_year=nm["awards_recent"], different_buyers=nm["distinct_buyers"], similar_companies=lookalikes(a),
            bid_team=None if not (a.get("est_writers") or a.get("seats")) else dict(
                open_competitions=wb.get("full"), call_offs=wb.get("calloff"), direct_awards=wb.get("direct"), not_stated=wb.get("unknown"),
                weighted_wins=a["competitive_wins"], bids_submitted=a["est_bids"], bid_writers=a["est_writers"], seats=a["seats"],
                seat_minimum_applied=a["seats"] > a["est_writers"], value_per_year=full_amount(a["deal_gbp"]), band=a["band"],
                median_bids_received="not stated" if a.get("median_bids_received") is None else a["median_bids_received"], median_is_over_awards=a.get("median_bids_awards"),
                real_headcount_imported=a.get("bid_team_headcount") is not None)))
    return dict(source="accounts.json", data_run=meta["run"], newest_notice=long_date(meta.get("newest")), accounts=out)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--profile", default="autogenai", help="seller profile id: output/ (autogenai) or output/<id>/")
    a = ap.parse_args(); od = HERE / "output" if a.profile == "autogenai" else HERE / "output" / a.profile
    text = json.dumps(facts(json.loads((od / "accounts.json").read_text(encoding="utf-8"))), indent=1, ensure_ascii=False) + "\n"
    (od / "brief-facts.json").write_text(text, encoding="utf-8", newline="\n")
    print(f"brief-facts.json: {TOP} accounts, {len(text):,} characters")

if __name__ == "__main__":
    sys.exit(main())
