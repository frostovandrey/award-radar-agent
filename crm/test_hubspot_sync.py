import datetime as dt
import io
import json
import sys
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hubspot_sync as hs  # noqa: E402

TOKEN = "pat-SECRET-123"


def accounts(n=3):
    return [{"company": "Co %d" % i, "segment": "IT", "owner": "BDR %d" % (i % 2 + 1), "ch_number": "0000%d" % i,
             "est_writers": 5 + i, "deal_gbp": 10000 * i, "priority": 90 - i, "why": "why %d" % i,
             "main_signal": "sig", "numbers": {"end_months": 14}, "open_tenders": []} for i in range(1, n + 1)]


class Fake:
    def __init__(self):
        self.calls, self.n = [], 0
        self.companies = {}
        self.tasks = {}  # id -> properties, as HubSpot would hold them

    def __call__(self, method, url, headers, body):
        path = url.replace(hs.BASE, "")
        self.calls.append((method, path, headers, body))
        self.n += 1
        if path.endswith("/groups") or path == "/crm/v3/properties/companies":
            return 201, {}
        if path == "/crm/v3/owners?limit=100":
            return 200, {"results": [{"id": "77", "firstName": "BDR", "lastName": "1", "email": "x@y.z"}]}
        if path == "/crm/v3/pipelines/deals":
            return 200, {"results": [{"id": "default", "stages": [{"id": "s2", "displayOrder": 1}, {"id": "s1", "displayOrder": 0}]}]}
        if path.endswith("/companies/search"):
            return 200, {"results": []}
        if path == "/crm/v3/objects/tasks/batch/read":
            return 200, {"results": [{"id": i["id"], "properties": dict(self.tasks[i["id"]])}
                                     for i in body["inputs"] if i["id"] in self.tasks]}
        if method == "PATCH" and path.startswith("/crm/v3/objects/tasks/"):
            self.tasks.setdefault(path.rsplit("/", 1)[1], {}).update(body["properties"])
            return 200, {}
        if method == "POST" and path.startswith("/crm/v3/objects/"):
            new = "id%d" % self.n
            if path == "/crm/v3/objects/tasks":
                self.tasks[new] = dict(body["properties"])
            return 201, {"id": new}
        return 200, {"results": []}


class T(unittest.TestCase):
    def setUp(self):
        self.out = Path(__file__).parent / "out"
        self.save = hs.save_ids
        hs.save_ids = lambda ids: None

    def tearDown(self):
        hs.save_ids = self.save

    def run_apply(self, fake, ids, accs=None):
        plan = hs.build_plan(accs or accounts(), ids, today=dt.date(2026, 12, 13))
        c = hs.Client(TOKEN, transport=fake, sleep=lambda s: None)
        return hs.apply_plan(plan, c, ids)

    def test_bodies(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        props = [c[3]["name"] for c in f.calls if c[1] == "/crm/v3/properties/companies"]
        self.assertEqual(len(props), 6)
        self.assertTrue(len(props) <= 10)
        deal = next(c for c in f.calls if c[1] == "/crm/v3/objects/deals" and c[0] == "POST")[3]
        self.assertEqual(deal["properties"]["dealname"], "Tender signal - Co 1")
        self.assertEqual(deal["properties"]["amount"], "10000")
        self.assertEqual(deal["properties"]["dealstage"], "s1")
        self.assertEqual(deal["associations"][0]["types"][0]["associationTypeId"], 341)
        tasks = [c[3] for c in f.calls if c[1] == "/crm/v3/objects/tasks"]
        self.assertEqual(sorted("hubspot_owner_id" in t["properties"] for t in tasks), [False, False, True])
        task = tasks[0]
        self.assertEqual(task["properties"]["hs_timestamp"], "2027-08-13T09:00:00Z")
        self.assertEqual(task["associations"][0]["types"][0]["associationTypeId"], 192)
        self.assertEqual(len(ids["companies"]), 3)
        self.assertTrue(all("Authorization" in c[2] for c in f.calls))

    def test_tiers(self):
        self.assertEqual([hs.common.tier_for(p) for p in (1, 10, 11, 30, 31)], list("AABBC"))

    def test_idempotent(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        f2 = Fake()
        ids2 = self.run_apply(f2, ids)
        creates = [c for c in f2.calls if c[0] == "POST" and c[1].startswith("/crm/v3/objects/") and "batch" not in c[1] and "search" not in c[1]]
        self.assertEqual(creates, [])
        self.assertEqual(ids, ids2)

    def task_patches(self, f):
        return [c for c in f.calls if c[0] == "PATCH" and c[1].startswith("/crm/v3/objects/tasks/")]

    def test_dropped_account_marked_not_deleted(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        plan = hs.build_plan(accounts(2), ids, today=dt.date(2026, 12, 14))
        self.assertEqual(plan["dropped"], [{"company": "Co 3", "action": "mark_out",
                                            "properties": {"tender_rank": "", "tender_tier": "out"}, "task": "close"}])
        self.assertEqual(plan["counts"]["dropped"], {"mark_out": 1})
        f.calls = []
        ids2 = hs.apply_plan(plan, hs.Client(TOKEN, transport=f, sleep=lambda s: None), ids)
        self.assertFalse([c for c in f.calls if c[0] == "DELETE" or "archive" in c[1]])
        marks = [i for c in f.calls if c[1] == "/crm/v3/objects/companies/batch/update" for i in c[3]["inputs"]
                 if i["properties"].get("tender_tier") == "out"]
        self.assertEqual(marks, [{"id": ids["companies"]["Co 3"], "properties": {"tender_rank": "", "tender_tier": "out"}}])
        t3 = f.tasks[ids["tasks"]["Co 3"]]
        self.assertEqual(t3["hs_task_status"], "COMPLETED")
        self.assertIn("Left the ranking on 2026-12-14", t3["hs_task_body"])
        self.assertIn("why 3", t3["hs_task_body"])  # old body kept
        self.assertIn("Co 3", ids2["companies"])  # ids kept for a later return
        opts = next(c for c in f.calls if c[1] == "/crm/v3/properties/companies/tender_tier")[3]["options"]
        self.assertIn("out", [o["value"] for o in opts])
        # second run: task already closed, no second close
        f.calls = []
        hs.apply_plan(plan, hs.Client(TOKEN, transport=f, sleep=lambda s: None), ids2)
        self.assertEqual(self.task_patches(f), [p for p in self.task_patches(f) if "Co 3" not in str(p)])
        self.assertNotIn(ids["tasks"]["Co 3"], [c[1].rsplit("/", 1)[1] for c in self.task_patches(f)])

    def test_new_spelling_keeps_the_same_records(self):
        ids = {"companies": {"Softcat Plc": "1", "XMA Ltd": "2", "X.M.A. Limited": "3", "Gone Ltd": "4"}, "deals": {"Softcat Plc": "11"}, "tasks": {"Softcat Plc": "21"}}
        now = [{"company": n} for n in ("Softcat PLC", "XMA Limited", "New Ltd")]
        got = hs.follow_names(json.loads(json.dumps(ids)), now)
        self.assertEqual([got[k].get("Softcat PLC") for k in ("companies", "deals", "tasks")], ["1", "11", "21"])
        self.assertNotIn("Softcat Plc", got["companies"])
        self.assertNotIn("XMA Limited", got["companies"])  # two saved records fit: not guessed
        self.assertEqual(got["companies"]["Gone Ltd"], "4")
        for saved, ranked in (("Baker Mills LLP", ["Baker Mills Ltd"]), ("Alpha Limited", ["Alpha Ltd", "Alpha Plc"]), ("株式会社", ["有限会社"])):  # two firms, or a choice for a person
            one = {"companies": {saved: "9"}}
            with redirect_stdout(io.StringIO()): self.assertEqual(hs.follow_names(json.loads(json.dumps(one)), [{"company": n} for n in ranked]), one)
        self.assertEqual(hs.follow_names({"companies": {"Ridge and Partners": "5"}}, [{"company": "Ridge & Partners LLP"}]), {"companies": {"Ridge & Partners LLP": "5"}})
        self.assertEqual(hs.follow_names(json.loads(json.dumps(got)), now), got)  # a second run changes nothing

    def test_completed_task_left_alone(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        done = ids["tasks"]["Co 1"]
        f.tasks[done]["hs_task_status"] = "COMPLETED"
        f.calls = []
        ids2 = self.run_apply(f, ids)
        self.assertNotIn(done, [c[1].rsplit("/", 1)[1] for c in self.task_patches(f)])
        self.assertEqual(ids2["tasks"]["Co 1"], done)
        self.assertEqual(f.tasks[done]["hs_task_status"], "COMPLETED")

    def test_completed_task_new_signal_creates_task(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        done = ids["tasks"]["Co 1"]
        f.tasks[done]["hs_task_status"] = "COMPLETED"
        accs = accounts()
        accs[0]["main_signal"] = "new tender"
        f.calls = []
        ids2 = self.run_apply(f, ids, accs)
        self.assertNotEqual(ids2["tasks"]["Co 1"], done)
        self.assertEqual(f.tasks[done]["hs_task_status"], "COMPLETED")
        self.assertEqual(f.tasks[ids2["tasks"]["Co 1"]]["hs_task_status"], "NOT_STARTED")

    def test_same_contract_with_new_points_is_not_a_new_signal(self):
        f, accs = Fake(), accounts()
        accs[0].update(main_signal="GBP 5 contract ends in 16 months (+38)", signal_notice="94944c4b-e93f-417c-a940-25e75578c2ca-111")
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}}, accs)
        done = ids["tasks"]["Co 1"]
        f.tasks[done]["hs_task_status"] = "COMPLETED"
        accs[0].update(main_signal="GBP 5 contract ends in 15 months (+40)", signal_notice="94944c4b-e93f-417c-a940-25e75578c2ca-222")  # a week later, corrected notice
        self.assertEqual(self.run_apply(f, ids, accs)["tasks"]["Co 1"], done)
        f.tasks[done]["hs_task_body"] = "why\nSignal: GBP 5 contract ends in 16 months (+38)"  # written before the Notice line existed
        self.assertEqual(self.run_apply(f, ids, accs)["tasks"]["Co 1"], done)
        f.tasks[done]["hs_task_body"] += "\nNotice: 94944c4b-e93f-417c-a940-25e75578c2ca-111"
        accs[0]["signal_notice"] = "xyz-1"
        self.assertNotEqual(self.run_apply(f, ids, accs)["tasks"]["Co 1"], done)

    def test_task_deleted_in_hubspot_does_not_stop_the_sync(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        gone = ids["tasks"].copy()["Co 1"]
        del f.tasks[gone]
        g = lambda m, u, h, b: (404, {}) if m == "PATCH" and u.endswith("/" + gone) else f(m, u, h, b)
        self.assertEqual(self.run_apply(g, ids)["tasks"]["Co 1"], gone)
        self.assertEqual(self.run_apply(f, ids)["tasks"]["Co 1"], gone)  # same contract: still left alone
        accs = accounts()
        accs[0]["signal_notice"] = "012345-2026"
        self.assertNotEqual(self.run_apply(f, ids, accs)["tasks"]["Co 1"], gone)  # new contract: new task

    def test_account_that_returns_gets_a_task(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        old = ids["tasks"]["Co 3"]
        self.run_apply(f, ids, accounts(2))  # leaves: the sync closes its task
        self.assertEqual(f.tasks[old]["hs_task_status"], "COMPLETED")
        self.assertNotEqual(self.run_apply(f, ids)["tasks"]["Co 3"], old)

    def test_update_keeps_status(self):
        f = Fake()
        ids = self.run_apply(f, {"companies": {}, "deals": {}, "tasks": {}})
        busy, idle = ids["tasks"]["Co 1"], ids["tasks"]["Co 2"]
        f.tasks[busy].update(hs_task_status="IN_PROGRESS", hs_timestamp="2027-01-05T09:00:00Z")
        f.calls = []
        self.run_apply(f, ids)
        patches = {c[1].rsplit("/", 1)[1]: c[3]["properties"] for c in self.task_patches(f)}
        self.assertNotIn("hs_task_status", patches[busy])
        self.assertNotIn("hs_timestamp", patches[busy])
        self.assertEqual(f.tasks[busy]["hs_task_status"], "IN_PROGRESS")
        self.assertNotIn("hs_task_status", patches[idle])
        self.assertIn("hs_timestamp", patches[idle])

    def test_no_token_in_output(self):
        def bad(method, url, headers, body):
            return 400, {"message": "bad token " + TOKEN}
        buf = io.StringIO()
        c = hs.Client(TOKEN, transport=bad, sleep=lambda s: None)
        with redirect_stdout(buf), redirect_stderr(buf):
            with self.assertRaises(hs.HubSpotError) as cm:
                c.request("GET", "/x")
        self.assertNotIn(TOKEN, str(cm.exception))
        self.assertNotIn(TOKEN, json.dumps(hs.build_plan(accounts())))
        self.assertNotIn(TOKEN, buf.getvalue())

    def test_retry_429(self):
        seq = iter([(429, {}, {"Retry-After": "1"}), (200, {"ok": 1})])
        c = hs.Client(TOKEN, transport=lambda *a: next(seq), sleep=lambda s: None)
        self.assertEqual(c.request("GET", "/x")[0], 200)


if __name__ == "__main__":
    unittest.main()
