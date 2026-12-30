"""Arithmetic and gate checks using artificial counts. No benchmark data needed."""
import unittest
import analyze_results as a


def synthetic(missing=None, train_effect=4, level_effect=-9, baseline=25):
    rows = []
    for seed in a.SEEDS:
        for profile, arm in a.cells(seed):
            effects = {"flash": 12, "train": train_effect, "level": level_effect}
            n = {"flash": 100, "train": 200, "level": 300}[profile]
            if missing == (seed, profile):
                n = 0
            methods = {}
            for k in a.METHODS:
                rate = (20 + effects[profile] + seed % 3 if k == a.CANDIDATE
                        else baseline if k == a.REFERENCE else 22)
                hits = n * rate // 100
                pct = a.pct(hits, n)
                methods[k] = dict(alerts=140, tp=hits, fp=140-hits, fn=n-hits,
                                  before_receipt=140, tp_before=hits, tp_250ms=hits,
                                  forced=0, forced_expiry=0, forced_drain=0, forced_tp=0,
                                  early_recall_pct=pct, recall_pct=pct, recall_250ms_pct=pct,
                                  precision_pct=hits/1.4)
            rows.append(dict(seed=seed, mode=profile, arm=arm, events=n,
                             scored=1400, methods=methods))
    return rows


class Inference(unittest.TestCase):
    def test_quantile(self):
        self.assertEqual(a.quantiles(range(100)), {"p50": 49, "p95": 94, "p99": 98})

    def test_t_distribution(self):
        self.assertAlmostEqual(a.t_pvalue(1., 1), .5, places=12)
        self.assertAlmostEqual(a.t_pvalue(-1., 1), .5, places=12)
        self.assertAlmostEqual(a.critical(36), 2.03010792825, places=9)
        self.assertAlmostEqual(a.critical(2), 12.70620473617, places=9)
        for df in range(1, 36):
            self.assertAlmostEqual(a.t_pvalue(a.critical(df+1), df), .05, places=12)

    def test_exact_sign_and_deletion(self):
        d = a.contrast({1: 1, 2: 3, 3: 0, 4: 5, 5: 6})
        self.assertEqual((d["wins"], d["ties"], d["losses"]), (4, 1, 0))
        self.assertEqual(d["sign_p"], .125)
        self.assertEqual(d["min_leave_one_out"], 2.25)
        self.assertEqual(d["max_leave_one_out"], 3.75)

    def test_undefined(self):
        for d in [{}, {1: 1}, {1: 0, 2: 0}, {1: 1, 2: 1}]:
            self.assertIsNone(a.contrast(d)["ci"])
            self.assertIsNone(a.contrast(d)["t_p"])

    def test_holm_monotonic(self):
        self.assertEqual(a.holm({"a": .1, "b": .02, "c": .024, "d": None}),
                         {"a": .2, "b": .08, "c": .08, "d": 1.})

    def test_equal_weights_and_gate(self):
        g, missing, passed, controls = a.population(synthetic(baseline=24))
        self.assertFalse(missing)
        self.assertTrue(passed)
        self.assertTrue(all(controls.values()))
        r = g["bursts"]
        self.assertEqual(r["methods"][a.CANDIDATE]["early_recall_pct"], 29)
        self.assertNotEqual(r["methods"][a.CANDIDATE]["pooled_early_recall_pct"], 29)
        self.assertEqual(r["comparisons"][a.REFERENCE]["mean"], 5)
        self.assertEqual(len(r["comparisons"][a.REFERENCE]["deltas"]), 36)
        self.assertEqual(len(g["C"]["valid_seeds"]), 18)
        self.assertLess(g["level"]["comparisons"][a.REFERENCE]["mean"], 0)

    def test_null_profile_blocks_claim(self):
        g, _, passed, controls = a.population(synthetic())
        self.assertGreater(g["bursts"]["comparisons"][a.REFERENCE]["ci"][0], 0)
        self.assertEqual(g["train"]["comparisons"][a.REFERENCE]["mean"], 0)
        self.assertFalse(passed)
        self.assertFalse(any(controls.values()))

    def test_zero_event_shock_blocks_claim(self):
        g, missing, passed, _ = a.population(synthetic((9100, "train"), baseline=24))
        self.assertEqual(missing, [[9100, "train", "A"]])
        self.assertFalse(passed)
        self.assertNotIn(9100, g["bursts"]["valid_seeds"])
        self.assertIn(9100, g["flash"]["valid_seeds"])
        self.assertEqual(g["bursts"]["scored"], 72*1400)

    def test_zero_event_level_but_primary_complete(self):
        g, missing, passed, _ = a.population(synthetic((9100, "level"), baseline=24))
        self.assertEqual(missing, [[9100, "level", "A"]])
        self.assertTrue(passed)
        self.assertIn(9100, g["bursts"]["valid_seeds"])

    def test_missing_or_duplicate(self):
        rows = synthetic()
        for broken in [rows[:-1], rows + rows[:1], rows[:-1]+rows[:1]]:
            with self.assertRaises(ValueError):
                a.population(broken)


if __name__ == "__main__":
    unittest.main()
