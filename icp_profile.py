#!/usr/bin/env python3
"""Reverse-engineered ICP from known AutogenAI customers' public-sector award history. Standard library only.
Module: customer_patterns(), is_customer(name), award_rows(), build_profile(rows), lookalike(supplier_rows, profile).
CLI: python icp_profile.py  -> writes output/icp-reverse-engineered.md and prints a short summary."""
import os, re, statistics, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from data_layer import load_awards, pdate, FTS_URL, CF_URL, NAMES  # noqa: E402
from fetch_and_score import norm_name, coh_number  # noqa: E402

import seller_profile as SP  # noqa: E402
OUT_MD = os.path.join(HERE, "output", "icp-reverse-engineered.md")
BUYER_TYPES = ["central government", "local authority", "NHS/health", "defence", "education", "housing", "utilities/transport", "other"]
THIN = 10  # fewer rows than this = say it is thin

def _low(s): return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

# ---------- customers ----------
_PATS = None
def customer_patterns(path=None):
    """{customer name: [compiled whole-word, case-insensitive patterns]} from lines '- Name: p1, p2'."""
    global _PATS
    default = path is None; path = path or SP.path("customers.md")
    if default and _PATS is not None and _PATS[0] == SP.profile_id(): return _PATS[1]
    out = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*-\s*([^:]+?)\s*:\s*(.+)$", line)
        if not m or line.lstrip().startswith("- Name:"): continue
        pats = [_low(p) for p in m.group(2).split(",") if _low(p)]
        if pats: out[m.group(1).strip()] = [re.compile(r"\b" + re.escape(p) + r"\b") for p in pats]
    if default: _PATS = (SP.profile_id(), out)
    return out

def customer_of(name):
    """Customer name if the supplier name matches a known AutogenAI customer, else None."""
    low = _low(name)
    for c, pats in customer_patterns().items():
        if any(p.search(low) for p in pats): return c
    return None

def is_customer(name): return customer_of(name) is not None

# ---------- buyer type ----------
# Rules, in order: 1) name keywords, 2) OCDS buyer party COFOG code (07 health, 02 defence, 09 education, 06 housing),
# 3) TED buyer type (REGIONAL_AUTHORITY = local authority, MINISTRY/NATIONAL_* = central government, utilities activity), 4) other.
_KW = [
    ("NHS/health", r"\b(nhs|hospital|hospitals|health|clinical commissioning|integrated care|icb|ambulance|trust foundation)\b|foundation trust"),
    ("defence", r"\b(defence|ministry of defence|mod|royal navy|royal air force|army|raf|dstl|dio)\b"),
    ("local authority", r"\b(council|borough|county|city of|combined authority|district|metropolitan|unitary|fire and rescue|police|crime commissioner|parish)\b"),
    ("education", r"\b(university|universities|college|school|schools|academy|academies|education|multi academy trust|mat)\b"),
    ("housing", r"\b(housing|homes|home group|habitat|residential)\b"),
    ("utilities/transport", r"\b(water|electricity|energy|gas|rail|railway|network rail|transport|tfl|airport|highways|ports?|bus|metro|national grid|sewerage)\b"),
    ("central government", r"\b(ministry|department|home office|hmrc|cabinet office|crown commercial|government|agency|authority of england|commission|office for|service)\b"),
]
_KW = [(t, re.compile(p)) for t, p in _KW]
COFOG = {"07": "NHS/health", "02": "defence", "09": "education", "06": "housing"}

def buyer_type(release):
    b = release.get("buyer") or {}
    name = _low(b.get("name"))
    for t, p in _KW:
        if p.search(name): return t
    party = next((p for p in release.get("parties", []) if p.get("id") == b.get("id") or "buyer" in (p.get("roles") or [])), {})
    cls = ((party.get("details") or {}).get("classifications")) or []
    cof = next((c.get("id") for c in cls if c.get("scheme") == "COFOG"), None)
    if cof in COFOG: return COFOG[cof]
    ted = {c.get("id") for c in cls if str(c.get("scheme", "")).startswith("TED_CA_TYPE")}
    acts = {c.get("id") for c in cls if str(c.get("scheme", "")).startswith("TED_CE_ACTIVITY")}
    if "REGIONAL_AUTHORITY" in ted: return "local authority"
    if ted & {"MINISTRY", "NATIONAL_AGENCY", "NATIONAL_AUTHORITY"}: return "central government"
    if acts: return "utilities/transport"
    return "other"

# ---------- rows ----------
def _cpv(r):
    t = r.get("tender") or {}
    c = (t.get("classification") or {}).get("id") or ""
    if not c:
        for it in t.get("items") or []:
            c = (it.get("classification") or {}).get("id") or ""
            if c: break
    c = re.sub(r"\D", "", str(c))
    return c if len(c) >= 3 else ""

def _url(src, r):
    rid = r.get("id", "")
    return FTS_URL.format(rid) if src == "fts" else CF_URL.format(re.sub(r"-\d+$", "", rid))

def award_rows(awards=None):
    """One row per (award, supplier) across both sources, de-duplicated. Not filtered by CPV family or customer."""
    awards = awards if awards is not None else load_awards(366)  # same 12-month window as scoring
    rows, seen = [], set()
    for src, rels in awards.items():
        for r in rels:
            if "award" not in (r.get("tag") or []): continue
            parties = {p.get("id"): p for p in r.get("parties", [])}
            buyer = (r.get("buyer") or {}).get("name", "")
            btype, cpv, date = buyer_type(r), _cpv(r), pdate(r.get("date"))
            for aw in r.get("awards", []):
                c = next((c for c in r.get("contracts", []) or [] if c.get("awardID") == aw.get("id")), {})
                val = ((c.get("value") or {}).get("amount")) or ((aw.get("value") or {}).get("amount")) or None
                for s in aw.get("suppliers", []):
                    party = parties.get(s.get("id"))
                    name = s.get("name") or (party or {}).get("name") or "?"
                    coh = coh_number(s.get("id"), party)
                    k = (norm_name(name), norm_name(buyer), _low((r.get("tender") or {}).get("title")), val, cpv)
                    if k in seen: continue
                    seen.add(k)
                    rows.append(dict(supplier=name, coh=coh, nname=norm_name(name), buyer=buyer, buyer_type=btype, cpv=cpv, value=val,
                                     date=date, url=_url(src, r), source=NAMES[src], title=(r.get("tender") or {}).get("title", "")))
    return rows

# ---------- profile ----------
def _q(xs, p):
    xs = sorted(xs)
    if not xs: return None
    i = (len(xs) - 1) * p; lo = int(i); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)

def _share(counter):
    t = sum(counter.values())
    return {k: v / t for k, v in counter.items()} if t else {}

def _months(rows):
    ds = [r["date"] for r in rows if r["date"]]
    if not ds: return 1.0, None, None
    a, b = min(ds), max(ds)
    return max((b - a).days / 30.44, 1.0), a, b

def build_profile(all_rows):
    cust = [dict(r, customer=customer_of(r["supplier"])) for r in all_rows if is_customer(r["supplier"])]
    window, a, b = _months(all_rows)
    prof = dict(rows=cust, n=len(cust), n_all=len(all_rows), window_months=window, start=a, end=b)
    prof["customers_found"] = sorted({r["customer"] for r in cust})
    cpv = [r["cpv"] for r in cust if r["cpv"]]
    prof["div"] = Counter(c[:2] for c in cpv); prof["grp"] = Counter(c[:3] for c in cpv); prof["n_cpv"] = len(cpv)
    prof["grp_share"] = _share(prof["grp"]); prof["div_share"] = _share(prof["div"])
    prof["btype"] = Counter(r["buyer_type"] for r in cust); prof["btype_share"] = _share(prof["btype"])
    vals = [r["value"] for r in cust if r["value"] and r["value"] >= 1]
    prof["vals"] = vals
    prof["value"] = dict(min=min(vals), p25=_q(vals, .25), median=_q(vals, .5), p75=_q(vals, .75), max=max(vals)) if vals else None
    prof["no_value"] = sum(1 for r in cust if not r["value"])
    per = {}
    for c in prof["customers_found"]:
        rs = [r for r in cust if r["customer"] == c]
        m = Counter(r["date"].strftime("%Y-%m") for r in rs if r["date"])
        cv = Counter(r["cpv"][:3] for r in rs if r["cpv"])
        per[c] = dict(n=len(rs), buyers=len({r["buyer"] for r in rs}), per_month=len(rs) / window, months=dict(m),
                      cpv_share=_share(cv), cpv_top=cv.most_common(3), names=sorted({r["supplier"] for r in rs}))
    prof["per"] = per
    prof["rate_median"] = statistics.median([v["per_month"] for v in per.values()]) if per else 0
    return prof

# ---------- lookalike ----------
def _inter(a, b): return sum(min(a.get(k, 0), b.get(k, 0)) for k in set(a) | set(b))

def _cpv_sim(rows, prof):
    cp = [r["cpv"] for r in rows if r["cpv"]]
    if not cp or not prof["grp_share"]: return 0.0
    g = _inter(_share(Counter(c[:3] for c in cp)), prof["grp_share"])
    d = _inter(_share(Counter(c[:2] for c in cp)), prof["div_share"])
    return 0.6 * g + 0.4 * d

def _value_sim(rows, prof):
    v = [r["value"] for r in rows if r["value"] and r["value"] > 0]
    pv = prof["value"]
    if not v or not pv: return 0.0
    import math
    m = statistics.median(v)
    if pv["p25"] <= m <= pv["p75"]: return 1.0
    edge = pv["p25"] if m < pv["p25"] else pv["p75"]
    return math.exp(-abs(math.log(m / edge)) / math.log(4))  # a 4x gap from the band = about 0.37

def _freq_sim(rows, prof):
    ds = [r["date"] for r in rows if r["date"]]
    if not ds or not prof["rate_median"]: return 0.0
    rate = len(rows) / prof["window_months"]  # supplier awards per month over the same window
    t = prof["rate_median"]
    return min(rate / t, 1.0)  # winning as often as the median customer, or more often, gets full marks

def lookalike(supplier_rows, profile):
    """-> (score 0-100, dict(components 0-100 + weights + 'text'))."""
    if not supplier_rows: return 0, dict(cpv=0, buyer=0, value=0, frequency=0, text="no award rows")
    cs = _cpv_sim(supplier_rows, profile)
    bs = _inter(_share(Counter(r["buyer_type"] for r in supplier_rows)), profile["btype_share"])
    vs, fs = _value_sim(supplier_rows, profile), _freq_sim(supplier_rows, profile)
    W = dict(cpv=.40, buyer=.25, value=.20, frequency=.15)
    comp = dict(cpv=cs, buyer=bs, value=vs, frequency=fs)
    score = round(100 * sum(W[k] * comp[k] for k in W))
    mine = _share(Counter(r["cpv"][:3] for r in supplier_rows if r["cpv"]))
    close = sorted(((_inter(mine, v["cpv_share"]), c) for c, v in profile["per"].items() if v["n"] >= 3), reverse=True)
    close = [c for s, c in close[:2] if s > 0.1]
    text = ("CPV like " + ", ".join(close)) if close else "CPV like no single customer"
    out = {k: round(100 * v) for k, v in comp.items()}; out["weights"] = W; out["text"] = text
    return score, out

def supplier_groups(all_rows):
    g = defaultdict(list)
    name2coh = {}
    for r in all_rows:
        if r["coh"]: name2coh.setdefault(r["nname"], r["coh"])
    for r in all_rows:
        coh = r["coh"] or name2coh.get(r["nname"])
        g[("c:" + coh) if coh else ("n:" + r["nname"])].append(r)
    return g

# ---------- report ----------
def gbp(v): return f"£{v:,.0f}" if v is not None else "n/a"
def pct(x): return f"{100 * x:.0f}%"
def ex(rows, n=3, key=None):
    """Up to n example links, one per customer where possible."""
    out, used = [], set()
    for r in sorted(rows, key=key or (lambda r: r["date"] or datetime.min.replace(tzinfo=timezone.utc)), reverse=True):
        if r["customer"] in used and len(used) < len({x["customer"] for x in rows}): continue
        used.add(r["customer"]); out.append(f"[{r['customer']} / {r['buyer'][:40]}]({r['url']})")
        if len(out) >= n: break
    return "; ".join(out)

def write_md(prof, path=OUT_MD):
    rows, n = prof["rows"], prof["n"]
    d = lambda x: x.strftime("%Y-%m-%d") if x else "n/a"
    top_div = prof["div"].most_common(3); top_bt = prof["btype"].most_common(2); v = prof["value"]
    L = []
    if n:
        head = (f"A typical AutogenAI customer in this data wins contracts with a median value of {gbp(v['median'])} "
                f"(middle half {gbp(v['p25'])} to {gbp(v['p75'])}) " if v else "A typical AutogenAI customer in this data wins contracts ")
        head += (f"mostly in CPV division {top_div[0][0]} ({pct(top_div[0][1] / prof['n_cpv'])} of rows) from {top_bt[0][0]} buyers "
                 f"({pct(top_bt[0][1] / n)}), about {prof['rate_median']:.1f} awards per month.")
    else:
        head = "No known AutogenAI customer found as a supplier in this data, so no profile can be built."
    L += ["# Reverse-engineered ICP (from known AutogenAI customers' awards)", "", f"**{head}**", ""]
    L += [f"- Data window: {d(prof['start'])} to {d(prof['end'])} ({prof['window_months']:.1f} months), {prof['n_all']} award rows from Find a Tender and Contracts Finder (cached).",
          f"- Customer rows: N = {n}. Existing customers found in data: {len(prof['customers_found'])} ({', '.join(prof['customers_found']) or 'none'}).",
          "- Customer list: `profiles/autogenai/customers.md` (public logo wall, whole-word name match). Currency is taken as stated (assumed GBP). Awards counted once per supplier, buyer, title, value, CPV.",
          "- Honesty: " + ("N is small (under %d), read shares as hints, not rules. " % THIN if n < THIN else "")
          + ("The data window is only %.1f months, so per-month rates and shares are thin. " % prof["window_months"] if prof["window_months"] < 6 else "")
          + "Only public-sector awards show here; customers' private-sector and overseas work is invisible, and the customer list came from a logo wall (not a CRM).", ""]
    if not n:
        open(path, "w", encoding="utf-8").write("\n".join(L) + "\n"); return
    byc = lambda pred: [r for r in rows if pred(r)]
    L += ["## 1. CPV divisions (2-digit)", "", f"Rows with a CPV code: {prof['n_cpv']} of {n}.", "", "| Division | Rows | Share | Examples |", "|---|---|---|---|"]
    for k, c in prof["div"].most_common(10):
        L.append(f"| {k} | {c} | {pct(c / prof['n_cpv'])} | {ex(byc(lambda r: r['cpv'][:2] == k))} |")
    L += ["", "## 2. CPV groups (3-digit)", "", "| Group | Rows | Share | Examples |", "|---|---|---|---|"]
    for k, c in prof["grp"].most_common(12):
        L.append(f"| {k} | {c} | {pct(c / prof['n_cpv'])} | {ex(byc(lambda r: r['cpv'][:3] == k))} |")
    L += ["", "## 3. Buyer types", "",
          "Rules, first match wins: (1) buyer name keywords (NHS/health words; defence; council/borough/police/fire = local authority; university/college/school = education; housing; water/energy/rail/transport words = utilities/transport; ministry/department/agency words = central government); "
          "(2) OCDS buyer COFOG code 07 health, 02 defence, 09 education, 06 housing; (3) TED buyer type: regional authority = local authority, ministry or national agency = central government, utility activity = utilities/transport; (4) other. Keyword rules are crude, a few buyers will be misfiled.",
          "", "| Buyer type | Rows | Share | Examples |", "|---|---|---|---|"]
    for k in BUYER_TYPES:
        c = prof["btype"].get(k, 0)
        L.append(f"| {k} | {c} | {pct(c / n)} | {ex(byc(lambda r: r['buyer_type'] == k)) if c else '-'} |")
    L += ["", "## 4. Contract value", ""]
    if v:
        srt = sorted([r for r in rows if r["value"]], key=lambda r: r["value"])
        mid = srt[len(srt) // 2]
        L += [f"Notices with a value: {len(prof['vals'])}; with no value: {prof['no_value']}.", "", "| Statistic | Value | Example |", "|---|---|---|"]
        for lab, key, r in [("min", "min", srt[0]), ("p25", "p25", srt[int(.25 * (len(srt) - 1))]), ("median", "median", mid),
                            ("p75", "p75", srt[int(.75 * (len(srt) - 1))]), ("max", "max", srt[-1])]:
            L.append(f"| {lab} | {gbp(v[key])} | [{r['customer']} / {r['buyer'][:40]}]({r['url']}) (nearest notice, {gbp(r['value'])}) |")
    else:
        L.append("No customer notice states a value.")
    L += ["", "## 5. Per customer", "", f"Awards per month = rows / {prof['window_months']:.1f} months of data. Customers with under 3 rows are thin.", "",
          "| Customer | Awards | Awards/month | Distinct buyers | Top CPV groups | Months with awards | Example |", "|---|---|---|---|---|---|---|"]
    for c, p in sorted(prof["per"].items(), key=lambda kv: -kv[1]["n"]):
        L.append(f"| {c}{' (thin)' if p['n'] < 3 else ''} | {p['n']} | {p['per_month']:.2f} | {p['buyers']} | {', '.join(f'{k} ({x})' for k, x in p['cpv_top'])} | "
                 f"{len(p['months'])} | {ex([r for r in rows if r['customer'] == c], 1)} |")
    notfound = [c for c in customer_patterns() if c not in prof["per"]]
    L += ["", f"Customers on the list with no awards in this window: {', '.join(notfound) or 'none'}.", "",
          "## 6. How the lookalike score works", "",
          "0-100 = 40% CPV similarity (overlap of the supplier's 3-digit and 2-digit CPV mix with the customers', 60/40) + 25% buyer-type overlap + 20% value band "
          "(supplier median value against the customers' p25-p75, falling off with distance) + 15% award frequency (supplier awards per month against the median customer, full marks at or above it). "
          "The text names the customers whose own CPV mix is closest (customers with 3+ rows only).", ""]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write("\n".join(L) + "\n")

def main():
    rows = award_rows()
    if not rows: raise SystemExit("No saved notices in cache/. Run fetch_and_score.py without --offline first.")
    prof = build_profile(rows); write_md(prof)
    n, v = prof["n"], prof["value"]
    print(f"rows: {prof['n_all']} award rows, window {prof['start']:%Y-%m-%d} to {prof['end']:%Y-%m-%d}" if prof["start"] else "no rows")
    print(f"customer rows N={n}; customers found {len(prof['customers_found'])}: {', '.join(prof['customers_found'])}")
    if n:
        print("top divisions:", ", ".join(f"{k} {c}" for k, c in prof["div"].most_common(4)))
        print("buyer types:", ", ".join(f"{k} {c}" for k, c in prof["btype"].most_common(4)))
        if v: print(f"value min/p25/med/p75/max: {v['min']:,.0f} / {v['p25']:,.0f} / {v['median']:,.0f} / {v['p75']:,.0f} / {v['max']:,.0f}; no value {prof['no_value']}")
        print(f"median customer rate {prof['rate_median']:.2f} awards/month")
    sc = []
    for rs in supplier_groups(rows).values():
        if is_customer(rs[0]["supplier"]): continue
        sc.append(lookalike(rs, prof)[0])
    if sc:
        sc.sort(); print(f"lookalike over {len(sc)} non-customer suppliers: min {sc[0]} / median {sc[len(sc)//2]} / p90 {sc[int(.9*len(sc))]} / max {sc[-1]}")
    print("written:", OUT_MD)

if __name__ == "__main__":
    main()
