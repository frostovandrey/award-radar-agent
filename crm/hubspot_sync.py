"""HubSpot sync for the ranked tender-signal accounts. Stdlib only.

  python crm/hubspot_sync.py              dry run: print plan, write out/hubspot-plan.json
  python crm/hubspot_sync.py --apply      push to HubSpot (needs HUBSPOT_TOKEN)
  python crm/hubspot_sync.py --read-back  write out/crm-exclusions.json (needs HUBSPOT_TOKEN)
"""
import argparse
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request

try:
    from . import common
except ImportError:  # run as a script
    import common

BASE = "https://api.hubapi.com"
GROUP = "tender_signals"
# 6 of the 10 free-tier custom properties. No deal properties.
COMPANY_PROPS = [
    {"name": "tender_rank", "label": "Tender rank", "type": "number", "fieldType": "number"},
    {"name": "tender_tier", "label": "Tender tier", "type": "enumeration", "fieldType": "select",
     "options": [{"label": t, "value": t, "displayOrder": i} for i, t in enumerate(["A", "B", "C", "out"])]},
    {"name": "tender_priority", "label": "Tender priority", "type": "number", "fieldType": "number"},
    {"name": "est_bid_writers", "label": "Est. bid writers", "type": "number", "fieldType": "number"},
    {"name": "est_deal_gbp", "label": "Est. deal GBP", "type": "number", "fieldType": "number"},
    {"name": "tender_why_now", "label": "Tender why now", "type": "string", "fieldType": "textarea"},
]
SLEEP = 0.25  # 5 requests/sec account limit
OUT_TIER = "out"  # tier for accounts that left the ranking (company and deal are never deleted)
OPEN_WORK = ("IN_PROGRESS", "WAITING", "DEFERRED")  # BDR is working the task: keep its status and due date


class HubSpotError(Exception):
    pass


class Client:
    """Tiny HubSpot client. `transport(method, url, headers, body)` -> (status, dict) is injectable."""

    def __init__(self, token, transport=None, sleep=time.sleep, delay=SLEEP):
        self._token = token
        self.transport = transport or self._urllib
        self.sleep = sleep
        self.delay = delay
        self.calls = 0

    def _urllib(self, method, url, headers, body):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else {}), dict(r.headers)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw), dict(e.headers)
            except ValueError:
                return e.code, {"message": raw[:200].decode("utf-8", "replace")}, dict(e.headers)

    def request(self, method, path, body=None, ok=(200, 201, 204, 207), tolerate=()):
        headers = {"Authorization": "Bearer " + self._token, "Content-Type": "application/json"}
        for attempt in range(3):
            self.sleep(self.delay)
            self.calls += 1
            res = self.transport(method, BASE + path, headers, body)
            status, payload = res[0], res[1]
            rh = res[2] if len(res) > 2 else {}
            if status == 429 and attempt < 2:
                self.sleep(float(rh.get("Retry-After", 2)))
                continue
            break
        if status in ok or status in tolerate:
            return status, payload
        msg = str(payload.get("message", ""))[:200].replace(self._token, "***")
        raise HubSpotError("%s %s -> HTTP %s %s" % (method, path, status, msg))


# ---------- plan ----------

def months_add(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    day = min(d.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return dt.date(y, m, day)


def task_due(acc, today):
    """Contract end minus 6 months; fall back to 7 days before the nearest tender deadline; never in the past."""
    em = (acc.get("numbers") or {}).get("end_months")
    if em is not None:
        due = months_add(today, int(round(float(em))) - 6)
    else:
        dls = sorted(t["deadline"] for t in acc.get("open_tenders") or [] if t.get("deadline", "") >= today.isoformat())
        due = dt.date.fromisoformat(dls[0]) - dt.timedelta(days=7) if dls else today + dt.timedelta(days=7)
    return max(due, today + dt.timedelta(days=1))


def build_plan(accounts, ids=None, today=None, domains=None):
    ids = ids or {}
    today = today or dt.date.today()
    domains = domains or {}
    plan = {"generated": today.isoformat(), "group": GROUP,
            "properties": [p["name"] for p in COMPANY_PROPS], "deal_properties": [],
            "companies": [], "deals": [], "tasks": [], "dropped": []}
    plan["holdout_skipped"] = [a["company"] for a in accounts if a.get("holdout")]
    for pos, a in enumerate(accounts, 1):
        if a.get("holdout"):  # holdout: normal treatment, so no signal company props, deal or task (feedback.py measures the lift)
            continue
        name = a["company"]
        tier = common.tier_for(pos)
        props = {"name": name, "tender_rank": str(pos), "tender_tier": tier,
                 "tender_priority": str(a["priority"]), "est_bid_writers": str(a["est_writers"]),
                 "est_deal_gbp": str(a["deal_gbp"]), "tender_why_now": a["why"][:1000]}
        dom = domains.get(name) or a.get("domain")
        if dom:
            props["domain"] = dom
        action = "update" if name in ids.get("companies", {}) else ("upsert_by_domain" if dom else "search_then_create")
        plan["companies"].append({"company": name, "action": action, "properties": props})
        plan["deals"].append({"company": name,
                              "action": "update" if name in ids.get("deals", {}) else "create",
                              "properties": {"dealname": "Tender signal - " + name, "amount": str(a["deal_gbp"])}})
        due = task_due(a, today)
        # "update" reads the task first: completed -> left alone (new task only on a new signal), status never reset
        plan["tasks"].append({"company": name, "bdr": a["owner"], "signal": a["main_signal"], "notice": a.get("signal_notice", ""),
                              "action": "update" if name in ids.get("tasks", {}) else "create",
                              "properties": {"hs_task_subject": "Tender signal: %s (tier %s)" % (name, tier),
                                             "hs_task_body": a["why"][:2000] + "\nSignal: " + a["main_signal"] + ("\nNotice: " + a["signal_notice"] if a.get("signal_notice") else ""),
                                             "hs_timestamp": due.isoformat() + "T09:00:00Z",
                                             "hs_task_status": "NOT_STARTED",
                                             "hs_task_priority": "HIGH" if tier == "A" else "MEDIUM"}})
    # accounts synced before (in ids.json) that are no longer in the ranking: mark, never delete
    ranked = {a["company"] for a in accounts}
    for name in sorted(set(ids.get("companies", {})) - ranked):
        plan["dropped"].append({"company": name, "action": "mark_out",
                                "properties": {"tender_rank": "", "tender_tier": OUT_TIER},
                                "task": "close" if name in ids.get("tasks", {}) else "none"})
    c = lambda k: {x["action"]: sum(1 for y in plan[k] if y["action"] == x["action"]) for x in plan[k]}
    plan["counts"] = {"companies": c("companies"), "deals": c("deals"), "tasks": c("tasks"), "dropped": c("dropped")}
    return plan


# ---------- apply ----------

def load_ids(accounts=()):
    p = common.OUT / "ids.json"
    ids = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"companies": {}, "deals": {}, "tasks": {}}
    return follow_names(ids, accounts)


def follow_names(ids, accounts):
    """The same company under a new spelling ("Softcat Plc", now "Softcat PLC") keeps its HubSpot records: the saved
    name moves to the new spelling. Without this the sync would add a second company and mark the first one as out."""
    now = {a["company"] for a in accounts}
    form = lambda n: {"llp" if f.lower() == "llp" else "company" for f in re.findall(r"\b(?:llp|ltd|limited|plc)\b", n, re.I)}
    # "Baker Mills LLP" and "Baker Mills Ltd" are two firms; "Baker Mills" may be either
    alike = lambda n, m: common.norm(n) and common.norm(n) == common.norm(m) and (form(n) == form(m) or not form(n) or not form(m))
    saved = {n for part in ids.values() for n in part} - now
    for name in sorted(now - set(ids.get("companies", {}))):
        same = sorted(n for n in saved if alike(n, name))
        if len(same) > 1 or same and sum(alike(n, name) for n in now) > 1:  # a person has to choose
            print("CHECK BY HAND before --apply: %s may already be in HubSpot as %s" % (name, " or ".join(same)))
            continue
        if not same:
            continue
        for part in ids.values():
            if same[0] in part:
                part[name] = part.pop(same[0])
    return ids


def save_ids(ids):
    common.write_json(common.OUT / "ids.json", ids)


def owner_map(client):
    """BDR label (e.g. 'BDR 3') -> owner id, matched on name or email containing it."""
    _, r = client.request("GET", "/crm/v3/owners?limit=100")
    out = {}
    for o in r.get("results", []):
        hay = ("%s %s %s" % (o.get("firstName", ""), o.get("lastName", ""), o.get("email", ""))).lower().replace(" ", "")
        out[hay] = o["id"]
    return lambda label: next((i for h, i in out.items() if label.lower().replace(" ", "") in h), None)


def apply_plan(plan, client, ids):
    # 1 schema
    client.request("POST", "/crm/v3/properties/companies/groups",
                   {"name": GROUP, "label": "Tender signals", "displayOrder": -1}, tolerate=(409,))
    for p in COMPANY_PROPS:
        client.request("POST", "/crm/v3/properties/companies", dict(p, groupName=GROUP), tolerate=(409,))
    tier = next(p for p in COMPANY_PROPS if p["name"] == "tender_tier")  # adds "out" to a tier property made earlier
    client.request("PATCH", "/crm/v3/properties/companies/tender_tier", {"options": tier["options"]})
    # 2 companies
    cid = ids.setdefault("companies", {})
    upd = [c for c in plan["companies"] if c["company"] in cid]
    for i in range(0, len(upd), 50):
        client.request("POST", "/crm/v3/objects/companies/batch/update",
                       {"inputs": [{"id": cid[c["company"]], "properties": c["properties"]} for c in upd[i:i + 50]]})
    bydom = [c for c in plan["companies"] if c["action"] == "upsert_by_domain" and c["company"] not in cid]
    for i in range(0, len(bydom), 50):
        chunk = bydom[i:i + 50]
        _, r = client.request("POST", "/crm/v3/objects/companies/batch/upsert", {"inputs": [
            {"idProperty": "domain", "id": c["properties"]["domain"], "properties": c["properties"]} for c in chunk]})
        for c, res in zip(chunk, r.get("results", [])):
            cid[c["company"]] = res["id"]
    for c in plan["companies"]:
        if c["company"] in cid:
            continue
        _, r = client.request("POST", "/crm/v3/objects/companies/search", {
            "filterGroups": [{"filters": [{"propertyName": "name", "operator": "EQ", "value": c["company"]}]}],
            "properties": ["name"], "limit": 1})
        if r.get("results"):
            cid[c["company"]] = r["results"][0]["id"]
            client.request("PATCH", "/crm/v3/objects/companies/" + cid[c["company"]], {"properties": c["properties"]})
        else:
            _, r = client.request("POST", "/crm/v3/objects/companies", {"properties": c["properties"]})
            cid[c["company"]] = r["id"]
        save_ids(ids)
    save_ids(ids)
    # 3 deals
    _, r = client.request("GET", "/crm/v3/pipelines/deals")
    pipes = r.get("results", [])
    pipe = next((p for p in pipes if p.get("id") == "default"), pipes[0] if pipes else {"id": "default", "stages": []})
    stages = sorted(pipe.get("stages", []), key=lambda s: s.get("displayOrder", 0))
    first = stages[0]["id"] if stages else "appointmentscheduled"
    did = ids.setdefault("deals", {})
    for d in plan["deals"]:
        n = d["company"]
        if n in did:
            client.request("PATCH", "/crm/v3/objects/deals/" + did[n], {"properties": d["properties"]})
        else:
            body = {"properties": dict(d["properties"], pipeline=pipe["id"], dealstage=first),
                    "associations": [{"to": {"id": cid[n]}, "types": [
                        {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 341}]}]}
            _, r = client.request("POST", "/crm/v3/objects/deals", body)
            did[n] = r["id"]
        save_ids(ids)
    # 4 tasks
    find_owner = owner_map(client)
    tid = ids.setdefault("tasks", {})
    dead = ids.setdefault("tasks_deleted", {})  # company -> notice of a task the rep deleted
    known = read_tasks(client, [tid[t["company"]] for t in plan["tasks"] + plan.get("dropped", []) if t["company"] in tid])
    for t in plan["tasks"]:
        n = t["company"]
        props = dict(t["properties"])
        oid = find_owner(t["bdr"])
        if oid:
            props["hubspot_owner_id"] = oid
        if n in dead:
            if base_notice(dead[n]) == base_notice(t.get("notice", "")):
                continue  # deleted by the rep, same contract: stay away
            del dead[n]
            tid.pop(n, None)
        update = n in tid
        cur = known.get(tid[n], {}) if update else {}  # not read back: update as before, minus the status
        if cur.get("hs_task_status") == "COMPLETED":
            if SYNC_CLOSED not in (cur.get("hs_task_body") or "") and same_signal(t, cur.get("hs_task_body") or ""):
                continue  # done by the BDR, same signal: leave it
            update = False  # new signal: new task below, the completed one stays
        if update:
            props.pop("hs_task_status", None)  # never move a task back to NOT_STARTED
            if cur.get("hs_task_status") in OPEN_WORK:
                props.pop("hs_timestamp", None)  # BDR is on it: keep their due date
            status, _ = client.request("PATCH", "/crm/v3/objects/tasks/" + tid[n], {"properties": props}, tolerate=(404,))
            if status == 404:
                dead[n] = t.get("notice", "")
        else:
            body = {"properties": props, "associations": [{"to": {"id": cid[n]}, "types": [
                {"associationCategory": "HUBSPOT_DEFINED", "associationTypeId": 192}]}]}
            _, r = client.request("POST", "/crm/v3/objects/tasks", body)
            tid[n] = r["id"]
        save_ids(ids)
    # 5 accounts that left the ranking: clear rank, tier "out", close the open task with a note; never delete
    drop = plan.get("dropped", [])
    for i in range(0, len(drop), 50):
        client.request("POST", "/crm/v3/objects/companies/batch/update",
                       {"inputs": [{"id": cid[d["company"]], "properties": d["properties"]} for d in drop[i:i + 50]]})
    for d in drop:
        cur = known.get(tid.get(d["company"]))
        if not cur or cur.get("hs_task_status") == "COMPLETED":
            continue
        note = "\n%s %s: closed by sync." % (SYNC_CLOSED, plan["generated"])
        client.request("PATCH", "/crm/v3/objects/tasks/" + tid[d["company"]], {"properties": {
            "hs_task_status": "COMPLETED", "hs_task_body": ((cur.get("hs_task_body") or "") + note)[-65000:]}})
    return ids


SYNC_CLOSED = "Left the ranking on"  # marks a task closed by the sync, not by the rep: if the account returns, it gets a new one


def base_notice(x):
    """A corrected Contracts Finder notice keeps its GUID and gets a new number after it. Find a Tender ids stay whole."""
    return re.sub(r"^([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})-\d+$", r"\1", (x or "").strip())


def same_signal(task, body):
    """Is the finished task about the same contract? Compares the notice, because the signal text changes every week (points, months left)."""
    m = re.search(r"^Notice: (\S+)", body, flags=re.M)
    if m and task.get("notice"):
        return base_notice(m[1]) == base_notice(task["notice"])
    clean = lambda s: re.sub(r"\(\+\d+\)|in \d+ months?|\s+", "", s)  # tasks written before the Notice line existed
    return clean("Signal: " + task["signal"]) in clean(body)


def read_tasks(client, task_ids):
    """task id -> {hs_task_status, hs_task_body}; ids missing or archived in HubSpot are left out."""
    out = {}
    task_ids = list(dict.fromkeys(task_ids))
    for i in range(0, len(task_ids), 100):
        _, r = client.request("POST", "/crm/v3/objects/tasks/batch/read", {
            "inputs": [{"id": x} for x in task_ids[i:i + 100]], "properties": ["hs_task_status", "hs_task_body"]},
            tolerate=(404,))
        for res in r.get("results", []):
            out[str(res["id"])] = res.get("properties") or {}
    return out


# ---------- read back ----------

def _paged_search(client, path, body):
    out, after = [], None
    while True:
        b = dict(body, limit=100)
        if after:
            b["after"] = after
        _, r = client.request("POST", path, b)
        out += r.get("results", [])
        after = (r.get("paging") or {}).get("next", {}).get("after")
        if not after:
            return out


def read_back(client):
    names = {}
    for c in _paged_search(client, "/crm/v3/objects/companies/search", {
            "filterGroups": [{"filters": [{"propertyName": "lifecyclestage", "operator": "EQ", "value": "customer"}]}],
            "properties": ["name", "domain"]}):
        names[c["id"]] = ("customer", c["properties"].get("name"))
    deals = _paged_search(client, "/crm/v3/objects/deals/search", {
        "filterGroups": [{"filters": [{"propertyName": "hs_is_closed", "operator": "EQ", "value": "false"}]}],
        "properties": ["dealname"]})
    deals = [d for d in deals if not (d["properties"].get("dealname") or "").startswith("Tender signal - ")]
    if deals:
        comp_ids = set()
        for i in range(0, len(deals), 100):
            _, r = client.request("POST", "/crm/v4/associations/deals/companies/batch/read",
                                  {"inputs": [{"id": d["id"]} for d in deals[i:i + 100]]})
            for res in r.get("results", []):
                comp_ids.update(x["toObjectId"] if "toObjectId" in x else x.get("id") for x in res.get("to", []))
        comp_ids = [str(c) for c in comp_ids if c and str(c) not in names]
        for i in range(0, len(comp_ids), 100):
            _, r = client.request("POST", "/crm/v3/objects/companies/batch/read",
                                  {"inputs": [{"id": c} for c in comp_ids[i:i + 100]], "properties": ["name"]})
            for c in r.get("results", []):
                names[c["id"]] = ("open_deal", c["properties"].get("name"))
    items = sorted({(v[1], v[0]) for v in names.values() if v[1]})
    out = {"generated": dt.date.today().isoformat(),
           "exclude": sorted({n for n, _ in items}),
           "reasons": [{"name": n, "reason": r} for n, r in items]}
    common.write_json(common.OUT / "crm-exclusions.json", out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--profile", default="autogenai", help="seller profile id (reads output/<id>/accounts.json, default autogenai)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="default: print plan, write out/hubspot-plan.json")
    g.add_argument("--apply", action="store_true")
    g.add_argument("--read-back", action="store_true")
    a = ap.parse_args(argv)
    if a.apply or a.read_back:
        token = common.env("HUBSPOT_TOKEN")
        if not token:
            print("HUBSPOT_TOKEN not set (env or crm/.env).", file=sys.stderr)
            return 2
        client = Client(token)
        try:
            if a.read_back:
                out = read_back(client)
                print("Wrote crm/out/crm-exclusions.json: %d names" % len(out["exclude"]))
                return 0
            accounts = common.load_accounts()
            plan = build_plan(accounts, load_ids(accounts))
            common.write_json(common.OUT / "hubspot-plan.json", plan)
            ids = apply_plan(plan, client, load_ids(accounts))
            print("Applied. companies=%d deals=%d tasks=%d calls=%d" % (
                len(ids["companies"]), len(ids["deals"]), len(ids["tasks"]), client.calls))
        except HubSpotError as e:
            print("HubSpot error:", e, file=sys.stderr)
            return 1
        return 0
    accounts = common.load_accounts()
    plan = build_plan(accounts, load_ids(accounts))
    common.write_json(common.OUT / "hubspot-plan.json", plan)
    print("DRY RUN (nothing sent). Properties:", ", ".join(plan["properties"]))
    for k, v in plan["counts"].items():
        print("  %-9s %s" % (k, v))
    if plan["dropped"]:
        print("  left the ranking (rank cleared, tier 'out', open task closed; nothing deleted):",
              ", ".join(d["company"] for d in plan["dropped"]))
    if plan["counts"]["tasks"].get("update"):
        print("  task updates read status first: completed tasks are kept (new task only on a new signal), status never reset")
    print(f"Plan written to {(common.OUT / 'hubspot-plan.json').relative_to(common.DEMO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
