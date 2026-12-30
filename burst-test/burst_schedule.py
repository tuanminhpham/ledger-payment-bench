"""Frozen load profiles, delay traces and balanced run order. No learned inputs."""
from itertools import permutations
from random import Random

SEEDS = tuple(range(9100, 9136))
RATES = {"flash": 180, "train": 170, "level": 140}
CELLS = {"A": (5000, 1000), "C": (4500, 900)}
DURATION = 30


def plan(seed):
    """Each arm runs all six mode permutations three times."""
    if seed not in SEEDS:
        raise ValueError("invalid schedule id")
    arm = "AC"[seed % 2]
    modes = list(permutations(RATES))[((seed - SEEDS[0]) // 2) % 6]
    return [(mode, arm) for mode in modes]


def burst_entry(seed):
    return ((seed - SEEDS[0]) // 2) % 2


def per_second(seed, mode):
    """Each warm-up and measurement window has exactly its nominal mean."""
    rng = Random(811000 + seed)
    if mode == "flash":
        rates = []
        for _ in range(DURATION // 2):
            pair = [80, 280]
            rng.shuffle(pair)
            rates.extend(pair)
    elif mode == "train":
        rates = []
        block = [260, 260, 110, 110, 110]
        for _ in range(DURATION // 5):
            k = rng.randrange(5)
            rates.extend(block[k:] + block[:k])
    elif mode == "level":
        rates = [140] * DURATION
    else:
        raise ValueError("undefined mode")
    return rates


def schedule(seed, mode):
    if seed not in SEEDS:
        raise ValueError("invalid schedule id")
    rng = Random(762000 + seed)
    phase = rng.uniform(.25, 4.15)
    burst, shuffled = [], []
    for seconds in (30, 10):
        segments = [(.010, 10), (.055, 6), (.180, 4)] * (seconds // 2)
        rng.shuffle(segments)
        bins = [d for d, count in segments for _ in range(count)]
        burst.extend(bins)
        rng.shuffle(bins)
        shuffled.extend(bins)
    rates = per_second(seed, mode)
    n = DURATION * RATES[mode]
    first = [0, 1] * (n // 4)
    rng.shuffle(first)
    slots = [node for i in first for node in (i, 1-i)]
    times = [s + (k + rng.uniform(.12, .88)) / rate
             for s, rate in enumerate(rates) for k in range(rate)]
    assert len(slots) == len(times) == n
    assert sum(rates[:10]) == 10 * RATES[mode]
    return burst, shuffled, slots, times, phase
