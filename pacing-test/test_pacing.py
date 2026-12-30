"""Check hard quota accounting, causality and historical action values."""
import itertools
from functools import lru_cache
from pathlib import Path
import statistics
import sys
import time

from pacing import Pacers, PACED, INPUTS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'live-test'))
from online import spend


def exact(y):
    """Independent recursion with the terminal quota and overflow enforced."""
    n = len(y)

    @lru_cache(None)
    def value(i, previous):
        if i > n:
            return 0 if previous == 0 else -10000
        b = previous + int(i % 10 == 0)
        if b > 10:
            return -10000
        return max(value(i + 1, b - a) + a * y[i - 1] for a in range(min(1, b) + 1))

    return value


def check_dp():
    import random
    from fit_pacing import margins
    rng = random.Random(42)
    for n, p in itertools.product((20, 110, 130), (0, .01, .1, .8, 1.)):
        y = [int(rng.random() < p) for _ in range(n)]
        z = margins(y).reshape(n, 10)
        value = exact(y)
        for i in range(1, n + 1):
            for b in range(1, min(10, i // 10) + 1):
                use = value(i + 1, b - 1) + y[i - 1]
                skip = value(i + 1, b)
                if min(use, skip) >= 0:
                    assert use - skip == z[i - 1, b - 1]
    print("Verified spend margins against independent exact recursion")


def check_old():
    from fit_pacing import training
    hits = {k: [] for k in PACED}
    elapsed = []
    for key, x, y in training():
        n = len(y)
        pc = Pacers(*map(int, key.split('/')), n)
        credit, used, caught = (dict.fromkeys(PACED, 0) for _ in range(3))
        for i, row in enumerate(x, 1):
            scores = dict(zip(INPUTS.values(), row[5:], strict=True))
            begin = time.perf_counter_ns()
            q = pc.step(i, tuple(row[:5]), scores, credit)
            elapsed.append((time.perf_counter_ns() - begin) / 1000)
            assert set(q) == set(PACED) and all(v in (0., 1.) for v in q.values())
            for k in PACED:
                flag, credit[k] = spend(i, n, credit[k], 10, q[k] >= .5)
                used[k] += flag
                caught[k] += flag * y[i - 1]
                assert 0 <= credit[k] <= 10 and used[k] + credit[k] == i // 10
        for k in PACED:
            assert used[k] == n // 10
            hits[k].append(caught[k] * 100 / sum(y))
    assert len(elapsed) == 67200
    print("Historical calibration checks only. In-sample mean run recall (%)")
    for k, recalls in hits.items():
        print(k, round(float(statistics.mean(recalls)), 3))
    print("Historical local replay p95 (microseconds)", statistics.quantiles(elapsed, n=100)[94])


if __name__ == "__main__":
    check_dp()
    check_old()
