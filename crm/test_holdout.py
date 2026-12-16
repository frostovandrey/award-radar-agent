"""Holdout accounts get no signal-led treatment: python -m unittest crm.test_holdout"""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402
import hubspot_sync as hs  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from connectors import hubspot as chub, nooks  # noqa: E402


def accs():
    return [{"company": "Co %d" % i, "ch_number": "0000000%d" % i, "rank": i, "owner": "BDR 1", "priority": 90 - i, "why": "w",
             "est_writers": 5, "deal_gbp": 22000, "main_signal": "s", "numbers": {}, "open_tenders": []} for i in range(1, 6)]


class T(unittest.TestCase):
    def setUp(self):
        self.f = Path(tempfile.mkdtemp()) / "holdout.json"

    def draw(self, until):
        self.f.write_text(json.dumps({"until": until, "companies": [{"company": "Co 2", "ch_number": "00000002"}]}), encoding="utf-8")

    def test_mark_and_expiry(self):
        self.draw("2027-03-14")
        a = common.mark_holdout(accs(), self.f, today=dt.date(2026, 12, 14))
        self.assertEqual([x["company"] for x in a if x["holdout"]], ["Co 2"])
        b = common.mark_holdout(accs(), self.f, today=dt.date(2027, 3, 14))
        self.assertFalse(any(x["holdout"] for x in b))
        self.assertFalse(any(x["holdout"] for x in common.mark_holdout(accs(), self.f.parent / "none.json")))

    def test_holdout_skipped_everywhere(self):
        self.draw("2099-01-01")
        a = common.mark_holdout(accs(), self.f)
        plan = hs.build_plan(a, {}, today=dt.date(2026, 12, 14))
        self.assertNotIn("Co 2", [t["company"] for t in plan["tasks"] + plan["deals"] + plan["companies"]])
        self.assertEqual(plan["holdout_skipped"], ["Co 2"])
        contacts = [{"company": x["company"], "ch_number": x["ch_number"], "contacts": [{"name": "P", "email": "p%d@example.com" % i}]}
                    for i, x in enumerate(a)]
        self.assertNotIn("Co 2", [e["company"] for e in chub.plan_enrolments(a, contacts)["enrolments"]])
        self.assertNotIn("Co 2", [r["company"] for r in nooks.build_call_list(a, contacts)])


if __name__ == "__main__":
    unittest.main()
