"""Paid-tool signals into the score. Standard library only.

Reads connector outputs (connectors/out/*.json, or connectors/out/sample/*.json) and changes accounts in place:
  site_visits_30d, pricing_page_visit   (Lead Forensics)  -> Timing points
  intent_surge                          (Bombora / G2)    -> Timing points
  hiring_bid_roles_90d                  (Reed job ads)    -> Timing points; open roles add to the team (seats)
  est_bids_tussell                      (Tussell/Stotles) -> replaces award-based est. bids when no real headcount
All weights live in profiles/<id>/scoring.md (keys sig_*). A weight of 0 switches a signal off.
Order in fetch_and_score: score -> headcount (enrichment.py) -> signals -> rank.
"""
import json
import math
from pathlib import Path

import enrichment

SOURCES = ("lead_forensics", "intent", "reed_jobs", "tussell", "stotles")  # only these files are read: outcomes.json etc. are not signals
FIELDS = ("site_visits_30d", "pricing_page_visit", "intent_surge", "hiring_bid_roles_90d", "est_bids_tussell")


def _num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def load_signals(folder):
    """{('ch', no) or ('name', norm): {field: value, 'sources': [...], 'sample': bool}} from the signal connectors' JSON files in folder."""
    table = {}
    for p in sorted(Path(folder).glob("*.json")):
        if p.stem not in SOURCES:
            continue
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        rows = doc.get("rows", []) if isinstance(doc, dict) else []
        for r in rows:
            vals = {f: _num(r.get(f)) for f in FIELDS if _num(r.get(f)) is not None}
            if not vals or not r.get("company"):
                continue
            key = ("ch", enrichment.norm_ch(r["ch_number"])) if r.get("ch_number") else ("name", enrichment.norm(r["company"]))
            e = table.setdefault(key, {"company": r["company"], "sources": [], "sample": False})
            for f, v in vals.items():  # two tools for one field: keep the larger reading
                e[f] = max(v, e.get(f, v))
            src = str(r.get("source", "") or doc.get("connector", p.stem))
            if src not in e["sources"]:
                e["sources"].append(src)
            e["sample"] = e["sample"] or bool(doc.get("sample")) or src.upper().startswith("SAMPLE")
    return table


def match_all(a, table):
    """Merge every signal entry for this account: each of its CH numbers and its name (Reed rows have no CH number)."""
    keys = [("ch", enrichment.norm_ch(c)) for c in (a.get("cohs") or ([a["coh"]] if a.get("coh") else []))]
    keys.append(("name", enrichment.norm(a["supplier"])))
    found = [table[k] for k in dict.fromkeys(keys) if k in table]
    if not found:
        return None
    e = {"company": found[0].get("company", ""), "sources": [], "sample": False}
    for x in found:
        for f in FIELDS:
            if f in x:
                e[f] = max(x[f], e.get(f, x[f]))
        e["sources"] += [s for s in x["sources"] if s not in e["sources"]]
        e["sample"] = e["sample"] or x["sample"]
    return e


def _sat(x, half):
    return x / (x + half) if x > 0 and half > 0 else 0.0


def _resize(a, C, basis):
    """Seats, deal, size and band from a['writers'] (and a['est_bids'] for the bids basis)."""
    from fetch_and_score import log_scale  # lazy: avoid a cycle at import time
    w = a["writers"]
    a["band"] = "none" if not w else "small" if w <= 3 else "mid" if w <= 15 else "large"
    if basis == "bids":
        units = a["est_bids"] * C["bt_outsourced_share"]
        a["units"], a["seats"] = round(units, 1), 0
        a["deal_gbp"] = round(units * C["bt_price_per_bid"])
        a["size"] = round(100 * log_scale(units, 1, C["bt_units_full"]), 1)
    else:
        a["seats"] = max(int(C["bt_min_seats"]), w) if w else 0
        a["units"] = a["seats"]
        a["deal_gbp"] = round(a["seats"] * C["bt_price_per_seat"])
        a["size"] = round(100 * log_scale(w, 1, C["bt_writers_full"]), 1)


def _priority(a, C):
    sme = a.get("sme")
    mult = min(C["band_mult_" + a["band"]], C["nonsme_mult"] if sme is False else C["band_mult_mid"] if sme is None else 1)
    return round(a["fit"] * a["timing"] / 100 * (C["bt_size_floor"] + (1 - C["bt_size_floor"]) * a["size"] / 100) * mult, 2)


def timing_points(e, C):
    """Extra Timing points from one account's signals, and the words for the why line."""
    pts, words = 0.0, []
    v = e.get("site_visits_30d") or 0
    if v and C["sig_w_visits"]:
        pts += C["sig_w_visits"] * _sat(v, C["sig_visits_half"]); words.append(f"{v:g} site visits in 30d")
    if e.get("pricing_page_visit") and C["sig_w_pricing"]:
        pts += C["sig_w_pricing"]; words.append("viewed pricing page")
    if e.get("intent_surge") and C["sig_w_intent"]:
        pts += C["sig_w_intent"]; words.append("intent surge on bid software")
    h = e.get("hiring_bid_roles_90d") or 0
    if h and C["sig_w_hiring"]:
        pts += C["sig_w_hiring"] * _sat(h, C["sig_hiring_half"]); words.append(f"{h:g} bid role{'s' if h != 1 else ''} advertised in 90d")
    return round(pts, 1), words


def apply_signals(accounts, table, cfg, basis="writers"):
    """Apply signals in place, re-rank. Returns the matched count."""
    C, hit = cfg, 0
    for a in accounts:
        a.setdefault("signals", None)
        e = match_all(a, table)
        if not e:
            continue
        hit += 1
        words = []
        tb = e.get("est_bids_tussell")
        if tb and C["sig_use_tussell"] and (basis == "bids" or a.get("headcount") is None):  # seats: a real headcount beats any estimate
            a.setdefault("writers_est", a["writers"])  # the award-based model estimate stays in writers_est_model
            a["est_bids_awards"] = a.get("est_bids")
            a["est_bids"] = round(tb, 1)
            if a.get("headcount") is None:
                a["writers"] = min(int(C["bt_cap"]), math.ceil(tb / C["bt_bids_per_writer"] - 1e-9)) if tb > 0 else 0
            words.append(f"{tb:g} bids a year per Tussell/Stotles")
        h = int(e.get("hiring_bid_roles_90d") or 0)
        if h and C["sig_hiring_adds_seats"] and basis != "bids":  # the team after hiring: current + open roles
            a["writers"] = min(int(C["bt_cap"]), a["writers"] + h)
        _resize(a, C, basis)
        pts, tw = timing_points(e, C)
        a["timing"] = round(min(C["timing_cap"], a["timing"] + pts), 1)
        a["priority"] = _priority(a, C)
        words += tw
        a["signals"] = dict({f: e[f] for f in FIELDS if f in e}, timing_points=pts, sources=e["sources"], sample=e["sample"])
        if words:
            a["why"] = ("SAMPLE " if e["sample"] else "") + "signals: " + ", ".join(words) + "; " + a["why"]
        if "numbers" in a:
            a["numbers"].update(seats=a["seats"], deal_gbp=a["deal_gbp"], size=a["size"], band=a["band"])
    accounts.sort(key=lambda a: (-a["priority"], -a.get("retender_value", 0), -a.get("total", 0), a["supplier"]))
    return hit
