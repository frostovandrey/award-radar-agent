"""HubSpot activation: sequence enrolments (out) and closed-deal outcomes (back). Standard library only.

  python -m connectors.hubspot [--sample]            dry run: enrolment plan + outcomes (sample file, or live read)
  python -m connectors.hubspot --enrol               enrol tier A bid contacts in the sequence (needs the key + ids below)

Key HUBSPOT_TOKEN; enrolment also needs HUBSPOT_SEQUENCE_ID and HUBSPOT_SENDER_EMAIL.
Sequences need Sales Hub Professional or Enterprise; on a lower plan HubSpot answers 403 and nothing is enrolled.
The HTTP client, paging and token scrubbing are reused from crm/hubspot_sync.py (not edited).
Outcomes: deals named "Tender signal - <company>" -> rows in the fixed outcomes schema (OUTCOME_COLUMNS),
written to connectors/out/outcomes.json (sample: out/sample/outcomes.json). feedback.py reads that file.
Assumptions to confirm on the real portal: deal properties seats_sold and closed_lost_reason exist; the
enrolments endpoint takes {sequenceId, contactId, senderEmail}; the `holdout` flag comes from accounts.json.
"""
import argparse
import json
import sys
from pathlib import Path

from . import base
from .base import ConnectorError

from crm import common as crm_common, hubspot_sync as hs

NAME = "hubspot"
KEY = "HUBSPOT_TOKEN"
OUTCOMES = "outcomes"
OUTCOME_COLUMNS = ["company", "ch_number", "tier", "band", "fit", "timing", "size", "est_bids", "writers_est_model",
                   "bid_team_headcount", "site_visits_30d", "intent_surge", "hiring_bid_roles_90d", "holdout",
                   "meetings", "outcome", "seats_sold", "amount_gbp", "close_date", "loss_reason", "source"]
TIER_A_MAX = crm_common.TIER_MAX_RANK["A"]
TIER_B_MAX = crm_common.TIER_MAX_RANK["B"]
DEAL_PREFIX = "Tender signal - "
DEAL_PROPS = ["dealname", "amount", "seats_sold", "closedate", "hs_is_closed", "hs_is_closed_won", "closed_lost_reason"]
COMPANY_PROPS = ["name", "tender_tier", "est_bid_writers", "tender_priority"]


# ---------- shared inputs (nooks.py and slack.py reuse these) ----------

def load_accounts(sample=False, path=None):
    """Accounts sorted by rank. Real: output/accounts.json; sample: output/sample-enriched/accounts.json."""
    p = path or (base.DEMO / "output" / ("sample-enriched" if sample else "") / "accounts.json")
    try:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
    except OSError as e:
        raise ConnectorError("accounts file missing: %s" % p) from e
    accs = sorted(data["accounts"], key=lambda a: int(a.get("rank") or 10 ** 6))
    return crm_common.mark_holdout(accs, Path(p).parent / "feedback" / "holdout.json")


def load_contacts(sample=False):
    """Clay rows (company, ch_number, contacts[]) from connectors/out[/sample]/clay.json; sample falls back to the sample CSV."""
    p = base.out_path("clay", sample)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8")).get("rows", [])
    if sample:
        from . import clay
        return clay.fetch(sample=True)
    raise ConnectorError("no %s: run `python -m connectors.clay` first" % p.relative_to(base.DEMO).as_posix())


def contacts_for(account, contact_rows):
    """The contacts list of the Clay row that matches this account (ch_number first, then company name)."""
    ch = str(account.get("ch_number") or "")
    nums = {str(x) for x in account.get("ch_numbers") or []} | ({ch} if ch else set())
    name = account["company"].strip().lower()
    for r in contact_rows:
        if (r.get("ch_number") and str(r["ch_number"]) in nums) or r.get("company", "").strip().lower() == name:
            return list(r.get("contacts") or [])
    return []


# ---------- enrolments ----------

def plan_enrolments(accounts, contacts, sequence_id=None, sender_email=None):
    """Tier A accounts (rank <= 10) x their Clay contacts that have an email -> one entry per contact."""
    plan, seen, skipped = [], set(), 0
    for a in sorted(accounts, key=lambda a: int(a.get("rank") or 10 ** 6)):
        if int(a.get("rank") or 10 ** 6) > TIER_A_MAX or a.get("holdout"):
            continue
        for c in contacts_for(a, contacts):
            email = (c.get("email") or "").strip().lower()
            if not email or email in seen:
                skipped += 1
                continue
            seen.add(email)
            plan.append({"rank": a["rank"], "company": a["company"], "owner": a.get("owner", ""), "contact": c.get("name", ""),
                         "title": c.get("title", ""), "email": email, "sequenceId": sequence_id, "senderEmail": sender_email})
    return {"enrolments": plan, "skipped_no_email_or_duplicate": skipped}


def enrol(client, plan, sequence_id, sender_email):
    """Resolve each email to a HubSpot contact id, then POST the enrolment. Returns {enrolled, unresolved, failed, stopped}."""
    res = {"enrolled": [], "unresolved": [], "failed": [], "stopped": ""}
    for e in plan["enrolments"]:
        try:
            _, r = client.request("POST", "/crm/v3/objects/contacts/search", {
                "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": e["email"]}]}],
                "properties": ["email"], "limit": 1})
            if not r.get("results"):
                res["unresolved"].append(e["email"])
                continue
            client.request("POST", "/automation/v4/sequences/enrollments", {
                "sequenceId": sequence_id, "contactId": r["results"][0]["id"], "senderEmail": sender_email})
            res["enrolled"].append(e["email"])
        except hs.HubSpotError as ex:
            if "HTTP 403" in str(ex):
                res["stopped"] = "HTTP 403: sequences need Sales Hub Professional or Enterprise and the sequences scope"
                break
            res["failed"].append({"email": e["email"], "error": str(ex)[:160]})
    return res


# ---------- outcomes ----------

def _num(v):
    return "" if v in (None, "") else v


def read_outcomes(client, accounts=None):
    """Deals named 'Tender signal - *' + their company props -> outcomes rows (schema OUTCOME_COLUMNS)."""
    by_name = {a["company"].strip().lower(): a for a in accounts or []}
    deals = [d for d in hs._paged_search(client, "/crm/v3/objects/deals/search", {
        "filterGroups": [{"filters": [{"propertyName": "dealname", "operator": "CONTAINS_TOKEN", "value": "tender"}]}],
        "properties": DEAL_PROPS}) if (d["properties"].get("dealname") or "").startswith(DEAL_PREFIX)]
    comp_of, meetings = {}, {}
    for i in range(0, len(deals), 100):
        chunk = [{"id": d["id"]} for d in deals[i:i + 100]]
        _, r = client.request("POST", "/crm/v4/associations/deals/companies/batch/read", {"inputs": chunk})
        for res in r.get("results", []):
            to = res.get("to", [])
            if to:
                comp_of[str((res.get("from") or {}).get("id"))] = str(to[0].get("toObjectId", to[0].get("id")))
        _, r = client.request("POST", "/crm/v4/associations/deals/meetings/batch/read", {"inputs": chunk})
        for res in r.get("results", []):
            meetings[str((res.get("from") or {}).get("id"))] = len(res.get("to", []))
    cids = sorted(set(comp_of.values()))
    comps = {}
    for i in range(0, len(cids), 100):
        _, r = client.request("POST", "/crm/v3/objects/companies/batch/read",
                              {"inputs": [{"id": c} for c in cids[i:i + 100]], "properties": COMPANY_PROPS})
        for c in r.get("results", []):
            comps[c["id"]] = c.get("properties", {})
    rows = []
    for d in deals:
        p = d["properties"]
        cp = comps.get(comp_of.get(d["id"], ""), {})
        name = (cp.get("name") or p["dealname"][len(DEAL_PREFIX):]).strip()
        acc = by_name.get(name.lower(), {})
        sig = acc.get("signals") or {}
        closed = str(p.get("hs_is_closed", "")).lower() == "true"
        won = str(p.get("hs_is_closed_won", "")).lower() == "true"
        outcome = "won" if won else ("lost" if closed else "open")
        rows.append({
            "company": name, "ch_number": acc.get("ch_number", ""),
            "tier": cp.get("tender_tier") or "", "band": acc.get("band", ""),
            "fit": _num(acc.get("fit")), "timing": _num(acc.get("timing")), "size": _num(acc.get("size")),
            "est_bids": _num(acc.get("est_bids")),
            "writers_est_model": _num(cp.get("est_bid_writers") or acc.get("writers_est_model")),
            "bid_team_headcount": _num(acc.get("bid_team_headcount")),
            "site_visits_30d": _num(sig.get("site_visits_30d")), "intent_surge": _num(sig.get("intent_surge")),
            "hiring_bid_roles_90d": _num(sig.get("hiring_bid_roles_90d")),
            "holdout": int(bool(acc.get("holdout"))), "meetings": meetings.get(d["id"], 0), "outcome": outcome,
            "seats_sold": _num(p.get("seats_sold")) if won else "",
            "amount_gbp": _num(p.get("amount")) if won else "",
            "close_date": (p.get("closedate") or "")[:10] if closed else "",
            "loss_reason": (p.get("closed_lost_reason") or "") if outcome == "lost" else "",
            "source": "hubspot"})
    return rows


def fetch(sample=False, client=None, path=None, accounts=None):
    if sample:
        return base.load_sample(OUTCOMES)
    client = client or make_client()
    if client is None:
        return base.load_sample(OUTCOMES)
    return read_outcomes(client, accounts)


def make_client(transport=None):
    token = base.env(KEY)
    if not token:
        return None
    return hs.Client(token, transport=transport)


# ---------- CLI ----------

def main(argv=None, client=None):
    ap = argparse.ArgumentParser(prog="python -m connectors.hubspot")
    ap.add_argument("--sample", action="store_true", help="use connectors/samples and out/sample (no network)")
    ap.add_argument("--enrol", action="store_true", help="really enrol contacts (default: dry run)")
    a = ap.parse_args(sys.argv[1:] if argv is None else argv)
    client = client or make_client()
    sample = a.sample or client is None
    try:
        accounts = load_accounts(sample)
        try:
            contacts = load_contacts(sample)
        except ConnectorError:
            contacts = []
        seq, sender = base.env("HUBSPOT_SEQUENCE_ID"), base.env("HUBSPOT_SENDER_EMAIL")
        plan = plan_enrolments(accounts, contacts, seq, sender)
        plan_path = base.out_path("hubspot-enrolments", sample)
        plan_path.parent.mkdir(parents=True, exist_ok=True)
        plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        note = "dry run"
        if a.enrol:
            if sample or not (seq and sender):
                print("hubspot: FAIL --enrol needs HUBSPOT_TOKEN, HUBSPOT_SEQUENCE_ID and HUBSPOT_SENDER_EMAIL (not --sample)")
                return 1
            r = enrol(client, plan, seq, sender)
            note = "enrolled %d, unresolved %d, failed %d%s" % (len(r["enrolled"]), len(r["unresolved"]), len(r["failed"]),
                                                              (", STOPPED " + r["stopped"]) if r["stopped"] else "")
        rows = fetch(sample=sample, client=client, accounts=accounts)
    except (ConnectorError, hs.HubSpotError) as e:
        print("hubspot: FAIL %s" % e)
        return 1
    p = base.write_rows(OUTCOMES, rows, sample)
    print("hubspot: %s %d outcomes -> %s; %d enrolments planned (%s)" % (
        "SAMPLE" if sample else "LIVE", len(rows), p.relative_to(base.DEMO).as_posix(), len(plan["enrolments"]), note))
    return 0


if __name__ == "__main__":
    sys.exit(main())
