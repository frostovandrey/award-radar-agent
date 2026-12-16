"""Why is this company on the list? Usage: python why.py wsp
Reads output/accounts.json (the ranked top 50) and prints the reasons with links."""
import json, os, sys
from datetime import date
import icp_profile
HERE = os.path.dirname(os.path.abspath(__file__))

def gbp(v): return f"£{v:,.0f}" if v else "value not stated"
def day(s):
    if not s[:4].isdigit(): return "(date not stated)"
    d = date.fromisoformat(s[:10]); return f"{d.day} {d:%B %Y}"

def once(rows):
    seen, out = set(), []
    for n in rows:
        k = (n["buyer"].lower(), n["title"].lower(), n["value"])
        if k not in seen: seen.add(k); out.append(n)
    return out

def show(n, when):
    shared = n.get("framework") or (n.get("supplier_count") or 1) > 1
    print(f"    {n['buyer'][:60]}: {n['title'][:80]}\n      {gbp(n['value'])}{' (shared with other suppliers)' if shared else ''}, {when}\n      {n['url']}")

def main():
    q = " ".join(sys.argv[1:]).strip()
    if not q: sys.exit("  Type a company name, for example: python why.py wsp")
    d = json.load(open(os.path.join(HERE, "output", "accounts.json"), encoding="utf-8"))
    print(f"\n  Source: output/accounts.json, ranked from {sum(d['meta']['rels'].values()):,} public notices, data from {day(d['meta']['run'])}")
    hits = [a for a in d["accounts"] if q.lower() in a["company"].lower()]
    if not hits:
        sys.exit(f"\n  '{q}' is on the public AutogenAI customer list, so the agent leaves it out." if icp_profile.is_customer(q) else f"\n  '{q}' is not in the top 50.")
    a, today = hits[0], d["meta"]["run"][:10]
    n = a["numbers"]
    print(f"\n  {a['rank']}. {a['company']}   priority {a['priority']:.1f} = fit {a['fit']:.1f} x timing {a['timing']:.1f} / 100   ({a['owner']})")
    print(f"\n  Fit: {n['awards_recent']} contract awards in a year, {n['distinct_buyers']} buyers, {a['lookalike']} out of 100 like AutogenAI customers")
    print(f"  Timing: contract ending {n['end_points']:.0f} of 40, open tender {n['live_points']:.0f} of 35, fresh win {n['award_points']:.0f} of 20")
    sig = [x for x in a["notices"] if x["id"] == a["signal_notice"]]
    if sig and sig[0].get("end_date"): print("\n  Contract ending (the main signal)"); show(sig[0], "ends " + day(sig[0]["end_date"]))
    print("\n  Newest wins")
    for x in once(sorted([x for x in a["notices"] if x["date"][:4].isdigit() and x["date"][:10] <= today], key=lambda x: x["date"], reverse=True))[:2]: show(x, "won " + day(x["date"]))
    for b in hits[1:]: print(f"\n  Also on the list: {b['rank']}. {b['company']}, registration number {b['ch_number']}")

if __name__ == "__main__": main()
