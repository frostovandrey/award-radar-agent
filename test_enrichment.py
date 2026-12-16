"""Tests for enrichment.py (no network, no paid account). Run: python -m unittest test_enrichment"""
import os, unittest
import enrichment as E
from fetch_and_score import load_scoring
HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(HERE, "enrichment-samples")


def acc(name, ch, writers, fit=80.0, timing=80.0, sme=None):
    return dict(supplier=name, coh=ch, cohs=[ch] if ch else [], writers=writers, seats=max(5, writers), units=max(5, writers), deal_gbp=max(5, writers) * 4400,
                size=0.0, band="mid", fit=fit, timing=timing, sme=sme, priority=0.0, why="est", retender_value=0, total=0, numbers=dict(est_writers=writers))


class T(unittest.TestCase):
    cfg = load_scoring(os.path.join(HERE, "profiles", "autogenai", "scoring.md"))

    def test_titles(self):
        for t in ["Bid Manager", "Senior Bid Writer", "Head of Bids", "Tender Coordinator", "Proposal Writer", "Bid & Proposal Lead"]: self.assertTrue(E.is_bid_role(t), t)
        for t in ["Account Manager", "Estimator", "Sales Director", "Quantity Surveyor", "Bid", "Software Engineer"]: self.assertFalse(E.is_bid_role(t), t)

    def test_account_csv_and_ch_match(self):
        tb = E.load_headcount(os.path.join(S, "SAMPLE-headcount-accounts.csv"))
        self.assertEqual(tb[("ch", "02174990")]["headcount"], 24)
        self.assertTrue(all(e["sample"] for e in tb.values()))
        self.assertEqual(E.match(acc("Civica UK Ltd", None, 7), tb)["headcount"], 2)  # name match when no CH number in the file

    def test_people_csv_counts_bid_roles_only(self):
        tb = E.load_headcount(os.path.join(S, "SAMPLE-clay-people.csv"))
        self.assertEqual(tb[("ch", "02548628")]["headcount"], 6)  # 8 people, account manager and estimator dropped
        self.assertEqual(tb[("ch", "01846493")]["headcount"], 2)

    def test_override_recomputes_and_reranks(self):
        a, b = acc("Small Co", "00000001", 3), acc("Big Co", "00000002", 3)
        tb = {("ch", "00000002"): dict(company="Big Co", headcount=30, source="clay", as_of="", people=[], sample=False)}
        l = [a, b]
        self.assertEqual(E.apply_headcount(l, tb, self.cfg), 1)
        self.assertIs(l[0], b)
        self.assertEqual((b["writers"], b["writers_est"], b["seats"], b["band"]), (30, 3, 30, "large"))
        self.assertEqual(b["deal_gbp"], round(30 * self.cfg["bt_price_per_seat"]))
        self.assertIn("CHECK", b["why"])  # 30 vs 3 is a big gap
        self.assertEqual(a["headcount_source"], "estimate"); self.assertIsNone(a["headcount"])
        self.assertEqual(b["numbers"]["est_writers"], 3)

    def test_cap_and_min_seats(self):
        a = acc("X", "00000003", 10)
        E.apply_headcount([a], {("ch", "00000003"): dict(company="X", headcount=500, source="", as_of="", people=[], sample=False)}, self.cfg)
        self.assertEqual(a["writers"], int(self.cfg["bt_cap"]))
        a = acc("Y", "00000004", 2)
        E.apply_headcount([a], {("ch", "00000004"): dict(company="Y", headcount=1, source="", as_of="", people=[], sample=False)}, self.cfg)
        self.assertEqual((a["writers"], a["seats"], a["band"]), (1, int(self.cfg["bt_min_seats"]), "small"))

    def test_gap_flag(self):
        self.assertIsNone(E.gap_flag(10, 12)); self.assertIsNone(E.gap_flag(2, 4))
        self.assertIsNotNone(E.gap_flag(4, 12)); self.assertIsNotNone(E.gap_flag(0, 5)); self.assertIsNotNone(E.gap_flag(20, 6))

    def test_bad_csv(self):
        p = os.path.join(HERE, "output", "_bad.csv"); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f: f.write("company,foo\nA,1\n")
        with self.assertRaises(SystemExit): E.load_headcount(p)
        os.remove(p)


if __name__ == "__main__": unittest.main()
