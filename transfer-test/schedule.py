"""Rebuild every planned send and FIFO delay without using any outcomes."""
from random import Random

DURATION = 30
SEEDS = tuple(range(4600, 4608)) + tuple(range(5100, 5104))
RATES = {"steady": 100, "surge": 180}
CELLS = {"A": (5000, 1000), "C": (4500, 900)}


def schedule(seed, mode):
    # Path, assigned delay and phase are shared across both load profiles.
    assert seed in SEEDS and mode in RATES
    rng = Random(762000 + seed)
    phase = rng.uniform(0.25, 4.15)
    burst, shuffled = [], []
    for seconds in (30, 10):
        # Equal delay histograms, randomized segment order. 100 ms per bin.
        segment = [(.010, 10), (.055, 6), (.180, 4)] * (seconds // 2)
        rng.shuffle(segment)
        values = [d for d, count in segment for _ in range(count)]
        burst.extend(values)
        rng.shuffle(values)
        shuffled.extend(values)
    rates = []
    for _ in range(DURATION // 2):
        pair = [100, 100] if mode == "steady" else [120, 240]
        rng.shuffle(pair)
        rates.extend(pair)
    n = DURATION * RATES[mode]
    first = [0, 1] * (n // 4)
    rng.shuffle(first)
    slots = [node for i in first for node in (i, 1-i)]
    times = [s + (k + rng.uniform(.12, .88)) / rate
             for s, rate in enumerate(rates) for k in range(rate)]
    assert len(slots) == len(times) == n
    return burst, shuffled, slots, times, phase
