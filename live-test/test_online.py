"""Check causality, exact quotas, and replay against an old batch archive."""
import csv
import io
from collections import Counter, defaultdict
from random import Random
from pathlib import Path
import unittest
import zipfile

from online import Policy, METHODS, features, score, spend


class TestOnline(unittest.TestCase):
    def test_quota(self):
        for n in (10, 20, 100, 1000, 1800, 1900):
            for limit in (10, 100):
                for scenario in ("never", "always", "random", "late"):
                    rng = Random(n)
                    count = balance = 0
                    for i in range(1, n + 1):
                        high = {"never": False, "always": True, "random": rng.random() < .15,
                                "late": i > n - 20}[scenario]
                        alert, balance = spend(i, n, balance, limit, high)
                        count += alert
                        self.assertTrue(0 <= balance <= limit)
                        self.assertEqual(count + balance, i // 10)
                    self.assertEqual(count, n // 10)

    def test_guard(self):
        policy = Policy(1000, 100)
        frames = [{"t": 1., "txs": [0]}, {"t": 5., "txs": []},
                  {"t": 9., "txs": range(600)}, {"t": 12., "txs": range(10)}]
        for i in range(1001):
            self.assertIsNone(policy.observe(2.09 + i * .01, frames))
        result = policy.observe(12.1, frames)
        self.assertEqual(result["visible"], 9.)
        self.assertEqual(result["completed"], 600)
        for t in (12.11, 12.12):
            result = policy.observe(t, frames)
        self.assertEqual(result["completed"], 610)
        self.assertEqual(result["visible"], 12.)
        self.assertEqual(set(result["alerts"]), set(METHODS))

    def test_old_archive(self):
        """Compare streaming feature construction with the vectorized original.

        Optional dependency versions match transfer-test/requirements.txt.
        """
        import sys
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root / "transfer-test"))
        from predict import features as batch_features
        import numpy as np
        rows = defaultdict(list)
        with zipfile.ZipFile(root / "alert-test/tables/attempts.csv.zip") as z:
            with z.open("attempts.csv") as stream:
                for r in csv.DictReader(io.TextIOWrapper(stream, encoding="utf8")):
                    rows[r["seed"], r["mode"], r["arm"]].append((int(r["index"]), float(r["sent"]),
                                                                float(r["observed"])))
        checked = 0
        for (_, mode, arm), group in rows.items():
            cap = 1000 if arm == "A" else 900
            rate = 100 if mode == "steady" else 180
            policy = Policy(cap, rate)
            sent, observed = np.array(sorted(group)).T[1:]
            all_x = batch_features(sent, observed, cap)
            frames = [{"t": t, "txs": range(c)} for t, c in sorted(Counter(observed).items())]
            counts = Counter()
            seen = []
            for i, value in enumerate(sent):
                while len(seen) < len(frames) and frames[len(seen)]["t"] <= value:
                    seen.append(frames[len(seen)])
                result = policy.observe(float(value), seen)
                if result is None:
                    self.assertTrue(i < 10 * rate or i % 2 == 0)
                    continue
                checked += 1
                x = features(policy.sent, cap, result["frame_t"], result["completed"])
                self.assertLess(max(abs(all_x[i//2] - x)), 1.e-12)
                for name, p in score(all_x[i//2], policy.model).items():
                    self.assertAlmostEqual(p, result["scores"][name], places=10)
                counts.update(result["alerts"])
            self.assertEqual(set(counts.values()), {rate})
        self.assertEqual(checked, 44800)


if __name__ == "__main__":
    unittest.main()
