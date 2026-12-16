"""Planted errors in a small made-up record, its brief and its draft: each one must fail the number check, the originals must pass.
The last test plants a wrong year in the published briefs."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_briefs as vb

# A small record, so the tests do not depend on this week's data
URL = "https://example.test/Notice/"
def notice(i, buyer, title, value, date, end): return dict(id=i, url=URL + i, buyer=buyer, title=title, value=value, date=date, end_date=end)
REC = dict(rank=1, company="Acme Ltd", numbers=dict(awards_recent=54, distinct_buyers=25, end_months=16.2), total_value_gbp=9000000.0,
           notices=[notice("a1", "Bank of England", "VMware licences", 6857968.8, "2026-03-01", "2028-04-19"),
                    notice("b2", "NHS England", "OKTA licences", 905905.32, "2026-12-10", "2029-12-05"),
                    notice("c3", "DWP - Department for Work & Pensions", "Monitoring", 5926211.2, "2026-02-02", "2027-01-30")])
BRIEF = """## 1. Acme Ltd
Source data: output/accounts.json, rank 1

**Why call now**
- Contract ending: Bank of England, VMware licences, £6,857,968.80, ends on 19 April 2028 (16.2 months away).
- A smaller one ends sooner: Department for Work & Pensions, monitoring, £5,926,211.20, ends on 30 January 2027.
- Newest win: NHS England, OKTA licences, £905,905.32, on 10 December 2026.

**The company**
- 54 contract awards in the last year, from 25 different buyers.

**Sources**
- Contract ending, Bank of England: https://example.test/Notice/a1
- Smaller contract, Department for Work & Pensions: https://example.test/Notice/c3
- Newest win, NHS England: https://example.test/Notice/b2
"""
DRAFT = """## 1. Acme Ltd
Source data: output/accounts.json, rank 1

### Email (Head of Bids)
Subject: VMware at the Bank of England
Acme's Bank of England VMware contract (£6.9m) ends on 19 April 2028. Serco reports 85% time savings with it.
54 awards from 25 buyers in a year tells me your bid team is a busy one.

### LinkedIn note (Head of Bids)
Congratulations on the NHS England award on 10 December. £905,905, nice one.

### Call openers
- Head of Bids: "Acme won 54 awards in the past year. Who writes the answers?"
- Commercial Director: "The Bank of England contract (£6.9m) ends on 19 April 2028. Has anyone costed the rebid?"
- CEO: "Your work has gone to 25 different public buyers. Which gets the thinnest bid?"

Source: https://example.test/Notice/a1
Compliance: opt-out line in every email.
"""
BRIEF_ERRORS = {
    "amount, one digit": ("£6,857,968.80", "£6,857,968.90"), "date, one day": ("19 April 2028", "20 April 2028"), "date, one year": ("30 January 2027", "30 January 2028"),
    "award date written as the end date": ("19 April 2028", "1 March 2026"), "currency": ("£6,857,968.80", "€6,857,968.80"),
    "count under another word": ("54 contract awards", "25 contract wins"),
    "link, one character": ("Notice/a1", "Notice/a2"), "award count": ("54 contract awards", "55 contract awards"),
    "award count swapped with another real number": ("54 contract awards", "25 contract awards"),
    "buyer invented": ("ending: Bank of England,", "ending: HM Treasury,"), "buyer swapped with a real one": ("ending: Bank of England,", "ending: NHS England,"),
    "amount of another contract": ("£6,857,968.80", "£5,926,211.20"), "date of another contract": ("19 April 2028", "30 January 2027"),
    "link to another contract": ("England: https://example.test/Notice/a1", "England: https://example.test/Notice/c3"),
    "months away": ("16.2 months", "25 months"), "heading lost its number": ("## 1. Acme Ltd", "## Acme Ltd"),
}
DRAFT_ERRORS = {
    "rounded amount, one digit": ("£6.9m", "£6.8m"), "plain amount, one digit": ("£905,905", "£905,906"), "date, one day": ("10 December", "11 December"),
    "buyer invented": ("Acme's Bank of England", "Acme's HM Treasury"), "buyer count": ("from 25 buyers", "from 54 buyers"),
    "contract swapped": ("(£6.9m) ends on 19 April 2028. Serco", "(£5.9m) ends on 30 January 2027. Serco"),
    "month of another contract": ("ends on 19 April 2028. Serco", "ends in January 2027. Serco"),
    "case-study result": ("85%", "4%"), "link to a contract not in the text": ("Source: https://example.test/Notice/a1", "Source: https://example.test/Notice/c3"),
}


class Planted(unittest.TestCase):
    def passes(self, text, drafts):
        with tempfile.TemporaryDirectory() as d:
            p, j = Path(d) / "t.md", Path(d) / "a.json"
            p.write_text(text, encoding="utf-8")
            j.write_text(vb.json.dumps(dict(accounts=[REC])), encoding="utf-8")
            r = vb.verify(p, j, quiet=True, drafts=drafts)
            return bool(r) and all(x[1] for x in r), r

    def test_originals_pass(self):
        for text, drafts in ((BRIEF, False), (DRAFT, True)):
            ok, r = self.passes(text, drafts)
            self.assertTrue(ok, r)

    def test_every_planted_error_fails(self):
        for text, drafts, errors in ((BRIEF, False, BRIEF_ERRORS), (DRAFT, True, DRAFT_ERRORS)):
            for name, (old, new) in errors.items():
                with self.subTest(error=name, drafts=drafts):
                    self.assertEqual(text.count(old) > 0, True)
                    self.assertFalse(self.passes(text.replace(old, new, 1), drafts)[0])

    def test_wrong_year_in_the_published_briefs(self):
        src, data = HERE / "output" / "briefs.md", HERE / "output" / "accounts.json"
        text = src.read_text(encoding="utf-8")
        years = [m for m in vb.DMY.finditer(text) if text[:m.start()].endswith("ends on ")]
        self.assertTrue(years)
        for m in years:
            wrong = text[:m.start()] + m[0][:-4] + str(int(m[3]) + 1) + text[m.end():]
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / "b.md"; p.write_text(wrong, encoding="utf-8")
                self.assertFalse(all(r[1] for r in vb.verify(p, data, quiet=True)), m[0])

    def test_empty_file_fails(self):
        self.assertFalse(self.passes("", False)[0])


if __name__ == "__main__":
    unittest.main()
