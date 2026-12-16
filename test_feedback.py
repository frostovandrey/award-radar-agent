import json, os, random, tempfile, unittest
import feedback as fb


def row(outcome="won", holdout=0, **kw):
    r = dict(company="X", ch_number="1", tier="A", band="mid", fit=50, timing=50, size=50, est_bids=100,
             writers_est_model=5, bid_team_headcount="", site_visits_30d=0, intent_surge=0, hiring_bid_roles_90d=0,
             holdout=holdout, meetings=0, outcome=outcome, seats_sold="", amount_gbp="")
    r.update(kw)
    return r


def synthetic(n=200, seed=3):
    rng = random.Random(seed)
    rows = []
    for _ in range(n):
        intent = rng.choice([0, 1])
        visits = rng.randint(0, 20)
        noise = rng.gauss(0, 1)
        win = (1.5 * intent - 0.0 * visits + noise * 0.5) > 0.7
        rows.append(row("won" if win else "lost", intent_surge=intent, site_visits_30d=visits,
                        fit=rng.randint(30, 90), timing=rng.randint(30, 90), size=rng.randint(30, 90)))
    return rows


class T(unittest.TestCase):
    def test_seat_price_median(self):
        rows = [row(seats_sold=5, amount_gbp=22000), row(seats_sold=10, amount_gbp=48000),
                row(seats_sold=2, amount_gbp=9000), row("lost", seats_sold=3, amount_gbp=99999), row(seats_sold="", amount_gbp=5)]
        self.assertEqual(fb.seat_price(rows), 4500)  # 4400, 4800, 4500 -> median 4500

    def test_bids_per_writer_median(self):
        rows = [row(est_bids=120, bid_team_headcount=10), row(est_bids=60, bid_team_headcount=5),
                row(est_bids=90, bid_team_headcount=3), row(est_bids=50, bid_team_headcount=0), row(est_bids=50)]
        self.assertEqual(fb.bids_per_writer(rows), 12)

    def test_estimate_error_by_band(self):
        rows = [row(band="mid", bid_team_headcount=8, writers_est_model=4), row(band="mid", bid_team_headcount=6, writers_est_model=6),
                row(band="small", bid_team_headcount=3, writers_est_model=3)]
        e = fb.estimate_error(rows)
        self.assertEqual(e["mid"][0], 1.5)
        self.assertEqual(e["small"][0], 1.0)

    def test_logistic_sign_recovery(self):
        c = fb.logistic([r for r in synthetic() if r["outcome"] in ("won", "lost")])
        self.assertGreater(c["intent_surge"], 0.5)
        self.assertGreater(c["intent_surge"], abs(c["site_visits_30d"]) * 3)
        self.assertEqual(c, fb.logistic(synthetic()))  # deterministic

    def test_holdout_excluded_from_fit(self):
        base = synthetic(60)
        hold = [row("won", holdout=1, seats_sold=1, amount_gbp=999999, intent_surge=0) for _ in range(40)]
        a = fb.analyse(base, 30)
        b = fb.analyse(base + hold, 30)
        self.assertEqual(a["closed_fit"], b["closed_fit"])
        self.assertEqual(a["coefs"], b["coefs"])
        self.assertEqual(a["seat_price"], b["seat_price"])
        self.assertEqual(b["closed_holdout"], 40)

    def test_below_minimum(self):
        res = fb.analyse(synthetic(10), 30)
        self.assertFalse(res["enough"])
        self.assertEqual(res["coefs"], {})
        lines = fb.lines_summary(res, {}, {})
        self.assertTrue(any("not enough outcomes" in l for l in lines))
        self.assertEqual(fb.propose(["- bt_price_per_seat: 4400 | x\n"], res), {})

    def test_proposal_rules(self):
        lines = ["- bt_price_per_seat: 4400 | x\n", "- bt_bids_per_writer: 12 | x\n", "- sig_w_intent: 5 | x\n", "- sig_w_hiring: 10 | y\n"]
        res = {"seat_price": 4549, "bids_per_writer": 11.26, "coefs": {"intent_surge": 5.0, "hiring_bid_roles_90d": -0.9, "site_visits_30d": 0.1}}
        p = fb.propose(lines, res)
        self.assertEqual(p, {"bt_price_per_seat": 4500, "bt_bids_per_writer": 11.3, "sig_w_intent": 10.0, "sig_w_hiring": 5.0})
        new = fb.apply_proposal(lines, p)
        self.assertEqual(new[2], "- sig_w_intent: 10 | x\n")

    def test_diff_never_touches_scoring(self):
        sp = fb.SP.path("scoring.md")
        before = open(sp, "rb").read()
        fb.main(["--sample"])
        fb.main(["--sample", "--draw-holdout"])
        self.assertEqual(before, open(sp, "rb").read())
        out = os.path.join(fb.SP.out_dir(), "sample-enriched", "feedback")
        self.assertTrue(os.path.exists(os.path.join(out, "scoring-proposed.diff")))
        self.assertTrue(os.path.exists(os.path.join(out, "feedback-report.md")))

    def test_holdout_determinism_and_bands(self):
        accs = [{"rank": i, "company": f"C{i}", "ch_number": str(i), "band": "large" if i <= 10 else "mid" if i <= 25 else "small"}
                for i in range(1, 41)]
        a, b = fb.draw_holdout(accs, 7), fb.draw_holdout(accs, 7)
        self.assertEqual(a["companies"], b["companies"])
        self.assertNotEqual(a["companies"], fb.draw_holdout(accs, 8)["companies"])
        cnt = {}
        for c in a["companies"]:
            self.assertLessEqual(c["rank"], 30)
            cnt[c["band"]] = cnt.get(c["band"], 0) + 1
        self.assertEqual(cnt, {"large": 2, "mid": 3, "small": 1})  # 10, 15, 5 accounts in ranks 1-30 -> 2, 3, 1
        self.assertEqual(a["seed"], 7)
        self.assertEqual(a["until"][:2], "20")

    def test_sample_paths(self):
        rows = fb.load_rows(fb.SAMPLE_CSV)
        self.assertEqual(len(rows), 60)
        res = fb.analyse(rows, 30)
        self.assertTrue(res["enough"])
        self.assertEqual(res["closed_holdout"], 12)

    def test_json_rows_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "o.json")
            json.dump({"rows": [row()]}, open(p, "w"))
            self.assertEqual(len(fb.load_rows(p)), 1)


if __name__ == "__main__":
    unittest.main()
