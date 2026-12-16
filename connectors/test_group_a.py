import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from connectors import base, clay, intent, lead_forensics as lf, salesnav

KEY = "SECRET-KEY-123"


def tmp_csv(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


class SampleTests(unittest.TestCase):
    def test_all_samples_tagged_and_sized(self):
        for mod in (clay, salesnav, lf, intent):
            rows = mod.fetch(sample=True)
            self.assertTrue(8 <= len(rows) <= 12, mod.NAME)
            self.assertTrue(all(r["source"] == "SAMPLE" for r in rows), mod.NAME)
            self.assertTrue(base.is_sample(rows))

    def test_cli_sample_prints_one_line(self):
        for mod in (clay, salesnav, lf, intent):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(mod.main(["--sample"]), 0)
            self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)

    def test_sample_ch_numbers_keep_zeros(self):
        rows = {r["company"]: r for r in clay.fetch(sample=True)}
        self.assertEqual(rows["Softcat Plc"]["ch_number"], "02174990")


class ClayTests(unittest.TestCase):
    def test_title_filter_and_counts(self):
        rows = {r["company"]: r for r in clay.fetch(sample=True)}
        self.assertEqual(rows["Phoenix Software Limited"]["bid_team_headcount"], 13)  # Account Manager dropped
        self.assertEqual(rows["Insight Direct (UK) Ltd"]["bid_team_headcount"], 0)   # Sales Director dropped
        self.assertEqual(rows["Softcat Plc"]["bid_team_headcount"], 17)
        c = rows["Softcat Plc"]["contacts"][0]
        self.assertEqual(set(c), {"name", "title", "email"})

    def test_csv_people_and_account_level(self):
        p = tmp_csv("Company,Title,Name,Email\nAcme,Bid Manager,A,a@example.com\nAcme,Estimator,B,b@example.com\nAcme,Tender Writer,C,c@example.com\n")
        r = clay.fetch(path=p)
        os.unlink(p)
        self.assertEqual(r[0]["bid_team_headcount"], 2)
        self.assertEqual(r[0]["source"], "clay")
        p = tmp_csv("company,bid_team_headcount\nAcme,7\n")
        r = salesnav.fetch(path=p)
        os.unlink(p)
        self.assertEqual((r[0]["bid_team_headcount"], r[0]["source"]), (7, "salesnav"))

    def test_live_webhook_pull_fake_transport(self):
        def fake(method, url, headers, body):
            self.assertEqual(url, "https://example.test/table")
            return 200, {"rows": [{"company": "Acme", "title": "Proposal Manager", "name": "X", "email": "x@example.com"}]}
        c = base.Http("https://example.test/table", secret=KEY, transport=fake, delay=0)
        r = clay.fetch(client=c)
        self.assertEqual(r[0]["bid_team_headcount"], 1)

    def test_key_without_url_is_an_error_not_a_call(self):
        with mock.patch.dict(os.environ, {"CLAY_API_KEY": KEY}), mock.patch.object(base, "ENV_FILES", ()):
            os.environ.pop("CLAY_TABLE_URL", None)
            with self.assertRaises(base.ConnectorError):
                clay.fetch()

    def test_missing_key_gives_sample(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CLAY_API_KEY", None)
            with mock.patch.object(base, "env", lambda n, files=(): None):
                rows = clay.fetch()
        self.assertTrue(base.is_sample(rows))

    def test_key_redacted_in_error(self):
        def fake(method, url, headers, body):
            return 401, {"message": "bad key %s" % KEY}
        c = base.Http("https://example.test/t?k=" + KEY, secret=KEY, transport=fake, delay=0)
        with self.assertRaises(base.ConnectorError) as cm:
            clay.fetch(client=c)
        self.assertNotIn(KEY, str(cm.exception))


class LeadForensicsTests(unittest.TestCase):
    def test_live_fake_transport(self):
        seen = []

        def fake(method, url, headers, body):
            seen.append((url, headers))
            return 200, {"visits": [
                {"company": "Acme", "ch_number": "01234567", "page_url": "/pricing"},
                {"company": "Acme", "ch_number": "01234567", "page_url": "/blog"},
                {"company": "Beta", "ch_number": "07654321", "page_url": "/about"}]}
        c = base.Http(lf.BASE_URL, headers={"Authorization": "Bearer " + KEY}, secret=KEY, transport=fake, delay=0)
        rows = {r["company"]: r for r in lf.fetch(client=c)}
        self.assertEqual((rows["Acme"]["site_visits_30d"], rows["Acme"]["pricing_page_visit"]), (2, 1))
        self.assertEqual((rows["Beta"]["site_visits_30d"], rows["Beta"]["pricing_page_visit"]), (1, 0))
        self.assertEqual(rows["Acme"]["source"], "lead_forensics")
        self.assertIn("/visits", seen[0][0])

    def test_make_client_uses_key_and_redacts(self):
        def fake(method, url, headers, body):
            return 403, {"message": "denied for " + headers["Authorization"]}
        with mock.patch.dict(os.environ, {"LEAD_FORENSICS_KEY": KEY}):
            c = lf.make_client(transport=fake)
            c.delay = 0
            with self.assertRaises(base.ConnectorError) as cm:
                lf.fetch(client=c)
        self.assertNotIn(KEY, str(cm.exception))

    def test_missing_key_gives_sample(self):
        with mock.patch.object(base, "env", lambda n, files=(): None):
            rows = lf.fetch()
        self.assertTrue(base.is_sample(rows))


class IntentTests(unittest.TestCase):
    def test_surge_rule(self):
        rows = {r["company"]: r for r in intent.fetch(sample=True)}
        self.assertEqual(rows["WSP UK Limited"]["intent_surge"], 1)
        self.assertEqual(rows["AECOM Ltd"]["intent_surge"], 1)                   # exactly 60
        self.assertEqual(rows["Phoenix Software Limited"]["intent_surge"], 0)    # 52
        self.assertEqual(rows["Ove Arup & Partners Limited"]["intent_surge"], 0) # off-topic, high score
        self.assertEqual(rows["Mott MacDonald Limited"]["intent_surge"], 1)      # tender writing 64
        self.assertIn("crm", rows["Softcat Plc"]["topics"])

    def test_csv_parse(self):
        p = tmp_csv("Company,Topic,Score\nAcme,Proposal Software,59\nAcme,Proposal Software,61\n")
        r = intent.fetch(path=p)
        os.unlink(p)
        self.assertEqual((r[0]["intent_surge"], r[0]["topics"]), (1, ["proposal software"]))

    def test_no_input_is_error(self):
        with self.assertRaises(base.ConnectorError):
            intent.fetch()


if __name__ == "__main__":
    unittest.main()
