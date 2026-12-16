import csv
import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr

from connectors import base, hubspot as hsc, nooks, slack
from crm import hubspot_sync as hs

TOKEN = "pat-SECRET-TOKEN"
HOOK = "https://hooks.slack.com/services/T000/B000/SECRETHOOK"


def acc(rank, company, owner="BDR 1", priority=None, **kw):
    d = {"rank": rank, "company": company, "owner": owner, "ch_number": "%08d" % rank, "priority": priority if priority is not None else 100 - rank,
         "segment": "IT", "main_signal": "sig", "deal_gbp": 50000, "est_writers": 5, "why": "why " + company,
         "headcount_flag": None, "signals": None, "band": "mid", "fit": 50, "timing": 40, "size": 30, "est_bids": 20.0,
         "writers_est_model": 5, "bid_team_headcount": None}
    d.update(kw)
    return d


def clay_row(company, ch, *people):
    return {"company": company, "ch_number": ch, "contacts": [
        {"name": n, "title": "Bid Manager", "email": e, "phone": "0207"} for n, e in people]}


class Fake:
    """Records calls; answers from a routing function (method, path, body) -> (status, payload)."""

    def __init__(self, route):
        self.route, self.calls = route, []

    def __call__(self, method, url, headers, body):
        path = url.replace(hs.BASE, "")
        self.calls.append((method, path, body))
        return self.route(method, path, body)


def client(route):
    f = Fake(route)
    return hs.Client(TOKEN, transport=f, sleep=lambda s: None, delay=0), f


ACCS = [acc(1, "Alpha", "BDR 1"), acc(2, "Beta", "BDR 2"), acc(11, "Gamma", "BDR 1"), acc(31, "Delta", "BDR 1")]
CONTACTS = [clay_row("Alpha", "00000001", ("Ann", "ann@alpha.test"), ("Ann Dup", "ANN@alpha.test"), ("NoMail", "")),
            clay_row("Beta", "00000002", ("Bob", "bob@beta.test")),
            clay_row("Gamma", "00000011", ("Cy", "cy@gamma.test")),
            clay_row("Delta", "00000031", ("Di", "di@delta.test"))]


class EnrolTests(unittest.TestCase):
    def test_plan_tier_a_only_with_email_and_dedupe(self):
        plan = hsc.plan_enrolments(ACCS, CONTACTS, "SEQ1", "me@x.test")
        self.assertEqual([e["email"] for e in plan["enrolments"]], ["ann@alpha.test", "bob@beta.test"])
        self.assertEqual(plan["skipped_no_email_or_duplicate"], 2)
        self.assertEqual(plan["enrolments"][0]["sequenceId"], "SEQ1")

    def test_dry_run_sends_nothing(self):
        c, f = client(lambda m, p, b: (200, {}))
        buf = io.StringIO()
        with redirect_stdout(buf):
            hsc.main(["--sample"], client=c)
        self.assertEqual(f.calls, [])
        self.assertIn("dry run", buf.getvalue())

    def test_enrol_bodies_via_fake_transport(self):
        def route(m, p, b):
            if p.endswith("/contacts/search"):
                email = b["filterGroups"][0]["filters"][0]["value"]
                return 200, {"results": [] if email.startswith("bob") else [{"id": "c-" + email.split("@")[0]}]}
            return 200, {}
        c, f = client(route)
        plan = hsc.plan_enrolments(ACCS, CONTACTS, "SEQ1", "me@x.test")
        r = hsc.enrol(c, plan, "SEQ1", "me@x.test")
        self.assertEqual(r["enrolled"], ["ann@alpha.test"])
        self.assertEqual(r["unresolved"], ["bob@beta.test"])
        posts = [x for x in f.calls if x[1] == "/automation/v4/sequences/enrollments"]
        self.assertEqual(posts, [("POST", "/automation/v4/sequences/enrollments",
                                  {"sequenceId": "SEQ1", "contactId": "c-ann", "senderEmail": "me@x.test"})])

    def test_403_stops_with_plan_message(self):
        def route(m, p, b):
            if p.endswith("/contacts/search"):
                return 200, {"results": [{"id": "1"}]}
            return 403, {"message": "forbidden"}
        c, f = client(route)
        r = hsc.enrol(c, hsc.plan_enrolments(ACCS, CONTACTS, "S", "m@x.test"), "S", "m@x.test")
        self.assertIn("Sales Hub", r["stopped"])
        self.assertEqual(r["enrolled"], [])
        self.assertEqual(len([x for x in f.calls if "enrollments" in x[1]]), 1)


class OutcomeTests(unittest.TestCase):
    def route(self, page_size=2):
        deals = [{"id": str(i), "properties": {"dealname": "Tender signal - Co%d" % i, "amount": "8800", "seats_sold": "2",
                  "closedate": "2026-10-0%dT00:00:00Z" % (i % 9 + 1), "hs_is_closed": "true" if i != 3 else "false",
                  "hs_is_closed_won": "true" if i == 1 else "false", "closed_lost_reason": "No budget"}} for i in (1, 2, 3)]
        deals.append({"id": "9", "properties": {"dealname": "Some other deal", "hs_is_closed": "true"}})

        def route(m, p, b):
            if p == "/crm/v3/objects/deals/search":
                start = int(b.get("after", 0))
                chunk = deals[start:start + page_size]
                nxt = start + page_size
                return 200, {"results": chunk, "paging": {"next": {"after": str(nxt)}} if nxt < len(deals) else {}}
            if p == "/crm/v4/associations/deals/companies/batch/read":
                return 200, {"results": [{"from": {"id": x["id"]}, "to": [{"toObjectId": 100 + int(x["id"])}]} for x in b["inputs"]]}
            if p == "/crm/v4/associations/deals/meetings/batch/read":
                return 200, {"results": [{"from": {"id": "1"}, "to": [{"toObjectId": 1}, {"toObjectId": 2}]}]}
            if p == "/crm/v3/objects/companies/batch/read":
                return 200, {"results": [{"id": i["id"], "properties": {"name": "Co%d" % (int(i["id"]) - 100), "tender_tier": "A",
                             "est_bid_writers": "7", "tender_priority": "80"}} for i in b["inputs"]]}
            raise AssertionError(p)
        return route

    def test_mapping_won_lost_open_and_paging(self):
        c, f = client(self.route())
        rows = hsc.read_outcomes(c, [acc(1, "Co1", signals={"site_visits_30d": 12, "intent_surge": 1})])
        self.assertEqual(len([x for x in f.calls if x[1] == "/crm/v3/objects/deals/search"]), 2)  # paged
        self.assertEqual([r["outcome"] for r in rows], ["won", "lost", "open"])  # 'Some other deal' filtered out
        won, lost, op = rows
        self.assertEqual((won["seats_sold"], won["amount_gbp"], won["close_date"], won["meetings"]), ("2", "8800", "2026-10-02", 2))
        self.assertEqual((won["tier"], won["writers_est_model"], won["site_visits_30d"], won["fit"]), ("A", "7", 12, 50))
        self.assertEqual((lost["loss_reason"], lost["seats_sold"], lost["amount_gbp"]), ("No budget", "", ""))
        self.assertEqual((op["close_date"], op["loss_reason"]), ("", ""))
        for r in rows:
            self.assertEqual(list(r), hsc.OUTCOME_COLUMNS)

    def test_token_scrubbed_from_errors(self):
        c, _ = client(lambda m, p, b: (401, {"message": "bad token " + TOKEN}))
        with self.assertRaises(hs.HubSpotError) as cm:
            hsc.read_outcomes(c)
        self.assertNotIn(TOKEN, str(cm.exception))


class SampleFileTests(unittest.TestCase):
    def test_schema_and_holdout_share(self):
        with open(base.SAMPLES / "SAMPLE-outcomes.csv", newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            self.assertEqual(rd.fieldnames, hsc.OUTCOME_COLUMNS)
            rows = list(rd)
        self.assertEqual(len(rows), 60)
        self.assertTrue(all(r["source"] == "SAMPLE" for r in rows))
        self.assertTrue(0.15 <= sum(r["holdout"] == "1" for r in rows) / 60 <= 0.25)
        self.assertTrue({r["outcome"] for r in rows} <= {"won", "lost", "open"})
        for r in rows:
            if r["outcome"] == "won":
                self.assertTrue(r["seats_sold"] and r["amount_gbp"] and r["close_date"])
            if r["holdout"] == "1":
                self.assertEqual(r["meetings"], "0")

    def test_fetch_sample_and_cli_one_line(self):
        self.assertEqual(len(hsc.fetch(sample=True)), 60)
        for mod in (hsc, nooks, slack):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(mod.main(["--sample"]), 0, mod.NAME)
            self.assertEqual(len(buf.getvalue().strip().splitlines()), 1, mod.NAME)


class NooksTests(unittest.TestCase):
    def test_call_list_tiers_and_ordering(self):
        accs = [acc(1, "Alpha", "BDR 10", 90), acc(2, "Beta", "BDR 2", 50), acc(3, "Gamma", "BDR 2", 70), acc(31, "Delta", "BDR 1", 99)]
        ct = [clay_row("Alpha", "00000001", ("A", "a@x")), clay_row("Beta", "00000002", ("B", "b@x")),
              clay_row("Gamma", "00000003", ("G", "g@x")), clay_row("Delta", "00000031", ("D", "d@x"))]
        rows = nooks.build_call_list(accs, ct)
        self.assertEqual([r["company"] for r in rows], ["Gamma", "Beta", "Alpha"])  # BDR 2 (prio 70, 50) before BDR 10; tier C dropped
        self.assertEqual(list(rows[0]), nooks.COLUMNS)

    def test_hubspot_list_dry_run_and_apply(self):
        def route(m, p, b):
            return 201, {"list": {"listId": "77"}} if m == "POST" else {}
        c, f = client(route)
        r = nooks.hubspot_list(c, ["Alpha", "Zed"], {"Alpha": "5"}, apply=False)
        self.assertEqual((f.calls, r["members"], r["skipped_no_hubspot_id"]), ([], 1, ["Zed"]))
        r = nooks.hubspot_list(c, ["Alpha", "Zed"], {"Alpha": "5"}, apply=True)
        self.assertEqual(f.calls[0][:2], ("POST", "/crm/v3/lists/"))
        self.assertEqual(f.calls[0][2]["name"], "Tender signal - call block")
        self.assertEqual(f.calls[1], ("PUT", "/crm/v3/lists/77/memberships/add", ["5"]))
        self.assertEqual(r["list_id"], "77")


class SlackTests(unittest.TestCase):
    def accs(self):
        return [acc(i, "Co%d" % i, priority=100 - i) for i in range(1, 8)][:5] + [
            acc(6, "Flagged", priority=10, headcount_flag="CHECK imported 3 vs est 20"),
            acc(7, "Warm", priority=9, signals={"timing_points": 4.5, "site_visits_30d": 9, "pricing_page_visit": 1, "intent_surge": 0}),
            acc(8, "Cold", priority=8, signals={"timing_points": 0})]

    def test_sections(self):
        payload, ranks, summary = slack.build(self.accs(), {})
        texts = [b["text"]["text"] for b in payload["blocks"] if b["type"] == "section"]
        self.assertTrue(texts[0].startswith("*1. Co1"))
        flag = next(t for t in texts if t.startswith("*CHECK flags"))
        self.assertIn("Flagged: CHECK imported 3 vs est 20", flag)
        new = next(t for t in texts if t.startswith("*New signals"))
        self.assertIn("Warm (+4.5 timing pts, 9 site visits, pricing page)", new)
        self.assertNotIn("Cold", new)
        self.assertEqual((summary["check_flags"], summary["new_signals"]), (1, 1))

    def test_post_transport_and_webhook_never_printed(self):
        sent = []
        out, err = io.StringIO(), io.StringIO()
        old = base.env
        base.env = lambda name, files=base.ENV_FILES: HOOK if name == "SLACK_WEBHOOK_URL" else old(name, files)
        saved = slack.slack_digest.STATE
        slack.slack_digest.STATE = base.OUT / "sample" / "_test-last-digest.json"
        try:
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(slack.main(["--post"], transport=lambda u, p: sent.append((u, p)) or 200), 0)
                self.assertEqual(slack.main(["--post"], transport=lambda u, p: 500), 1)
                self.assertEqual(slack.main(["--post"], transport=lambda u, p: (_ for _ in ()).throw(OSError(u))), 1)
                buf = io.StringIO()
                with redirect_stdout(buf):  # without --post nothing is sent, even with the webhook set
                    self.assertEqual(slack.main([], transport=lambda u, p: sent.append("x") or 200), 0)
                self.assertNotIn("x", sent)
        finally:
            base.env = old
            slack.slack_digest.STATE.unlink(missing_ok=True)
            slack.slack_digest.STATE = saved
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], HOOK)
        self.assertIn("blocks", sent[0][1])
        self.assertNotIn("SECRETHOOK", out.getvalue() + err.getvalue())

    def test_sample_never_posts(self):
        sent = []
        buf = io.StringIO()
        with redirect_stdout(buf):
            slack.main(["--sample"], transport=lambda u, p: sent.append(1) or 200)
        self.assertEqual(sent, [])
        self.assertEqual(json.loads(buf.getvalue())["slack"]["mode"], "SAMPLE")


if __name__ == "__main__":
    unittest.main()
