"""Contract, release-order and causal-replay checks on synthetic fixtures."""
from collections import Counter
import unittest
from unittest.mock import patch

from burst_schedule import CELLS, RATES, SEEDS, plan, burst_entry, per_second, schedule
from online import METHODS, LIMITS, Policy, spend
from replay import replay


class TestSchedule(unittest.TestCase):
    def test_order_and_load(self):
        arms, order, paths, total = Counter(), Counter(), Counter(), 0
        for seed in SEEDS:
            runs = tuple(plan(seed))
            order[runs] += 1
            traces = []
            for mode, arm in runs:
                arms[arm] += 1
                paths[arm, burst_entry(seed)] += 1
                means = RATES[mode]
                rates = per_second(seed, mode)
                if mode == "train":
                    for start in range(0, 30, 5):
                        pattern = rates[start:start+5]
                        self.assertEqual(sorted(pattern), [110]*3 + [260]*2)
                        self.assertTrue(any(u == v == 260 for u, v in
                                            zip(pattern, pattern[1:]+pattern[:1])))
                elif mode == "flash":
                    for start in range(0, 30, 2):
                        self.assertEqual(sorted(rates[start:start+2]), [80, 280])
                else:
                    self.assertEqual(rates, [140]*30)
                burst, shuffled, slots, times, phase = schedule(seed, mode)
                traces.append((burst, shuffled, phase))
                self.assertEqual(sorted(burst), sorted(shuffled))
                self.assertNotEqual(burst, shuffled)
                self.assertEqual(len(slots), len(times))
                self.assertEqual(sum(slots[::2]), len(slots)//4)
                self.assertTrue(all(u != v for u, v in zip(slots[::2], slots[1::2])))
                self.assertEqual(Counter(map(int, times)), dict(enumerate(rates)))
                self.assertEqual(len(times), 30*means)
                self.assertEqual(sum(t < 10 for t in times), 10*means)
                self.assertTrue(all(a < b for a, b in zip(times, times[1:])))
                total += len(times)
            self.assertEqual(traces, [traces[0]]*3)
        self.assertEqual(total, 529200)
        self.assertEqual(arms, {"A": 54, "C": 54})
        self.assertEqual((len(order), set(order.values())), (12, {3}))
        self.assertEqual((len(paths), set(paths.values())), (4, {27}))

    def test_extreme_request_patterns(self):
        for rate in RATES.values():
            for request in (False, True):
                n = rate * 10
                paid = balance = 0
                for i in range(1, n+1):
                    alert, balance = spend(i, n, balance, 10, request)
                    paid += alert
                    self.assertTrue(0 <= balance <= 10)
                    self.assertEqual(paid + balance, i//10)
                self.assertEqual((balance, paid), (0, rate))

    def test_guard_and_setup_exclusion(self):
        p = Policy(1000, 140)
        frames = [{"t": 1., "ready": 1.1, "txs": range(40)},
                  {"t": 12., "ready": 12.01, "txs": range(700)}]
        for i in range(1401):
            self.assertIsNone(p.observe(2.09+i/140., frames[:1]))
        first = p.observe(12.1, frames)
        self.assertEqual(first["completed"], 0)
        self.assertEqual(len(p.frames), 0)
        for t in (12.11, 12.12):
            result = p.observe(t, frames)
        self.assertEqual((result["completed"], result["visible"]), (700, 12.))
        self.assertEqual(len(p.frames), 1)
        self.assertEqual(set(result["scores"]), set(METHODS))
        self.assertEqual(set(LIMITS.values()), {10})

    def test_reconstruct_live_actions(self):
        # Dummy frames with nontrivial ingest delay, including one delayed
        # beyond the guard and one setup batch to exclude from features.
        seed, mode, arm = 9101, "train", "C"
        sends = [100 + t for t in schedule(seed, mode)[3]]
        p = Policy(CELLS[arm][1], RATES[mode])
        attempts, decisions, frames = [], [], []
        available = [{"t": 99., "ready": 99.1, "txs": range(9)}]
        boundaries = [104+4.5*i for i in range(8)]
        receipts = [next(t for t in boundaries if t > sent + .5) for sent in sends]
        counts = Counter(receipts)
        for i, t in enumerate(sorted(counts)):
            frames.append((t, t + (.25 if i == 2 else .02), counts[t]))
        cursor = 0
        for index, (sent, receipt) in enumerate(zip(sends, receipts, strict=True)):
            while cursor < len(frames) and frames[cursor][1] <= sent:
                t, ready, n = frames[cursor]
                available.append({"t": t, "ready": ready, "txs": range(n)})
                cursor += 1
            attempts.append({"index": index, "sent": sent, "observed": receipt})
            with patch("online.monotonic", new=lambda: sent + .001):
                d = p.observe(sent, available)
            if d is not None:
                decisions.append(d)
        key = (seed, mode, arm)
        totals = replay(key, attempts, decisions, frames)
        self.assertTrue(totals["older_but_unavailable"] > 0)
        self.assertEqual({totals[k] for k in METHODS}, {170})
        d = decisions[0]["alerts"]
        d["pace"] = not d["pace"]
        with self.assertRaisesRegex(ValueError, "different alerts"):
            replay(key, attempts, decisions, frames)


if __name__ == "__main__":
    unittest.main()
