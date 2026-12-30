"""Fixed workloads for tests at 190 planned payments/second."""

from random import Random
from collections import Counter

RATE = 190
DURATION = 30
CELLS = {"A": (5000, 1000), "B": (4500, 1000), "C": (4500, 900)}
SEEDS = (2400, 2401, 2402, 2403)


def schedule(seed):
    n = RATE * DURATION
    rng = Random(781000 + seed)
    while True:
        lengths = [rng.randint(9, 21) for _ in range(3)]
        lengths.append(60 - sum(lengths))
        if 9 <= lengths[-1] <= 21 and len(set(lengths)) == 4:
            break
    while True:
        cuts = [0] + sorted(rng.sample(range(1, 240), 4)) + [240]
        gaps = [b - a for a, b in zip(cuts, cuts[1:])]
        if min(gaps) >= 12 and max(gaps) <= 95:
            break
    b = [0.02] * gaps[0]
    for high, low in zip(lengths, gaps[1:]):
        b.extend([0.12] * high + [0.02] * low)
    s = b[:]
    rng.shuffle(s)
    assert Counter(s) == Counter(b) == {0.12: 60, 0.02: 240}
    assert all(b[:-k] != b[k:] for k in range(1, 151))
    tail = [0.02] * 44 + [0.12] * 20 + [0.02] * 36
    b += tail
    rng.shuffle(tail)
    s += tail
    first = [0, 1] * (n // 4)
    rng.shuffle(first)
    times = [(j + rng.uniform(0.12, 0.88)) / RATE for j in range(n)]
    slot = [v for i in first for v in (i, 1 - i)]
    return b, s, slot, times, rng.uniform(0.25, 4.15)
