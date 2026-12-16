import base64
import datetime as dt
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest import mock

from connectors import base, reed_jobs as reed, stotles, tussell

KEY = "SECRET-KEY-123"
TODAY = dt.date(2026, 12, 10)


def tmp_csv(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


def job(i, emp, title, date):
    return {"jobId": i, "employerName": emp, "jobTitle": title, "date": date}


class SampleTests(unittest.TestCase):
    def test_samples_tagged_and_sized(self):
        for mod in (tussell, stotles, reed):
            with redirect_stderr(io.StringIO()):
                rows = mod.fetch(sample=True)
            self.assertTrue(6 <= len(rows) <= 10, mod.NAME)
            self.assertTrue(all(r["source"] == "SAMPLE" for r in rows), mod.NAME)
            self.assertTrue(base.is_sample(rows))

    def test_cli_sample_one_line(self):
        for mod in (tussell, stotles, reed):
            buf = io.StringIO()
            with redirect_stdout(buf), redirect_stderr(io.StringIO()):
                self.assertEqual(mod.main(["--sample"]), 0)
            self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)

    def test_sample_fields_and_zeros(self):
        for mod in (tussell, stotles):
            rows = {r["company"]: r for r in mod.fetch(sample=True)}
            r = rows["Softcat Plc"]
            self.assertEqual(r["ch_number"], "02174990")
            self.assertEqual(r["framework_expiry"], "2027-03-31")  # dd/mm/yyyy in stotles sample normalised
            self.assertGreater(r["est_bids_tussell"], 0)
            self.assertEqual(set(r), {"company", "ch_number", "est_bids_tussell", "frameworks_held",
                                      "framework_expiry", "source", "as_of"})

    def test_missing_key_gives_sample(self):
        with mock.patch.object(base, "env", lambda n, files=(): None), redirect_stderr(io.StringIO()):
            for mod in (tussell, stotles, reed):
                self.assertTrue(base.is_sample(mod.fetch()), mod.NAME)


class CsvTests(unittest.TestCase):
    def test_tussell_header_variants(self):
        p = tmp_csv("SUPPLIER NAME,companies house number,Tenders Bid (12m),Frameworks,Earliest Framework Expiry\n"
                    "Acme,1234567,12,G-Cloud 14; CCS Tech,05/03/2027;2026-11-01\n")
        r = tussell.fetch(path=p)
        os.unlink(p)
        self.assertEqual((r[0]["company"], r[0]["ch_number"], r[0]["est_bids_tussell"]), ("Acme", "01234567", 12))
        self.assertEqual((r[0]["frameworks_held"], r[0]["framework_expiry"], r[0]["source"]), (2, "2026-11-01", "tussell"))
        p = tmp_csv("company,ch_number,tenders_entered_12m,frameworks_held,framework_expiry\nBeta,07654321,3,4,2027-01-02\n")
        r = tussell.fetch(path=p)
        os.unlink(p)
        self.assertEqual((r[0]["est_bids_tussell"], r[0]["frameworks_held"], r[0]["framework_expiry"]), (3, 4, "2027-01-02"))

    def test_stotles_columns_and_source(self):
        p = tmp_csv("Supplier,Supplier Company Number,Bids Last 12 Months,Active Frameworks,Next Expiry\nAcme,01234567,9,3,30/06/2027\n")
        r = stotles.fetch(path=p)
        os.unlink(p)
        self.assertEqual((r[0]["source"], r[0]["est_bids_tussell"], r[0]["frameworks_held"], r[0]["framework_expiry"]),
                         ("stotles", 9, 3, "2027-06-30"))

    def test_duplicate_rows_merge(self):
        p = tmp_csv("company,ch_number,tenders_entered_12m,framework_expiry\nAcme,01234567,5,2027-05-01\nAcme,1234567,2,2027-02-01\n")
        r = tussell.fetch(path=p)
        os.unlink(p)
        self.assertEqual((len(r), r[0]["est_bids_tussell"], r[0]["framework_expiry"]), (1, 7, "2027-02-01"))


class TussellLiveTests(unittest.TestCase):
    def test_live_fake_transport_and_auth(self):
        seen = []

        def fake(method, url, headers, body):
            seen.append((url, headers))
            return 200, {"suppliers": [{"Supplier Name": "Acme", "Companies House Number": "01234567", "Tenders Bid (12m)": "4"}]}
        with mock.patch.dict(os.environ, {"TUSSELL_API_KEY": KEY, "TUSSELL_API_URL": "https://example.test/tussell"}):
            c = tussell.make_client(transport=fake)
            c.delay = 0
            rows = tussell.fetch(client=c)
        self.assertEqual(rows[0]["est_bids_tussell"], 4)
        self.assertEqual(seen[0][0], "https://example.test/tussell")
        self.assertEqual(seen[0][1]["Authorization"], "Bearer " + KEY)

    def test_key_without_url_is_error(self):
        with mock.patch.dict(os.environ, {"STOTLES_API_KEY": KEY}), mock.patch.object(base, "ENV_FILES", ()):
            os.environ.pop("STOTLES_API_URL", None)
            with self.assertRaises(base.ConnectorError):
                stotles.fetch()

    def test_key_redacted_in_error(self):
        def fake(method, url, headers, body):
            return 401, {"message": "bad key %s" % KEY}
        c = base.Http("https://example.test/t", secret=KEY, transport=fake, delay=0)
        with self.assertRaises(base.ConnectorError) as cm:
            stotles.fetch(client=c)
        self.assertNotIn(KEY, str(cm.exception))


class ReedTests(unittest.TestCase):
    def test_basic_auth_header(self):
        with mock.patch.dict(os.environ, {"REED_API_KEY": KEY}):
            c = reed.make_client(transport=lambda *a: (200, {}))
        self.assertEqual(c.headers["Authorization"], "Basic " + base64.b64encode((KEY + ":").encode()).decode())
        self.assertEqual(base64.b64decode(c.headers["Authorization"][6:]).decode(), KEY + ":")

    def test_paging_window_agency_title_filter(self):
        calls = []
        today = dt.date.today()
        d = lambda n: (today - dt.timedelta(days=n)).strftime("%d/%m/%Y")
        page1 = [job(i, "Filler Ltd", "Warehouse Operative", d(1)) for i in range(98)]
        page1 += [job(9001, "Acme Ltd", "Bid Manager", d(5)), job(9002, "Acme Ltd", "Bid Writer", d(89))]
        page2 = [job(9003, "Acme Ltd", "Tender Writer", d(91)),            # outside 90 days
                 job(9004, "Acme Ltd", "Bid Writer", d(2)),
                 job(9001, "Acme Ltd", "Bid Manager", d(5)),               # duplicate id
                 job(9005, "Acme Ltd", "Sales Account Manager", d(2)),     # title filter
                 job(9006, "Hays Recruitment Ltd", "Bid Writer", d(2)),    # agency
                 job(9007, "Beta plc", "Bid Coordinator", d(10))]

        def fake(method, url, headers, body):
            calls.append(url)
            skip = int(url.split("resultsToSkip=")[1].split("&")[0])
            if "bid+writer" not in url:
                return 200, {"results": [], "totalResults": 0}
            return 200, {"results": page1 if skip == 0 else page2, "totalResults": 106}
        c = base.Http(reed.BASE_URL, secret=KEY, transport=fake, delay=0)
        with redirect_stderr(io.StringIO()) as err:
            rows = {r["company"]: r for r in reed.fetch(client=c)}
        self.assertEqual(sorted(rows), ["Acme Ltd", "Beta plc"])
        self.assertEqual(rows["Acme Ltd"]["hiring_bid_roles_90d"], 3)       # 9001, 9002, 9004
        self.assertEqual(rows["Acme Ltd"]["titles"], ["Bid Manager", "Bid Writer"])
        self.assertEqual(rows["Acme Ltd"]["source"], "reed_jobs")
        self.assertEqual(reed.LAST_DROPPED_AGENCY, 1)
        self.assertIn("dropped_agency=1", err.getvalue())
        self.assertEqual(sum("keywords=bid+writer" in u for u in calls), 2)  # paged: skip 0 then 100
        self.assertTrue(any("resultsToSkip=100" in u and "resultsToTake=100" in u for u in calls))
        self.assertEqual(len(calls), 5)                                      # 2 pages + 3 other keywords

    def test_agency_names(self):
        for n in ("Hays Recruitment", "Nigel Frank Resourcing", "X Staffing Ltd", "Bid Talent Partners", "ABC Recruiting"):
            self.assertTrue(reed.is_agency(n), n)
        for n in ("Softcat Plc", "Civica UK Limited"):
            self.assertFalse(reed.is_agency(n), n)

    def test_sample_drops_agency_and_old_job(self):
        with redirect_stderr(io.StringIO()):
            rows = {r["company"]: r for r in reed.fetch(sample=True)}
        self.assertEqual(reed.LAST_DROPPED_AGENCY, 1)
        self.assertNotIn("Harvey Nash Recruitment", rows)
        self.assertEqual(rows["WSP UK Limited"]["hiring_bid_roles_90d"], 2)   # Sept job outside 90 days
        self.assertEqual(rows["CIVICA UK LIMITED"]["hiring_bid_roles_90d"], 1)  # Account Manager filtered

    def test_key_redacted_in_error(self):
        def fake(method, url, headers, body):
            return 401, {"message": "denied for %s" % KEY}
        with mock.patch.dict(os.environ, {"REED_API_KEY": KEY}):
            c = reed.make_client(transport=fake)
        c.delay = 0
        with self.assertRaises(base.ConnectorError) as cm, redirect_stderr(io.StringIO()):
            reed.fetch(client=c)
        self.assertNotIn(KEY, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
