"""Planted errors in a small made-up record, its brief and its draft: each one must fail the number check, the originals must pass.
The last test plants a wrong year in the published briefs."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import verify_briefs as vb

# A small record, so the tests do not depend on this week's data
URL = "https://example.test/Notice/"
def notice(i, buyer, title, value, date, end): return dict(id=i, url=URL + i, buyer=buyer, title=title, value=value, date=date, end_date=end)
REC = dict(rank=1, company="Acme Ltd", numbers=dict(awards_recent=54, distinct_buyers=25, end_months=16.2), total_value_gbp=9000000.0,
           band="large", est_writers=18, seats=18, deal_gbp=79200, competitive_wins=83.5, est_bids=208.8, median_bids_received=4.5,
           wins_breakdown=dict(full=39, calloff=9, direct=4, unknown=2), lookalike_like="CPV like Salesforce, Fujitsu",
           notices=[notice("a1", "Bank of England", "VMware licences", 6857968.8, "2026-03-01", "2028-04-19"),
                    notice("b2", "NHS England", "OKTA licences", 905905.32, "2026-12-10", "2029-12-05"),
                    notice("c3", "DWP - Department for Work & Pensions", "Monitoring", 5926211.2, "2026-02-02", "2027-01-30"),
                    notice("d4", "Leeds City Council", "End User Devices (5 of 8)", 410000, "2026-06-15", "2028-06-14")])
BRIEF = """## 1. Acme Ltd
Source data: output/accounts.json, rank 1

**In short**
- Newest win: OKTA licences for NHS England, £905,905.32, on 10 December 2026.

**Why call now**
- Contract ending: Bank of England, VMware licences, £6,857,968.80, ends on 19 April 2028 (16.2 months away).
- A smaller one ends sooner: Department for Work & Pensions, monitoring, £5,926,211.20, ends on 30 January 2027.
- Newest win: NHS England, OKTA licences, £905,905.32, on 10 December 2026.

**Bid team and deal size (est.)**
- Wins by procedure: 39 open competitions, 9 call-offs from frameworks, 4 direct awards, 2 not stated.
- Weighted wins (est.): 83.5.
- Bids submitted (est.): 208.8.
- Bid writers (est.): 18.
- Seats (est.): 18, one per writer.
- Value per year (est.): £79,200, at an assumed price per seat.
- Band: large. Scenario: enterprise rollout.

**The company**
- 54 contract awards in the last year, from 25 different buyers.
- Wins the same kind of public work as Salesforce and Fujitsu.

**What to say**
- CEO: "54 awards from 25 buyers in a year. Who writes them?"

**Questions to ask**
- How does the team write a first draft today?

**Before you contact them**
- Compliance check: pending. Do not contact anyone until it is done.

**Sources**
- Contract ending, Bank of England: https://example.test/Notice/a1
- Smaller contract, Department for Work & Pensions: https://example.test/Notice/c3
- Newest win, NHS England: https://example.test/Notice/b2
"""
DRAFT = """## 1. Acme Ltd
Source data: output/accounts.json, rank 1

### Email (Head of Bids)
Subject: VMware at the Bank of England
Hello,

Acme's Bank of England VMware contract (£6.9m) ends on 19 April 2028. Serco reports 85% time savings with it.
54 awards from 25 buyers in a year tells me your bid team is a busy one.

If you'd rather I didn't email again, just say.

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
    "count of one procedure given as all awards": ("54 contract awards", "39 contract awards"), "wrong count in the bid team block": ("Scenario: enterprise rollout.", "Scenario: 25 wins are call-offs."),
    "months away": ("16.2 months", "25 months"), "heading lost its number": ("## 1. Acme Ltd", "## Acme Ltd"),
    "lookalike company swapped": ("Salesforce and Fujitsu", "Salesforce and Capgemini"), "lookalike company added": ("Salesforce and Fujitsu", "Salesforce, Fujitsu and Capgemini"),
    "lookalike line removed": ("- Wins the same kind of public work as Salesforce and Fujitsu.\n", ""),
    "band changed": ("Band: large", "Band: mid"), "band line removed": ("- Band: large. Scenario: enterprise rollout.\n", ""),
    "compliance marked as done": ("Compliance check: pending. Do not contact anyone until it is done.", "Compliance check: done."),
    "section deleted": ("**Questions to ask**\n- How does the team write a first draft today?\n", ""), "section left empty": ("- How does the team write a first draft today?\n", ""),
    "sections in the wrong order": ("**What to say**", "**Questions to ask**"),
    "email address": ("- How does the team", "- Ask jane.smith@acme.example. How does the team"), "long dash": ("Band: large. Scenario", "Band: large \u2014 scenario"),
    "short long dash": ("Band: large. Scenario", "Band: large \u2013 scenario"),
    "count in words": ("54 contract awards in the last year, from 25", "Fifty contract awards in the last year, from 25"),
    "count in words, hundreds": ("54 contract awards in", "Hundreds of awards in"), "months in words": ("(16.2 months away)", "(sixteen months away)"),
    "panel size not in any title": ("monitoring, £5,926,211.20", "monitoring, one of nine firms, £5,926,211.20"),
}
DRAFT_ERRORS = {
    "rounded amount, one digit": ("£6.9m", "£6.8m"), "plain amount, one digit": ("£905,905", "£905,906"), "date, one day": ("10 December", "11 December"),
    "buyer invented": ("Acme's Bank of England", "Acme's HM Treasury"), "buyer count": ("from 25 buyers", "from 54 buyers"),
    "contract swapped": ("(£6.9m) ends on 19 April 2028. Serco", "(£5.9m) ends on 30 January 2027. Serco"),
    "month of another contract": ("ends on 19 April 2028. Serco", "ends in January 2027. Serco"),
    "case-study result": ("85%", "4%"), "link to a contract not in the text": ("Source: https://example.test/Notice/a1", "Source: https://example.test/Notice/c3"),
    "number from nowhere": ("is a busy one.", "is a busy one. Could we talk for 15 minutes?"), "date in the subject without saying what it is": ("VMware at the Bank of England\n", "Bank of England and April 2028\n"),
    "possessive of a wrong buyer": ("on the NHS England award", "on NHS Scotland's award"), "amount of another contract, short name": ("contract (£6.9m) ends on 19 April 2028. Serco", "contract ends on 19 April 2028. The DWP contract is worth £6.9m. Serco"),
    "opt-out line removed": ("If you'd rather I didn't email again, just say.\n", ""), "greeting with a name": ("Hello,", "Hello Jane,"),
    "email address": ("is a busy one.", "is a busy one. Write to jane.smith@acme.example."), "long dash": ("a busy one.", "a busy one \u2014 very."),
    "count in words": ("54 awards from 25 buyers", "Fifty awards from twenty buyers"), "compliance marked as done": ("Compliance: opt-out", "Compliance: done, opt-out"),
}
# Every way to say that a contract ends: the end date must pass, the award date (1 March 2026) must fail
END_PHRASES = """ends on|ended on|is ending on|expires on|will expire on|expiry is|expiry date:|runs out on|is running out on|finishes on|is up on|comes up on|is up for renewal on
runs until|runs to|runs up to|lasts until|end date:|has an end date of|lapses on|concludes on|terminates on|comes to an end on|is over on|valid to""".replace("\n", "|").split("|")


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

    def test_every_way_to_say_end_date(self):
        for text, drafts in ((BRIEF, False), (DRAFT, True)):
            for phrase in END_PHRASES:
                with self.subTest(phrase=phrase, drafts=drafts):
                    said = text.replace("ends on 19 April 2028", phrase + " 19 April 2028", 1)
                    self.assertNotEqual(said.count(phrase + " 19 April 2028"), 0)
                    ok, r = self.passes(said, drafts)
                    self.assertTrue(ok, r)
                    self.assertFalse(self.passes(said.replace(phrase + " 19 April 2028", phrase + " 1 March 2026", 1), drafts)[0])

    def test_end_word_inside_a_title(self):
        """"End User Devices" is a name: the award date is right there, and "ends on" still means the end date."""
        def said(tail): return BRIEF.replace("**The company**\n", "**The company**\n- Leeds City Council, End User Devices, £410,000, %s.\n" % tail)
        src = lambda t: self.passes(t, False)[0]
        self.assertTrue(src(said("on 15 June 2026")))
        self.assertTrue(src(said("ends on 14 June 2028")))
        self.assertFalse(src(said("ends on 15 June 2026")))
        self.assertFalse(src(said("on 14 June 2028")))

    def test_harmless_wording_passes(self):
        for old, new in (("one per writer", "one per writer, one of 8 firms"), ("one per writer", "one per writer, one of eight firms on the panel"), ("Scenario: enterprise rollout.", "Scenario: 9 wins are call-offs."),
                         ("Salesforce and Fujitsu", "Fujitsu and Salesforce"), ("enterprise rollout", "start with one team - then two")):
            ok, r = self.passes(BRIEF.replace(old, new, 1), False)
            self.assertTrue(ok, (new, r))
        for old, new in (("on the NHS England award", "on NHS England's award"), ("on the NHS England award", "on NHS England\u2019s award"),  # found by a blind run
                         ("The Bank of England contract (£6.9m) ends on 19 April 2028. Has", "The DWP contract is worth £5.9m. Has"),
                         ("Hello,", "Hello [name],"), ("Hello,", "Hi there,"), ("I didn't", "I didn\u2019t")):
            ok, r = self.passes(DRAFT.replace(old, new, 1), True)
            self.assertTrue(ok, (new, r))

    def test_example_in_the_skill_passes(self):
        """The skill shows Claude the format: if the check and the skill drift apart, this fails."""
        text = (HERE / "skills" / "tender-signal-brief" / "SKILL.md").read_text(encoding="utf-8")
        example = next(p for p in text.split("```") if "## 1. Northgate" in p).strip() + "\n"
        u = "https://example.org/Notice/0000"
        rec = dict(rank=1, company="Northgate Facilities Ltd", numbers=dict(awards_recent=4, distinct_buyers=3, end_months=11.9), band="small", est_writers=1, seats=5, deal_gbp=22000,
                   competitive_wins=2.1, est_bids=5.2, median_bids_received=3, wins_breakdown=dict(full=2, calloff=1, direct=1, unknown=0), lookalike_like="CPV like Mitie, SureServe",
                   notices=[dict(notice("e", "Eastvale Council", "Grounds maintenance", 250000, "2026-01-15", "2027-01-14"), url=u)])
        with mock.patch.dict(REC, rec, clear=True):
            ok, r = self.passes(example, False)
        self.assertTrue(ok, r)
        for s in vb.SECTIONS: self.assertIn("**%s**" % s, text.split("```")[0])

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
