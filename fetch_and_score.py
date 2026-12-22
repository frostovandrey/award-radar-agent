#!/usr/bin/env python3
"""v1: fetch award notices (Find a Tender + Contracts Finder OCDS), filter by ICP, merge suppliers, score fit x timing.
Standard library only. Online: python fetch_and_score.py --days 30   Offline: add --offline (reads cache/).
Sends nothing. Only reads public OCDS APIs. Briefs are no longer written here (they come from the skill)."""
import argparse, csv, json, math, os, re, statistics, sys
from datetime import datetime, timedelta, timezone
from collections import Counter, defaultdict

FTS_BASE = "https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages"
CF_BASE = "https://www.contractsfinder.service.gov.uk/Published/Notices/OCDS/Search"
FTS_URL = "https://www.find-tender.service.gov.uk/Notice/{}"
CF_URL = "https://www.contractsfinder.service.gov.uk/Notice/{}"
HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = {"fts": "Find a Tender", "cf": "Contracts Finder"}

# Target CPV families by 2-digit division [assumption: list from the task brief]
FAMILIES = {
    "45": "Construction", "50": "Repair/maintenance (FM)", "70": "Real estate", "71": "Architecture/engineering",
    "79": "Business services", "90": "Cleaning/waste/environment", "98": "Other services", "55": "Hospitality",
    "85": "Health and social care", "72": "IT services", "48": "Software", "30": "IT equipment", "64": "Telecoms",
    "60": "Transport services", "77": "Grounds/landscape", "75": "Public admin services", "80": "Education/training",
}
FRAMEWORK_MIN_SUPPLIERS = 4
# OCDS party fields that mark a non-ICP supplier -> rule name [assumption: mapping is mine]
PUBLIC_CLASS = {"BODY_PUBLIC", "REGIONAL_AUTHORITY", "MINISTRY", "NATIONAL_AGENCY", "REGIONAL_AGENCY", "NATIONAL_AUTHORITY",
                "EU_INSTITUTION", "COFOG_ONLY_NEVER"}
SCHEME_RULE = {"GB-NHS": "nhs", "GB-CHC": "charity", "GB-SC": "charity", "GB-NIC": "charity", "GB-GOR": "public_body", "GB-LAE": "public_body"}

import seller_profile as SP  # noqa: E402
from data_layer import CACHE, empty_days, fill_empty_days, get, only_one, paged, pdate, refresh_all, load_awards, load_open_tenders  # noqa: E402

# ---------- ICP ----------
def load_icp(path):
    rules = {}
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*-\s*([A-Za-z0-9_]+)\s*:\s*(.+)$", line)
        if m: rules[m.group(1)] = [k.strip().lower() for k in m.group(2).split(",") if k.strip()]
    return {r: [re.compile(r"\b" + re.escape(k) + r"s?\b") for k in kws] for r, kws in rules.items()}

def icp_hit(name, party, rules):
    """Return (rule, 'keyword'|'field') or None. Fields first, then name keywords."""
    party = party or {}
    ident, det = party.get("identifier") or {}, party.get("details") or {}
    scheme = ident.get("scheme") or (party.get("id", "").rsplit("-", 1)[0] if party.get("id", "").startswith("GB-") else "")
    for pre, rule in SCHEME_RULE.items():
        if str(scheme).startswith(pre) or str(party.get("id", "")).startswith(pre + "-"):
            if rule in rules: return rule, "field"
    if det.get("vcse") is True and "charity" in rules: return "charity", "field"
    if any((c.get("id") in PUBLIC_CLASS and c.get("scheme", "").startswith("TED_CA")) for c in det.get("classifications", []) or []) and "public_body" in rules:
        return "public_body", "field"
    low = re.sub(r"[^a-z0-9]+", " ", name.lower())
    if "pwc&e" in name.lower().replace(" ", ""): low = low.replace("pwc", " ")  # Michael Thompsons (PWC&E) is a solicitor, not PwC
    for rule, pats in rules.items():
        if any(p.search(low) for p in pats): return rule, "keyword"
    return None

# ---------- helpers ----------
def norm_name(n):
    n = re.sub(r"[^a-z0-9 ]+", " ", n.lower().replace("&", " and "))
    n = re.sub(r"\b(ltd|limited|plc|llp)\b", " ", n)
    return re.sub(r"\s+", "", n)

LEGAL_FORM = re.compile(r"\b(?:limited liability partnership|public limited company|ltd|limited|plc|llp)\b", re.I)
TWO_FIRMS = re.compile(r"^\W*(?:and|&|\+|with)(?=\W)|\b(?:consorti(?:um|a)|joint venture|jv|(?:in )?partnership with|in association with|on behalf of)\b", re.I)
TRADING_AS = re.compile(r"[\W_]*\b(?:t/as?|trading (?:as|name))\b", re.I)
def company_part(name):
    """The company itself in a supplier name to which a buyer added words: "SOFTCAT LTD - FCA", "WSP UK Ltd MAIN",
    "X Limited t/a Y" -> the part before "trading as" and up to the legal form. The whole name when nothing was added,
    or when the extra words may name a second firm (another legal form, "and", consortium, joint venture)."""
    t = TRADING_AS.search(name)
    base = name[:t.start()] if t else name
    if len(norm_name(base)) < 3: return name
    m = LEGAL_FORM.search(base)
    if not m: return base
    head, tail = base[:m.end()], base[m.end():]
    if not re.search(r"[a-z0-9]", norm_name(tail)) or len(norm_name(head)) < 3: return base
    return base if LEGAL_FORM.search(tail) or TWO_FIRMS.search(tail) else head

def usual(counter): return min(counter, key=lambda k: (-counter[k], k)) if counter else None  # most frequent; ties by text, so never by order

def shown_name(xs):
    """The company name to print: the spelling most notices use, capitals ignored. Of its variants one not written all in capitals,
    if at least a tenth of those notices use one: one odd "Cdw Limited" does not beat fifty "CDW LIMITED"."""
    seen = Counter(name for _, name in {(x.get("notice"), " ".join(x["supplier"].split())) for x in xs})
    folded = Counter()
    for name, n in seen.items(): folded[name.casefold()] += n
    best = [n for n in seen if n.casefold() == usual(folded)]
    mixed = [n for n in best if n != n.upper()]
    if sum(seen[n] for n in mixed) * 10 < sum(seen[n] for n in best): mixed = []
    return min(mixed or best, key=lambda n: (-seen[n], n))

def link_numbers(rows):
    """One Companies House number per company name, by majority, whatever the order of the notices.
    1) A row without a number gets the number its name usually has. Plain names speak first, so a number typed next to a
       longer name ("X Ltd t/a Y") never replaces the company's own.
    2) A plain name with a number that usually belongs to another name, while this name has its own usual number: a typing
       slip by the buyer, so the usual number is used. Otherwise one slip would glue two firms (Phoenix Software and Bytes)."""
    seen, names = {False: defaultdict(Counter), True: defaultdict(Counter)}, defaultdict(Counter)
    for x in rows:
        if x["coh"]:
            seen[x["extra"]][x["nname"]][x["coh"]] += 1
            if not x["extra"]: names[x["coh"]][x["nname"]] += 1
    number = {n: usual(c) for part in (seen[True], seen[False]) for n, c in part.items()}
    owner = {c: usual(ns) for c, ns in names.items()}
    for x in rows:
        if not x["coh"]: x["coh"] = number.get(x["nname"])
        elif not x["extra"] and owner[x["coh"]] != x["nname"] and owner.get(number[x["nname"]]) == x["nname"]: x["coh"] = number[x["nname"]]

def coh_number(sid, party):
    ident = (party or {}).get("identifier") or {}
    num = ident.get("id") if ident.get("scheme") == "GB-COH" else None
    if not num and str(sid).startswith("GB-COH-"): num = sid[7:]
    if num:
        num = str(num).strip().upper().replace(" ", "")
        if num.isdigit() and len(num) <= 8: return num.zfill(8) if int(num) else None  # "00000000" is a buyer's filler
        if re.fullmatch(r"[A-Z]{2}\d{6}", num): return num  # e.g. OC, SC, NI prefixes
    return None  # anything else is not a valid Companies House number

UK_PC = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$", re.I)
def uk_region(party):
    a = (party or {}).get("address") or {}
    reg = str(a.get("region") or "")
    if len(reg) > 2 and reg.startswith("UK"): return True
    if UK_PC.match(str(a.get("postalCode") or "").strip()): return True
    return str(a.get("countryName") or "").lower() in {"united kingdom", "uk", "england", "scotland", "wales", "northern ireland", "great britain"}

def end_from_period(p, fallback_start=None):
    if not p: return None
    e = pdate(p["endDate"]) if p.get("endDate") else None
    if e: return e
    start = pdate(p["startDate"]) if p.get("startDate") else fallback_start
    days = p.get("durationInDays")
    if start and days:
        try: return start + timedelta(days=int(days))
        except (TypeError, ValueError): return None
    return None

def contract_end(r, aw):
    """(end, end_source). Structured OCDS fields first, regex on text only as fallback."""
    for c in r.get("contracts", []) or []:
        if c.get("awardID") in (None, aw.get("id")):
            e = end_from_period(c.get("period"), pdate(c.get("dateSigned") or ""))
            if e: return e, "field"
    e = end_from_period(aw.get("contractPeriod"))
    if e: return e, "field"
    t = r.get("tender", {})
    related = set(aw.get("relatedLots") or [])
    for l in t.get("lots") or []:
        if not related or l.get("id") in related:
            e = end_from_period(l.get("contractPeriod"))
            if e: return e, "field"
    e = end_from_period(t.get("contractPeriod"))
    if e: return e, "field"
    txt = (t.get("description") or "") + " " + (r.get("description") or "")
    m = (re.search(r"(?:initial|contract)?\s*(?:period|term|duration)[^.]{0,40}?(\d+)\s*(year|month)", txt, re.I)
         or re.search(r"(\d+)[\s-]*(year|month)s?\s*(?:initial\s*)?(?:contract|term|period)", txt, re.I))
    if m:
        n = int(m.group(1)); months = n * 12 if m.group(2).lower() == "year" else n
        start = pdate(r.get("date", "")) or datetime.now(timezone.utc)
        if 1 <= months <= 120: return start + timedelta(days=int(months * 30.4)), "text"
    return None, "not stated"

def notice_url(src, r):
    if src == "cf":
        for a in r.get("awards", []):
            for d in a.get("documents", []) or []:
                if d.get("url"): return d["url"]
        return CF_URL.format(re.sub(r"-\d+$", "", r.get("id", "")))
    return FTS_URL.format(r.get("id", ""))

def proc_class(proc, method):
    """Bid-effort class of a procedure text: full, calloff, direct, unknown. Direct is tested first."""
    d = (proc or "").lower(); m = (method or "").lower()
    if re.search(r"direct (?:award|contract)|single (?:tender|supplier|source)|sole source|without (?:prior )?publication|without (?:a )?call|catalogue|extension|exemption|regulation 12|variation", d): return "direct"
    if re.search(r"call[- ]?off?\b|mini[-\s]*competition|further competition|dynamic purchasing|\bdps\b|via (?:a )?(?:third party )?framework", d): return "calloff"
    if re.search(r"open|restricted|competitive|negotiat|dialog|innovation|quotation|local tender|with prior publication|selective", d): return "full"
    return "full" if m in ("open", "selective") else "direct" if m in ("direct", "limited") else "unknown"

def extract(rels, src, rules, excluded):
    """Rows per (award, supplier). Notice-level supplier_count is taken before the ICP filter."""
    rows = []
    for r in rels:
        t = r.get("tender", {}); cpv = (t.get("classification") or {}).get("id", "") or ""
        if "award" not in r.get("tag", []): continue
        parties = {p.get("id"): p for p in r.get("parties", [])}
        all_sup = {s.get("id") or s.get("name") for a in r.get("awards", []) for s in a.get("suppliers", [])}
        n_sup = len(all_sup)
        fam = FAMILIES.get(cpv[:2])
        if not fam or not all_sup: continue
        nid, url = r.get("id", ""), notice_url(src, r)
        date = pdate(r.get("date", ""))
        buyer = (r.get("buyer") or {}).get("name", "")
        stats = [x for x in ((r.get("bids") or {}).get("statistics") or []) if x.get("measure") == "bids" and isinstance(x.get("value"), (int, float))]
        for aw in r.get("awards", []):
            end, how = contract_end(r, aw)
            rl = {str(l) for l in aw.get("relatedLots") or []}
            got = [x["value"] for x in stats if str(x.get("relatedLot")) in rl] or ([x["value"] for x in stats if not x.get("relatedLot")] if not rl else [])
            bids_rcv = statistics.median(got) if got else None
            procedure = t.get("procurementMethodDetails") or t.get("procurementMethod") or ""  # bids received for this award (Find a Tender only)
            c = next((c for c in r.get("contracts", []) or [] if c.get("awardID") == aw.get("id")), {})
            val = ((c.get("value") or {}).get("amount")) or ((aw.get("value") or {}).get("amount"))
            for s in aw.get("suppliers", []):
                party = parties.get(s.get("id"))
                name = s.get("name") or (party or {}).get("name") or "?"
                coh = coh_number(s.get("id"), party)
                hit = icp_hit(name, party, rules)
                key_for_count = coh or norm_name(name)
                if hit:
                    excluded[hit[0]][hit[1]].add(key_for_count); continue
                rows.append(dict(supplier=name, coh=coh, nname=norm_name(company_part(name)), extra=company_part(name) != name, buyer=buyer, title=t.get("title", ""), cpv=cpv,
                                 family=fam, value=val, date=date, end=end, end_source=how, notice=nid, url=url, source=SOURCES[src],
                                 supplier_count=n_sup, framework=n_sup >= FRAMEWORK_MIN_SUPPLIERS, uk=uk_region(party), sme=({"sme": True, "large": False}.get(((party or {}).get("details") or {}).get("scale"))), bids_received=bids_rcv, procedure=procedure, pclass=proc_class(t.get("procurementMethodDetails"), t.get("procurementMethod")) if procedure else "unknown"))
    return rows

def merge(rows):
    """Merge by Companies House number first, then normalised name without words added after the legal form (company_part).
    Names seen with a CH number map rows lacking one."""
    link_numbers(rows)
    by = defaultdict(list)
    for x in rows: by["coh:" + x["coh"] if x["coh"] else "name:" + x["nname"]].append(x)
    # one company, two CH numbers (e.g. Phoenix Software): same normalised name -> one account, both numbers kept (a["cohs"])
    # only plain names count here: "X Ltd t/a Y" with its own number may be another company, so it stays apart
    byname = defaultdict(list)
    for k, xs in by.items():
        plain = Counter(x["nname"] for x in xs if not x["extra"])  # the usual name for this number, not a one-off typo
        if k.startswith("coh:") and plain: byname[usual(plain)].append(k)
    for nn, ks in byname.items():
        if len(ks) > 1:
            ks = sorted(ks)
            for k in ks[1:]: by[ks[0]].extend(by.pop(k))
    return by

def dedupe_rows(xs):
    seen, out = set(), []
    for x in sorted(xs, key=lambda x: (x["date"] or datetime.min.replace(tzinfo=timezone.utc)), reverse=True):
        k = (x["notice"], x["url"], x["value"], x["end"])
        if k in seen: continue
        seen.add(k); out.append(x)
    return out

SCORING_DEFAULTS = dict(fit_w_growth=0, bt_outsourced_share=0.5, bt_price_per_bid=0, bt_units_full=40,
                        band_mult_none=1, band_mult_small=1, band_mult_mid=1, band_mult_large=1, nonsme_mult=1, growth_half=5,
                        sig_w_visits=0, sig_visits_half=5, sig_w_pricing=0, sig_w_intent=0, sig_w_hiring=0, sig_hiring_half=2, sig_hiring_adds_seats=0, sig_use_tussell=0)  # new optional keys; 0/1 = no effect
def load_scoring(path=None):
    """{key: float} from lines '- key: value | meaning' in the active profile's scoring.md. No weight lives in code."""
    cfg = dict(SCORING_DEFAULTS); path = path or SP.path("scoring.md")
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*-\s*([A-Za-z0-9_]+)\s*:\s*(-?[\d.]+)\s*(?:\||$)", line)
        if m: cfg[m.group(1)] = float(m.group(2))
    return cfg

_STRAT = None
def _toks(n):
    import unicodedata
    n = unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return tuple(t for t in re.sub(r"[^a-z0-9]+", " ", n).split() if t not in ("ltd", "limited", "plc", "llp"))
def is_strategic(name):
    """True if the supplier name starts with a Cabinet Office strategic supplier name (whole tokens). List: profiles/shared/strategic-suppliers.md."""
    global _STRAT
    if _STRAT is None:
        f = os.path.join(HERE, "profiles", "shared", "strategic-suppliers.md")
        _STRAT = [_toks(m.group(1)) for m in (re.match(r"\s*-\s*(.+?)\s*$", l) for l in open(f, encoding="utf-8")) if m] if os.path.exists(f) else []
    t = _toks(name)
    return any(k and t[:len(k)] == k for k in _STRAT)

def sat(x, half): return x / (x + half) if x > 0 and half > 0 else 0.0

def log_scale(v, lo, hi):
    if not v or v <= lo: return 0.0
    return min(1.0, math.log(v / lo) / math.log(hi / lo))

def mshort(v): return f"{v / 1e6:.1f}m" if v >= 1e6 else f"{v / 1e3:.0f}k"

def score(by, now, cfg, profile=None, groups=None, tenders=None, open_by_grp=None):
    """by: merged supplier rows (customers already removed). profile/groups come from icp_profile (built once)."""
    from icp_profile import lookalike  # lazy: icp_profile imports this module
    C = cfg; out = []
    open_by_grp = open_by_grp or {}
    basis = SP.size_basis(); strat_bonus = SP.strategic_bonus()
    wsum = C["fit_w_awards"] + C["fit_w_value"] + C["fit_w_buyers"] + C["fit_w_lookalike"] + C["fit_w_uk"] + C["fit_w_growth"]
    for key, xs in by.items():
        xs = dedupe_rows(xs)
        notices = {x["notice"] for x in xs}
        n = len(notices)
        n12 = len({x["notice"] for x in xs if x["date"] and 0 <= (now - x["date"]).days <= C["recent_months"] * 30.4})
        total = sum(x["value"] for x in xs if x["value"])
        buyers = len({x["buyer"] for x in xs if x["buyer"]})
        la, la_info = 0, dict(text="no lookalike data")
        if profile is not None:
            ikeys = ["c:" + c for c in sorted({x["coh"] for x in xs if x["coh"]})] or ["n:" + key[5:]]
            la, la_info = lookalike([r for ik in ikeys for r in (groups or {}).get(ik, [])], profile)
        p_aw = C["fit_w_awards"] * sat(n, C["fit_awards_half"])
        p_val = C["fit_w_value"] * log_scale(total, C["fit_value_floor"], C["fit_value_ceiling"])
        p_buy = C["fit_w_buyers"] * sat(buyers, C["fit_buyers_half"])
        p_la = C["fit_w_lookalike"] * la / 100
        p_uk = C["fit_w_uk"] if any(x["uk"] for x in xs) else 0
        def wwins(lo, hi):  # effort-weighted wins in a day range [lo, hi) before now, one weight per notice (best procedure class)
            best = {}
            for x in xs:
                if not (x["date"] and lo <= (now - x["date"]).days < hi): continue
                w = {"full": C["bt_eff_full"], "calloff": C["bt_eff_calloff"], "direct": C["bt_eff_direct"], "unknown": C["bt_eff_unknown"]}[x["pclass"]]
                if x.get("bids_received") == 1 and x["pclass"] in ("calloff", "unknown"): w = min(w, C["bt_eff_direct"])
                best[x["notice"]] = max(best.get(x["notice"], 0), w)
            return sum(best.values())
        g_recent, g_prior = wwins(0, 182), wwins(182, 365)  # last 6 months against the 6 before
        growth = sat(g_recent - g_prior, C["growth_half"]) if g_recent > g_prior and g_recent >= 2 else 0.0
        p_gr = C["fit_w_growth"] * growth
        # SME: buyer-reported scale (OCDS details.scale) is noisy, so vote per notice and override with evidence of size
        fl = {}
        for x in xs:
            if x.get("sme") is not None: fl[x["notice"]] = (x["sme"], x["date"])
        sme_share = (sum(1 for v, d in fl.values() if v) / len(fl)) if fl else None
        l12 = sum(1 for v, d in fl.values() if not v and d and 0 <= (now - d).days <= 365)
        s12 = sum(1 for v, d in fl.values() if v and d and 0 <= (now - d).days <= 365)
        strategic = any(is_strategic(x["supplier"]) for x in xs)
        sme = None if sme_share is None else bool(sme_share >= 0.6 and not strategic and not l12 > s12 and n12 <= 150)
        main = usual(Counter(x["nname"] for x in xs if not x["extra"]) or Counter(x["nname"] for x in xs))
        sname = shown_name([x for x in xs if x["nname"] == main and not x["extra"]] or [x for x in xs if x["nname"] == main])
        p_st = strat_bonus if strategic else 0
        fit = round(min(100.0, (p_aw + p_val + p_buy + p_la + p_uk + p_gr) * 100 / wsum + p_st), 1)
        # timing: re-tender
        best_end, end_row, end_m = 0, None, None
        for x in xs:
            if not x["end"] or not x["value"] or x["value"] < C["retender_min_value"]: continue
            m = (x["end"] - now).days / 30.4
            w = C["retender_w_far"] if C["retender_far_min_m"] <= m <= C["retender_far_max_m"] else C["retender_w_near"] if 0 <= m < C["retender_far_min_m"] else 0
            w = round(w * (1 - C["retender_value_share"] + C["retender_value_share"] * log_scale(x["value"], C["retender_min_value"], C["retender_value_full"])), 1)  # bigger contract = bigger bid
            if w > best_end or (w == best_end and w and end_row and x["value"] > end_row["value"]):
                best_end, end_row, end_m = w, x, m
        # timing: recent award with decay
        best_aw, aw_row, aw_age = -1.0, None, None
        for x in xs:
            if not x["date"]: continue
            age = max((now - x["date"]).days, 0)
            w = C["award_w_framework"] if x["framework"] else C["award_w"]
            v = w * 0.5 ** (age / C["award_half_life_d"])
            if v > best_aw: best_aw, aw_row, aw_age = v, x, age
        best_aw = max(best_aw, 0.0)
        # timing: live tender in a CPV group the supplier has won in
        D = int(C["live_cpv_digits"])
        grp = {c[:D] for c in (re.sub(r"\D", "", x["cpv"] or "") for x in xs) if len(c) >= D and c[2:D].strip("0")}  # division-only codes (XX000000) are too broad
        seen_t, open_t = set(), []
        for g in grp:
            for t in open_by_grp.get(g, []):
                if t["id"] in seen_t or (t["value"] is not None and t["value"] < C["live_min_value"]): continue
                seen_t.add(t["id"]); open_t.append(t)
        open_t.sort(key=lambda t: (-(t["value"] or 0), t["deadline"]))
        best_live = round(C["live_w"] * (1 - C["live_count_share"] + C["live_count_share"] * sat(len(open_t), C["live_half"])), 1) if open_t else 0
        timing = min(C["timing_cap"], best_end + best_aw + best_live)
        # size: estimated bid team -> seats -> deal value (AutogenAI sells per bid-writer seat)
        wk = {"full": C["bt_eff_full"], "calloff": C["bt_eff_calloff"], "direct": C["bt_eff_direct"], "unknown": C["bt_eff_unknown"]}
        recent = {}
        for x in xs:
            if not (x["date"] and 0 <= (now - x["date"]).days <= C["recent_months"] * 30.4): continue
            w, k = wk[x["pclass"]], x["pclass"]
            if x.get("bids_received") == 1 and k in ("calloff", "unknown") and C["bt_eff_direct"] < w: w, k = C["bt_eff_direct"], "direct"  # one bid only: nobody wrote against rivals (never cut for full procedures)
            if x["notice"] not in recent or w > recent[x["notice"]][0]: recent[x["notice"]] = (w, k)
        breakdown = dict(full=0, calloff=0, direct=0, unknown=0)
        for w, k in recent.values(): breakdown[k] += 1
        comp_wins = sum(w for w, k in recent.values())
        est_bids = comp_wins / C["bt_win_rate"]
        writers = min(int(C["bt_cap"]), math.ceil(est_bids / C["bt_bids_per_writer"] - 1e-9)) if est_bids > 0 else 0
        seats = max(int(C["bt_min_seats"]), writers) if writers else 0
        if basis == "bids":  # outsourced bid writing: deal = bids a year x share outsourced x price per bid
            units = est_bids * C["bt_outsourced_share"]; seats = 0
            deal_gbp = units * C["bt_price_per_bid"]
            size = round(100 * log_scale(units, 1, C["bt_units_full"]), 1)
        else:  # writers: deal = seats x price per seat
            units = seats
            deal_gbp = seats * C["bt_price_per_seat"]
            size = round(100 * log_scale(writers, 1, C["bt_writers_full"]), 1)
        band = "none" if not writers else "small" if writers <= 3 else "mid" if writers <= 15 else "large"
        rcv = defaultdict(list)  # per notice, bids received over all its lots; competitive procedures only (direct awards always show 1)
        for x in xs:
            if x.get("bids_received") is not None and x["pclass"] != "direct": rcv[x["notice"]].append(x["bids_received"])
        median_bids = statistics.median(statistics.median(v) for v in rcv.values()) if rcv else None
        priority = fit * timing / 100 * (C["bt_size_floor"] + (1 - C["bt_size_floor"]) * size / 100) * min(C["band_mult_" + band], C["nonsme_mult"] if sme is False else C["band_mult_mid"] if sme is None else 1)
        parts = []
        if n12: parts.append(f"{n12} award{'s' if n12 != 1 else ''} in {int(C['recent_months'])}m" + (f" ({n} in all history)" if n != n12 else ""))
        else: parts.append(f"{n} award{'s' if n != 1 else ''} in history, none in {int(C['recent_months'])}m")
        if end_row: parts.append(f"GBP {mshort(end_row['value'])} {'framework' if end_row.get('framework') else 'contract'} ends in {end_m:.0f}m")
        elif aw_row: parts.append(f"newest award {aw_age}d ago")
        if open_t:
            t = open_t[0]; tv = f"GBP {mshort(t['value'])} " if t["value"] else ""
            parts.append(f"{len(open_t)} open tender{'s' if len(open_t) > 1 else ''} in its CPV (e.g. {tv}closes {t['deadline']:%Y-%m-%d})")
        if C["fit_w_lookalike"] > 0: parts.append(la_info["text"])
        if strategic: parts.append("Cabinet Office strategic supplier" + (f" (+{strat_bonus:g} fit)" if strat_bonus else " (flag only)"))
        if C["fit_w_growth"] > 0: parts.append(f"weighted wins last 6m {g_recent:.1f} vs prior 6m {g_prior:.1f}" + (" (growing)" if growth else ""))
        if C["nonsme_mult"] != 1:
            parts.append("SME status unknown (mid multiplier)" if sme is None else f"SME ({sme_share:.0%} of flagged notices)" if sme else f"treated as large, SME share {sme_share:.0%} (x{C['nonsme_mult']:g})")
        if writers and basis == "bids": parts.append(f"~{est_bids:.0f} bids/yr, would outsource ~{units:.0f} at ~GBP {C['bt_price_per_bid']:,.0f} each (est.), ~GBP {deal_gbp / 1000:.0f}k a year")
        elif writers: parts.append(f"~{writers} bid writer{'s' if writers != 1 else ''} est. ({comp_wins:.1f} weighted wins: {breakdown['full']} open, {breakdown['calloff']} call-offs), ~GBP {deal_gbp / 1000:.0f}k ARR")
        if best_end >= best_aw and best_end >= best_live and end_row:
            sig_row = end_row; signal = f"GBP {end_row['value']:,.0f} {'framework (shared by several suppliers)' if end_row.get('framework') else 'contract'} ends in {end_m:.0f} months (+{best_end:.0f})"
        else:
            sig_row = aw_row or xs[0]; signal = f"award {aw_age}d ago, {'framework weight' if sig_row['framework'] else 'weight'} (+{best_aw:.1f})"
        if open_t: signal += f"; open tender, closes {open_t[0]['deadline']:%Y-%m-%d} (+{best_live:.0f})"
        out.append(dict(key=key, supplier=sname,
                        coh=next((x["coh"] for x in xs if x["coh"]), None), cohs=sorted({x["coh"] for x in xs if x["coh"]}), strategic_supplier=strategic, sme=sme, sme_share=None if sme_share is None else round(sme_share, 2), growth=dict(recent=round(g_recent, 2), prior=round(g_prior, 2), points=round(p_gr, 2)), units=round(units, 1), fit=fit, timing=round(timing, 1), priority=round(priority, 2), size=size, band=band, writers=writers, seats=seats, deal_gbp=round(deal_gbp),
                        est_bids=round(est_bids, 1), median_bids_received=None if median_bids is None else round(median_bids, 1), median_bids_awards=len(rcv),
                        competitive_wins=round(comp_wins, 2), wins_breakdown=breakdown,
                        numbers=dict(awards_in_history=n, awards_recent=n12, distinct_buyers=buyers, points_awards=round(p_aw, 2), points_value=round(p_val, 2),
                                     points_buyers=round(p_buy, 2), points_lookalike=round(p_la, 2), points_uk_region=p_uk,
                                     end_points=best_end, end_months=None if end_m is None else round(end_m, 1),
                                     award_points=round(best_aw, 2), live_points=best_live, newest_award_age_days=aw_age,
                                     est_bids=round(est_bids, 1), competitive_wins=round(comp_wins, 2), wins_breakdown=breakdown, est_writers=writers, seats=seats, deal_gbp=round(deal_gbp), size=size, band=band,
                                     median_bids_received=None if median_bids is None else round(median_bids, 1)),
                        signal=signal, sig=sig_row, rows=xs, total=round(total, 2), why="; ".join(parts), lookalike=la, lookalike_like=la_info["text"],
                        open_tenders=[dict(id=t["id"], url=t["url"], title=t["title"], value=t["value"], deadline=t["deadline"].strftime("%Y-%m-%d"), buyer=t["buyer"])
                                      for t in open_t[:int(C["live_max_listed"])]],
                        retender_value=end_row["value"] if end_row else 0))
    return sorted(out, key=lambda a: (-a["priority"], -a["retender_value"], -a["total"], a["supplier"]))

def top20(acc, per_notice=2, n=20):
    top, cnt = [], defaultdict(int)
    for a in acc:
        k = a["sig"]["notice"]
        if cnt[k] >= per_notice: continue
        cnt[k] += 1; top.append(a)
        if len(top) == n: break
    return top

OTHER = "Other"
def load_segments(path=None):
    path = path or SP.path("segments.md")
    """[(segment name, [cpv prefixes])] from lines '- Name: 72, 48 | note'. No segment mapping lives in code."""
    segs = []
    for line in open(path, encoding="utf-8"):
        m = re.match(r"\s*-\s*([^:|]+?)\s*:\s*([\d,\s]+?)\s*(?:\||$)", line)
        if m: segs.append((m.group(1), [p.strip() for p in m.group(2).split(",") if p.strip()]))
    return segs

def segment_of(acc, segs):
    """Segment holding the biggest share of the account's award rows; ties by contract value."""
    cnt, val = defaultdict(int), defaultdict(float)
    for x in acc["rows"]:
        c = re.sub(r"\D", "", x["cpv"] or ""); best, blen = OTHER, 0
        for name, pre in segs:
            for p in pre:
                if c.startswith(p) and len(p) > blen: best, blen = name, len(p)
        cnt[best] += 1; val[best] += x["value"] or 0
    return max(cnt, key=lambda s: (cnt[s], val[s]))

def book_of_business(top, n_bdr):
    """Greedy: priority desc, each account to the BDR with the lowest priority sum. Soft specialisation:
    among BDRs within one account's priority of the lowest sum, prefer the one already holding most of that segment."""
    sums = [0.0] * n_bdr; segcnt = [defaultdict(int) for _ in range(n_bdr)]
    for a in sorted(top, key=lambda a: (-a["priority"], a["supplier"])):
        lo = min(sums)
        cand = [i for i in range(n_bdr) if sums[i] <= lo + 1.0]
        i = max(cand, key=lambda i: (segcnt[i][a["segment"]], -sums[i]))
        a["owner"] = f"BDR {i + 1}"; sums[i] += a["priority"]; segcnt[i][a["segment"]] += 1
    # polish: swap one account between the richest and the poorest BDR while that shrinks the gap (counts may differ by one)
    for _ in range(200):
        hi, lo = max(range(n_bdr), key=lambda i: sums[i]), min(range(n_bdr), key=lambda i: sums[i])
        gap, best = sums[hi] - sums[lo], None
        H = [a for a in top if a["owner"] == f"BDR {hi + 1}"]; Lo = [a for a in top if a["owner"] == f"BDR {lo + 1}"]
        for x in H:
            for y in Lo + [None]:
                d = x["priority"] - (y["priority"] if y else 0)
                if 0 < d < gap and (best is None or abs(gap - 2 * d) < abs(gap - 2 * best[0])): best = (d, x, y)
        if not best: break
        d, x, y = best; x["owner"] = f"BDR {lo + 1}"
        if y: y["owner"] = f"BDR {hi + 1}"
        sums[hi] -= d; sums[lo] += d

def write_bob(top, n_bdr):
    out = SP.out_dir(); os.makedirs(out, exist_ok=True)
    rows = {f"BDR {i + 1}": [] for i in range(n_bdr)}
    for a in top: rows[a["owner"]].append(a)
    sums = {k: round(sum(a["priority"] for a in v), 1) for k, v in rows.items()}
    mean = sum(sums.values()) / n_bdr; spread = max(sums.values()) - min(sums.values())
    L = [f"# Book of Business (top {len(top)} accounts, {n_bdr} BDRs)", "",
         "Rules applied: 1) current customers are already removed from the ranking; 2) balanced by sum of priority, not by count "
         "(greedy: highest priority first, each account to the BDR with the lowest sum); 3) specialisation kept softly: among BDRs within 1 point of the lowest sum, "
         "the one already holding most of that segment gets it, so a segment is concentrated but not owned outright; a final swap pass moves accounts between the richest and poorest BDR while the gap shrinks. "
         "Not applied: rule 1 for open deals at an AE (no deal data), rules 4 and 5 (use it or lose it, monthly review: need touch history, they start after the first month).", "",
         f"Spread: max {max(sums.values()):.1f}, min {min(sums.values()):.1f}, difference {spread:.1f} = {spread / mean * 100:.1f}% of the mean {mean:.1f}.", "",
         "| BDR | Accounts | Priority sum | Segment mix |", "|---|---|---|---|"]
    for k, v in rows.items():
        mix = defaultdict(int)
        for a in v: mix[a["segment"]] += 1
        L.append(f"| {k} | {len(v)} | {sums[k]} | {', '.join(f'{s} {c}' for s, c in sorted(mix.items(), key=lambda t: -t[1]))} |")
    for k, v in rows.items():
        L += ["", f"## {k} (priority sum {sums[k]}, {len(v)} accounts)", "", "| Rank | Company | Segment | Priority |", "|---|---|---|---|"]
        L += [f"| {a['rank']} | {a['supplier']} | {a['segment']} | {a['priority']} |" for a in sorted(v, key=lambda a: a["rank"])]
    open(os.path.join(out, "book-of-business.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    return sums, spread / mean * 100

def dd(x): return x.strftime("%Y-%m-%d") if x else "not stated"
def gbp(v): return f"{v:,.0f}" if v else "n/a"

HS_SIZE = ["Bid team band", "Est. bid writers", "Est. seats", "Est. deal GBP per year", "Est. bids per year", "Median bids received", "Size score", "Weighted wins"]
HS_IMPORT = ["Company name", "Companies House number", "Priority score", "Fit score", "Timing score", "Main signal", "Contract end date", "Contract value GBP", "Segment", "BDR owner", "Notice link", "Lifecycle stage"]
HS_UPDATE = ["Record ID", "Company name", "Company Domain Name", "Industry", "Country/Region", "Description", "Fit score", "Timing score", "Priority score", "Contract end date", "Contract value GBP", "Segment", "Notice link"]
def write_hubspot(out, top):
    """Rebuild both HubSpot CSVs from the current top list. Record ID, domain and industry are carried over from the old update file by company name."""
    old = {}
    p = os.path.join(out, "hubspot-update-companies.csv")
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding="utf-8", newline="")): old[r["Company name"]] = r
    def size(a): return [a["band"], a["writers"], a["seats"], a["deal_gbp"], a["est_bids"], "" if a["median_bids_received"] is None else a["median_bids_received"], a["size"], a["competitive_wins"]]
    with open(os.path.join(out, "hubspot-import-companies.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(HS_IMPORT + HS_SIZE)
        for a in top:
            s = a["sig"]
            w.writerow([a["supplier"], a["coh"] or "", a["priority"], a["fit"], a["timing"], a["signal"], dd(s["end"]) if s["end"] else "", s["value"] or "", a["segment"], a["owner"], s["url"], "lead"] + size(a))
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(HS_UPDATE + HS_SIZE)
        for a in top:
            s = a["sig"]; o = old.get(a["supplier"], {})
            w.writerow([o.get("Record ID", ""), a["supplier"], o.get("Company Domain Name", ""), o.get("Industry", ""), "United Kingdom", "Why call now: " + a["why"],
                        a["fit"], a["timing"], a["priority"], dd(s["end"]) if s["end"] else "", s["value"] or "", a["segment"], s["url"]] + size(a))

def write_outputs(top, meta, excl_table):
    out = SP.out_dir(); os.makedirs(out, exist_ok=True)
    head = [f"# Ranked accounts (top {len(top)}), v2", "",
            f"- Run: {meta['run']}. Data date: newest notice {dd(meta['newest'])}, oldest {dd(meta['oldest'])}. Window label: notices dated {dd(meta['oldest'])} to {dd(meta['newest'])} "
            f"({meta['span']} days), requested --days {meta['days']}.",
            f"- Notices per source: " + "; ".join(f"{SOURCES[s]}: {meta['rels'][s]} releases read, {meta['rows'][s]} supplier rows kept after CPV and ICP" for s in SOURCES) + ".",
            f"- Suppliers after merge: {meta['suppliers']} (Companies House number first, then normalised name).",
            f"- Contracts Finder: {meta['cf_status']}", "",
            "Excluded by ICP rule (distinct suppliers):", "", "| Rule | By name keyword | By OCDS field | Total |", "|---|---|---|---|"]
    head += [f"| {r} | {k} | {f} | {k + f} |" for r, k, f in excl_table]
    ce = meta["customers_excluded"]
    head.insert(5, f"- Known customers removed from the ranking: {ce['count']}" + (f" ({', '.join(ce['names'])})" if ce["names"] else "") + ".")
    c = meta["cfg"]
    head += ["", f"Fit (0-100, smooth) = award count over full cached history (saturating, weight {c['fit_w_awards']:.0f}) + total value (log, {c['fit_w_value']:.0f}) + distinct buyers ({c['fit_w_buyers']:.0f}) "
             f"+ lookalike to known customers ({c['fit_w_lookalike']:.0f}) + UK region ({c['fit_w_uk']:.0f}). "
             f"Timing = sum, cap {c['timing_cap']:.0f}: contract (value GBP {meta['min_value']:,.0f} or more) ends in {c['retender_far_min_m']:.0f}-{c['retender_far_max_m']:.0f} months {c['retender_w_far']:.0f}, under {c['retender_far_min_m']:.0f} months {c['retender_w_near']:.0f}; "
             f"fresh award {c['award_w']:.0f} (framework {c['award_w_framework']:.0f}) halving every {c['award_half_life_d']:.0f} days; open tender in a CPV group the supplier won in {c['live_w']:.0f} until its deadline. "
             f"Size (0-100) = estimated bid writers on a log scale (1 to {c['bt_writers_full']:.0f} writers): effort-weighted wins in {c['recent_months']:.0f}m (full {c['bt_eff_full']}, framework/DPS call-off {c['bt_eff_calloff']}, direct award {c['bt_eff_direct']}, unknown {c['bt_eff_unknown']}) / win rate {c['bt_win_rate']} = bids a year, / {c['bt_bids_per_writer']:.0f} bids per writer, cap {c['bt_cap']:.0f}; seats = max({c['bt_min_seats']:.0f}, writers) x GBP {c['bt_price_per_seat']:,.0f} a seat. "
             f"Priority = fit x timing / 100 x ({c['bt_size_floor']} + {1 - c['bt_size_floor']:.1f} x size / 100). Ties: biggest re-tender contract, then total value. Frameworks: max 2 accounts per notice. All weights live in profiles/{SP.profile_id()}/scoring.md (profile: {SP.profile_id()}).", "",
             "| # | Company | Segment | CH no. | Fit | Timing | Size | Band | Est. writers | Seats | Deal GBP/yr | Median bids rcvd | Priority | Why | Main signal | Date | Value GBP | End date (source) | Notice | Source |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, a in enumerate(top, 1):
        s = a["sig"]
        head.append(f"| {i} | {a['supplier']} | {a['segment']} | {' / '.join(a['cohs']) or 'not stated'} | {a['fit']} | {a['timing']} | {a['size']} | {a['band']} | {a['writers']} | {a['seats']} | {a['deal_gbp']:,} | {'n/a' if a['median_bids_received'] is None else a['median_bids_received']} | {a['priority']} | {a['why']} | {a['signal']} | {dd(s['date'])} | {gbp(s['value'])} | {dd(s['end'])} ({s['end_source']}) | [{s['notice']}]({s['url']}) | {s['source']} |")
    for seg in sorted({a["segment"] for a in top}, key=lambda s: (s == OTHER, s)):
        head += ["", f"## Top 5 per segment: {seg}", "", "| Rank | Company | Priority | Why |", "|---|---|---|---|"]
        head += [f"| {i} | {a['supplier']} | {a['priority']} | {a['why']} |" for i, a in enumerate(top, 1) if a["segment"] == seg][:5]
    open(os.path.join(out, "ranked-accounts.md"), "w", encoding="utf-8").write("\n".join(head) + "\n")
    with open(os.path.join(out, "ranked-accounts.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "company", "ch_number", "fit", "timing", "size", "band", "est_bids", "competitive_wins", "est_writers", "seats", "deal_gbp", "median_bids_received", "priority", "why", "main_signal", "date", "value_gbp", "end_date", "end_source", "notice_link", "source", "segment", "owner"])
        for i, a in enumerate(top, 1):
            s = a["sig"]
            w.writerow([i, a["supplier"], a["coh"] or "not stated", a["fit"], a["timing"], a["size"], a["band"], a["est_bids"], a["competitive_wins"], a["writers"], a["seats"], a["deal_gbp"], "" if a["median_bids_received"] is None else a["median_bids_received"], a["priority"], a["why"], a["signal"], dd(s["date"]), s["value"] or "", dd(s["end"]), s["end_source"], s["url"], s["source"], a["segment"], a["owner"]])
    js = []
    for i, a in enumerate(top, 1):
        # all notices for the 3 accounts with briefs (the number check needs them); for the rest the newest 8 and the signal notice
        keep = a["rows"] if i <= 3 else a["rows"][:8] + [x for x in a["rows"][8:] if x["notice"] == a["sig"]["notice"]][:1]
        js.append(dict(rank=i, company=a["supplier"], segment=a["segment"], owner=a["owner"], ch_number=a["coh"], ch_numbers=a["cohs"], strategic_supplier=a["strategic_supplier"], sme=a["sme"], sme_share=a["sme_share"], growth=a["growth"], fit=a["fit"], timing=a["timing"], size=a["size"], band=a["band"], est_writers=a["writers"], seats=a["seats"], deal_gbp=a["deal_gbp"], est_bids=a["est_bids"], competitive_wins=a["competitive_wins"], wins_breakdown=a["wins_breakdown"], median_bids_received=a["median_bids_received"], median_bids_awards=a["median_bids_awards"], priority=a["priority"], writers_est_model=a.get("writers_est", a["writers"]), bid_team_headcount=a.get("headcount"), headcount_source=a.get("headcount_source", "estimate"), headcount_flag=a.get("headcount_flag"), headcount_sample=a.get("headcount_sample", False), signals=a.get("signals"), why=a["why"], lookalike=a["lookalike"], lookalike_like=a["lookalike_like"], open_tenders=a["open_tenders"], main_signal=a["signal"],
                       signal_notice=a["sig"]["notice"], numbers=a["numbers"], total_value_gbp=a["total"], regions_uk=any(x["uk"] for x in a["rows"]),
                       notices=[dict(id=x["notice"], url=x["url"], source=x["source"], buyer=x["buyer"], title=x["title"], value=x["value"], date=dd(x["date"]),
                                     end_date=dd(x["end"]), end_source=x["end_source"], supplier_count=x["supplier_count"], framework=x["framework"]) for x in keep]))
    write_hubspot(out, top)
    json.dump(dict(meta={k: (v if not isinstance(v, datetime) else v.isoformat()) for k, v in meta.items() if k != 'cfg'}, accounts=js), open(os.path.join(out, "accounts.json"), "w", encoding="utf-8"), indent=1)

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=SP.DEFAULT, help="seller profile id = folder in profiles/ (default autogenai); output goes to output/ for the default, output/<id>/ for others")
    ap.add_argument("--days", type=int, default=None, help="scoring window in days (default 30 online; offline uses everything cached unless given)")
    ap.add_argument("--max-pages", type=int, default=400)
    ap.add_argument("--min-value", type=float, default=100000, help="smallest contract (GBP) that counts as a re-tender signal")
    ap.add_argument("--history-days", type=int, default=365, help="online: fill the cache back this many days if it is older than that gap")
    ap.add_argument("--offline", action="store_true", help="reuse the gzip cache in cache/ without fetching")
    ap.add_argument("--headcount", default=None, help="CSV of real bid-team headcount from Clay / Sales Navigator (account or people level, see enrichment.py); overrides the estimate. A SAMPLE file writes to output/sample-enriched/")
    ap.add_argument("--signals", default=None, help="folder of connector outputs (connectors/out or connectors/out/sample): intent, site visits, hiring, Tussell bids -> Timing and Size (see signals.py). SAMPLE data writes to output/sample-enriched/")
    ap.add_argument("--as-of", default=None, help="score as if now were this UTC time (YYYY-MM-DD or YYYY-MM-DDTHH:MM); makes offline demo runs repeatable")
    a = ap.parse_args(); SP.set_profile(a.profile); now = datetime.now(timezone.utc)
    if a.as_of: now = datetime.fromisoformat(a.as_of).replace(tzinfo=timezone.utc)
    os.makedirs(os.path.join(HERE, "cache"), exist_ok=True)
    rules = load_icp(SP.path("icp.md"))
    cfg_base = load_scoring(); FRAMEWORK_MIN_SUPPLIERS = int(cfg_base["framework_min_suppliers"])
    days_label = a.days if a.days is not None else int(cfg_base["default_days"])
    capped, cf_status = [], ""
    if a.offline:
        rel = load_awards(days_label, now)
        cf_status = "read from cache/cf_award.json.gz (offline)." if rel["cf"] else "no cf cache found (offline run), source skipped."
    else:
        with only_one(os.path.join(CACHE, ".lock"), "download"):
            res = refresh_all(now, a.history_days, max_pages=a.max_pages)
            failed = [f"{s} {stage}: {st}" for (s, stage), st in res.items() if isinstance(st, str)]
            if not failed:
                try: fill_empty_days(now, a.history_days, a.max_pages)
                except RuntimeError as e: failed = [f"empty days: {e}"]
        if failed: raise SystemExit("Download failed, output/ left as it was. " + " | ".join(failed))
        for (s, stage), st in res.items():
            if isinstance(st, dict) and st["capped"] and stage == "award": capped.append(s.upper())
        rel = load_awards(days_label, now)
        st = res[("cf", "award")]
        cf_status = f"live, works without a key ({len(rel['cf'])} award releases in window)." if isinstance(st, dict) else f"PLANNED, fetch failed: {st}"
    if not any(rel.values()):  # stop before anything in output/ is touched
        raise SystemExit("No notices to score: no saved notices in cache/. Run without --offline first: it downloads 12 months of public notices (about an hour, no key needed).")
    empty = {SOURCES[s]: [str(d) for d in ds] for s, ds in empty_days(now, days_label).items() if ds}
    excluded = defaultdict(lambda: {"keyword": set(), "field": set()})
    rows_by = {s: extract(rel[s], s, rules, excluded) for s in SOURCES}
    rows = [x for s in SOURCES for x in rows_by[s]]
    by = merge(rows)
    from icp_profile import award_rows, build_profile, supplier_groups, is_customer
    all_rows = award_rows(rel)
    from icp_profile import customer_patterns
    if customer_patterns():
        profile = build_profile(all_rows); groups = supplier_groups(all_rows)
    else:  # no customers list: no lookalike (weight must be 0 in scoring.md)
        profile, groups = None, {}
        assert cfg_base["fit_w_lookalike"] == 0, "customers.md is empty: set fit_w_lookalike to 0 in scoring.md"
    cust_names = sorted({x["supplier"] for xs in by.values() for x in xs if is_customer(x["supplier"])} | set(profile["customers_found"] if profile else []))
    n_before = len(by)
    by = {k: xs for k, xs in by.items() if not any(is_customer(x["supplier"]) for x in xs)}
    cust_count = n_before - len(by)
    open_by_grp = defaultdict(list)
    for t in load_open_tenders(now):
        c = re.sub(r"\D", "", t["cpv"]); D = int(cfg_base["live_cpv_digits"])
        if len(c) >= D and c[2:D].strip("0"): open_by_grp[c[:D]].append(t)  # skip division-only tender codes
    cfg = dict(cfg_base); cfg["retender_min_value"] = a.min_value if a.min_value != 100000 else cfg["retender_min_value"]
    acc = score(by, now, cfg, profile, groups, None, open_by_grp)
    hc_note = "none (estimate only)"
    if a.headcount:
        import enrichment
        table = enrichment.load_headcount(a.headcount)
        hit = enrichment.apply_headcount(acc, table, cfg, SP.size_basis())
        sample = any(e["sample"] for e in table.values())
        if sample:  # never overwrite the real outputs with made-up numbers
            sdir = os.path.join(SP.out_dir(), "sample-enriched"); SP.out_dir = lambda pid=None: sdir
        hc_note = f"{os.path.basename(a.headcount)}: {len(table)} companies, {hit} scored accounts matched" + (" (SAMPLE, not real data)" if sample else "")
        print("headcount import:", hc_note)
    sig_note = "none"
    if a.signals:
        import signals as SIG
        stable = SIG.load_signals(a.signals)
        shit = SIG.apply_signals(acc, stable, cfg, SP.size_basis())
        ssample = any(e["sample"] for e in stable.values())
        if ssample:
            sdir = os.path.join(SP.out_dir(), "sample-enriched") if not SP.out_dir().endswith("sample-enriched") else SP.out_dir(); SP.out_dir = lambda pid=None: sdir
        sig_note = f"{os.path.basename(os.path.normpath(a.signals))}: {len(stable)} companies, {shit} scored accounts matched" + (" (SAMPLE, not real data)" if ssample else "")
        print("signals import:", sig_note)
    top = top20(acc, int(cfg["per_notice_cap"]), int(cfg["top_n"]))
    segs = load_segments()
    for i, t in enumerate(top, 1): t["segment"] = segment_of(t, segs); t["rank"] = i
    book_of_business(top, int(cfg["bdr_count"]))
    sums, spread_pct = write_bob(top, int(cfg["bdr_count"]))
    dates = [x["date"] for x in rows if x["date"]]
    newest, oldest = (max(dates), min(dates)) if dates else (None, None)
    meta = dict(profile=SP.profile_id(), min_value=a.min_value, run=now.strftime("%Y-%m-%d %H:%M UTC") + (f" (capped by --max-pages: {', '.join(capped)}, not all notices read)" if capped else ""),
                days=days_label, newest=newest, oldest=oldest, span=(newest - oldest).days if dates else 0,
                newest_by_source={SOURCES[s]: dd(max((x["date"] for x in rows_by[s] if x["date"]), default=None)) for s in SOURCES},
                empty_days=empty, rels={s: len(rel[s]) for s in SOURCES}, rows={s: len(rows_by[s]) for s in SOURCES}, suppliers=n_before, cf_status=cf_status,
                customers_excluded=dict(count=cust_count, names=cust_names), headcount_import=hc_note, signals_import=sig_note, cfg=cfg, open_tenders_loaded=sum(len(v) for v in open_by_grp.values()))
    excl_table = [(r, len(excluded[r]["keyword"]), len(excluded[r]["field"] - excluded[r]["keyword"])) for r in rules]
    write_outputs(top, meta, excl_table)
    print(f"releases {meta['rels']}, rows {meta['rows']}, suppliers {len(by)}, CF: {cf_status}")
    print("Excluded by rule (suppliers):"); print("rule | keyword | field | total")
    for r, k, f in excl_table: print(f"{r} | {k} | {f} | {k + f}")
    print(f"top-{len(top)} written to {os.path.relpath(SP.out_dir(), HERE)}/ranked-accounts.md, .csv, accounts.json")
    print(f"book-of-business.md: sums {sums}, spread {spread_pct:.1f}% of mean")
    seg_n = defaultdict(int)
    for t in top: seg_n[t["segment"]] += 1
    print("segments in top:", dict(seg_n))
