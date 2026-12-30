"""Frozen load profiles, delay traces and balanced run order. No learned inputs."""
from random import Random

SEEDS = tuple(range(9300, 9332))
SITES = tuple(range(9400, 9436))
RATES = {"spike": 180, "wave": 170, "spikevar": 180, "wavevar": 170}
CELLS = {"A": (5000, 1000), "C": (4500, 900)}
DURATION = 30


def plan(seed):
    if seed not in SEEDS + SITES:
        raise ValueError("invalid schedule id")
    arm = "AC"[seed % 2]
    # Balanced four-treatment Williams square within arm.
    order = ((0,1,3,2), (1,2,0,3), (2,3,1,0), (3,0,2,1))
    return [(tuple(RATES)[k],arm) for k in order[((seed - SEEDS[0]) // 2) % 4]]


def burst_entry(seed):
    return seed%2 if seed in SITES else ((seed-SEEDS[0])//8)%2


def service(seed, mode):
    if mode not in RATES:
        raise ValueError(mode)
    slow = ((seed-9300)//4)%2 == 0
    periods = ([2,8,2,8] if slow else [8,2,8,2]) if mode.endswith("var") else [5]*4
    return [r for r in periods for i in range(r*5)]


def per_second(seed, mode):
    rng = Random(913000 + seed)
    rates = []
    for _ in range(6):
        # Same mean by block in both service settings.
        if mode.startswith("spike"):
            block = [320, 220, 160, 120, 80]
            rng.shuffle(block)
        elif mode.startswith("wave"):
            block = [60, 140, 290, 240, 120]
            k = rng.randrange(5)
            block = block[k:] + block[:k]
        else:
            raise ValueError(mode)
        rates.extend(block)
    return rates


def schedule(seed, mode):
    if seed not in SEEDS + SITES:
        raise ValueError("invalid schedule id")
    rng = Random(953000 + seed)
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
