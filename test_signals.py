"""Tests for signals.py: python -m unittest test_signals"""
import json
import tempfile
import unittest
from pathlib import Path

import signals as S

C = dict(sig_w_visits=5, sig_visits_half=5, sig_w_pricing=5, sig_w_intent=5, sig_w_hiring=10, sig_hiring_half=2,
         sig_hiring_adds_seats=1, sig_use_tussell=1, timing_cap=100, bt_cap=60, bt_bids_per_writer=12, bt_min_seats=5,
         bt_price_per_seat=4400, bt_writers_full=40, bt_size_floor=0.4, bt_outsourced_share=0.5, bt_price_per_bid=3000,
         bt_units_full=40, band_mult_none=1, band_mult_small=1, band_mult_mid=1, band_mult_large=1, nonsme_mult=1)


def acc(name, coh, writers=4, timing=50.0, fit=60.0, est_bids=48.0, headcount=None):
    return dict(supplier=name, coh=coh, cohs=[coh] if coh else [], writers=writers, seats=max(5, writers), units=5, deal_gbp=22000,
                size=37.6, band="mid", timing=timing, fit=fit, est_bids=est_bids, priority=0, why="base", sme=True, headcount=headcount,
                numbers={})


def write(folder, name, rows, sample=False):
    Path(folder, name + ".json").write_text(json.dumps({"connector": name, "sample": sample, "rows": rows}), encoding="utf-8")


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def test_load_merges_by_ch_and_name(self):
        write(self.d, "lead_forensics", [{"company": "Softcat Plc", "ch_number": "2174990", "site_visits_30d": "6", "pricing_page_visit": "1", "source": "lf"}])
        write(self.d, "intent", [{"company": "SOFTCAT PLC", "intent_surge": 1, "source": "bombora"}])
        t = S.load_signals(self.d)
        self.assertEqual(t[("ch", "02174990")]["site_visits_30d"], 6)
        self.assertEqual(t[("name", "softcat")]["intent_surge"], 1)
        self.assertFalse(t[("ch", "02174990")]["sample"])

    def test_sample_flag_from_file_or_row(self):
        write(self.d, "reed_jobs", [{"company": "A Ltd", "hiring_bid_roles_90d": 2, "source": "SAMPLE"}])
        self.assertTrue(S.load_signals(self.d)[("name", "a")]["sample"])

    def test_timing_points_and_cap(self):
        e = {"site_visits_30d": 5, "pricing_page_visit": 1, "intent_surge": 1, "hiring_bid_roles_90d": 2}
        pts, words = S.timing_points(e, C)
        self.assertEqual(pts, 2.5 + 5 + 5 + 5)
        self.assertEqual(len(words), 4)
        a = acc("X", "1", timing=95)
        S.apply_signals([a], {("ch", "00000001"): dict(e, sources=["t"], sample=False)}, C)
        self.assertEqual(a["timing"], 100)

    def test_zero_weight_switches_off(self):
        off = dict(C, sig_w_visits=0, sig_w_pricing=0, sig_w_intent=0, sig_w_hiring=0)
        self.assertEqual(S.timing_points({"site_visits_30d": 9, "intent_surge": 1, "hiring_bid_roles_90d": 3}, off)[0], 0)

    def test_tussell_replaces_estimate_unless_headcount(self):
        a, b = acc("A", "1"), acc("B", "2", writers=9, headcount=9)
        t = {("ch", "00000001"): dict(est_bids_tussell=120, sources=["tussell"], sample=False),
             ("ch", "00000002"): dict(est_bids_tussell=120, sources=["tussell"], sample=False)}
        S.apply_signals([a, b], t, C)
        self.assertEqual((a["est_bids"], a["writers"], a["seats"], a["deal_gbp"]), (120, 10, 10, 44000))
        self.assertEqual(b["writers"], 9)

    def test_hiring_adds_seats_and_rerank(self):
        a, b = acc("A", "1", writers=4), acc("B", "2", writers=4)
        S.apply_signals([a, b], {("ch", "00000002"): dict(hiring_bid_roles_90d=3, sources=["reed"], sample=True)}, C)
        self.assertEqual(b["writers"], 7)
        self.assertGreater(b["priority"], a["priority"])
        self.assertTrue(b["why"].startswith("SAMPLE signals:"))
        self.assertIsNone(a["signals"])

    def test_bids_basis_ignores_hiring_seats(self):
        a = acc("A", "1", writers=4)
        S.apply_signals([a], {("ch", "00000001"): dict(hiring_bid_roles_90d=3, sources=["reed"], sample=False)}, C, basis="bids")
        self.assertEqual((a["writers"], a["seats"], a["deal_gbp"]), (4, 0, 72000))

    def test_ch_and_name_entries_merge(self):
        write(self.d, "lead_forensics", [{"company": "Softcat Plc", "ch_number": "02174990", "site_visits_30d": 5, "source": "lf"}])
        write(self.d, "reed_jobs", [{"company": "Softcat Plc", "hiring_bid_roles_90d": 2, "source": "reed"}])  # Reed has no CH number
        a = acc("Softcat Plc", "02174990", writers=4)
        S.apply_signals([a], S.load_signals(self.d), C)
        self.assertEqual((a["signals"]["site_visits_30d"], a["signals"]["hiring_bid_roles_90d"]), (5, 2))
        self.assertEqual(a["writers"], 6)

    def test_bids_basis_uses_tussell_even_with_headcount(self):
        a = acc("A", "1", writers=9, headcount=9)
        S.apply_signals([a], {("ch", "00000001"): dict(est_bids_tussell=100, sources=["t"], sample=False)}, C, basis="bids")
        self.assertEqual((a["est_bids"], a["writers"], a["deal_gbp"]), (100, 9, 150000))

    def test_model_estimate_kept(self):
        a = acc("A", "1", writers=4)
        S.apply_signals([a], {("ch", "00000001"): dict(est_bids_tussell=120, sources=["t"], sample=False)}, C)
        self.assertEqual((a["writers_est"], a["writers"]), (4, 10))


if __name__ == "__main__":
    unittest.main()
