"""The small facts file must pick the right contracts and hold nothing that is not in the full record."""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import brief_facts as bf


def notice(i, value, date, end, title="Cleaning", **k):
    return dict(dict(id=i, url="https://example.test/Notice/" + i, buyer="Buyer " + i, title=title, value=value, date=date, end_date=end, framework=False, supplier_count=1), **k)


def record(notices, end_months=12.0, signal="main"):
    return dict(meta=dict(run="2026-01-01 05:00 UTC", newest="2025-12-30", min_value=100000), accounts=[dict(
        rank=1, company="Acme Ltd", signal_notice=signal, notices=notices, lookalike_like="CPV like Jacobs, Atkins", est_writers=2, seats=5, deal_gbp=22000,
        competitive_wins=4.5, est_bids=11.2, band="small", median_bids_received=None, wins_breakdown=dict(full=4, calloff=5, direct=0, unknown=0),
        numbers=dict(end_months=end_months, awards_recent=9, distinct_buyers=4))])


MAIN = notice("main", 2500000.0, "2025-03-01", "2027-01-01")
NOTICES = [notice("new", 50000, "2025-12-30", "not stated"), notice("fresh", 300000.4, "2025-12-20", "2029-01-01"), MAIN,
           notice("soon", 400000, "2025-02-01", "2026-04-01"), notice("later", 900000, "2025-02-01", "2026-11-01"),
           notice("bigger", 9000000, "2025-02-01", "2026-03-01"), notice("past", 800000, "2025-02-01", "2025-12-01"), notice("tiny", 9000, "2025-02-01", "2026-02-01")]


class Facts(unittest.TestCase):
    def one(self, *a, **k): return bf.facts(record(*a, **k))["accounts"][0]

    def test_picks(self):
        f = self.one(NOTICES)
        self.assertEqual((f["contract_ending"]["buyer"], f["contract_ending"]["months_away"]), ("Buyer main", 12.0))
        self.assertEqual(f["another_ends_sooner"]["buyer"], "Buyer bigger")  # the biggest of the sooner ones, also when it is bigger than the main one; not past, tiny or later
        self.assertEqual(f["newest_win"]["end_date"], "not stated")
        self.assertEqual([n["buyer"] for n in f["other_recent_wins"]], ["Buyer fresh", "Buyer main"])
        self.assertEqual((f["similar_companies"], f["bid_team"]["seat_minimum_applied"]), (["Jacobs", "Atkins"], True))

    def test_signal_is_an_award(self):  # then the contract that ends is found by its months, not by the signal
        self.assertEqual(self.one(NOTICES, signal="new")["contract_ending"]["buyer"], "Buyer main")

    def test_nothing_ends(self):
        f = self.one([notice("new", None, "2025-12-30", "not stated")], end_months=None, signal="new")
        self.assertEqual((f["contract_ending"], f["another_ends_sooner"], f["other_recent_wins"], f["newest_win"]["amount"]), (None, None, [], "not stated"))

    def test_shared_contract(self):
        self.assertEqual(bf.contract(notice("x", 1, "2025-01-01", "2026-01-01", title="Advice (5 of 8)"))["firms"], 8)
        self.assertTrue(bf.contract(notice("x", 1, "2025-01-01", "2026-01-01", framework=True))["shared"])
        self.assertNotIn("shared", bf.contract(MAIN))

    def test_formats(self):
        self.assertEqual([bf.full_amount(v) for v in (6857968.8, 505000, None)], ["£6,857,968.80", "£505,000", "not stated"])
        self.assertEqual([bf.short_amount(v) for v in (6857968.8, 38000000, 26250000, 905905.32, 999999.9)], ["£6.9m", "£38m", "£26.3m", "£905,905", "£1,000,000"])
        self.assertEqual(bf.long_date("2028-04-09"), "9 April 2028")

    def test_real_data_is_small_and_in_the_record(self):
        data = json.loads((HERE / "output" / "accounts.json").read_text(encoding="utf-8"))
        out = bf.facts(data)
        self.assertLess(len(json.dumps(out)), 15000)
        self.assertEqual([a["rank"] for a in out["accounts"]], [1, 2, 3])
        for a, rec in zip(out["accounts"], data["accounts"]):
            have = {(n["url"], n["buyer"], bf.full_amount(n["value"]), bf.long_date(n["date"]), bf.long_date(n["end_date"])) for n in rec["notices"]}
            for c in [a["contract_ending"], a["another_ends_sooner"], a["newest_win"]] + a["other_recent_wins"]:
                if c: self.assertIn((c["url"], c["buyer"], c["amount"], c["published_date"], c["end_date"]), have)


if __name__ == "__main__":
    unittest.main()
