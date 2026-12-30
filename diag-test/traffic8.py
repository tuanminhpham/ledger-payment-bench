"""Reproducible private traffic, random gateway interventions and service slots."""
from random import Random

DEV = tuple(range(9500,9512))
TEST = tuple(range(9600,9632))
SEEDS = DEV + TEST
RATES = {"crest":180,"ramp":160}
CELLS = {"A":(5000,1000),"C":(4500,900)}
DURATION = 30


def plan(seed):
    if seed not in SEEDS:
        raise ValueError(seed)
    modes = list(RATES)
    if (seed%100)//2%2:
        modes.reverse()
    return [(m,"AC"[seed%2]) for m in modes]


def burst_entry(seed):
    return ((seed%100)//8 + seed%2)%2


def service(seed,mode):
    if mode not in RATES:
        raise ValueError(mode)
    switch = ((seed%100)//4)%2 == int(mode=="ramp")
    slow = (seed%100)//16 == 0
    if seed in DEV:
        slow = seed%4 < 2
    periods = ([2,8,2,8] if slow else [8,2,8,2]) if switch else [5]*4
    return [r for r in periods for i in range(r*5)]


def per_second(seed,mode):
    rng = Random(1913000+seed)
    out = []
    for _ in range(6):
        if mode=="crest":
            block = [320,220,160,120,80] if seed in DEV else [340,240,140,100,80]
            rng.shuffle(block)
        elif mode=="ramp":
            block = [60,100,260,230,150] if seed in DEV else [50,100,190,300,160]
            k = rng.randrange(5)
            block = block[k:]+block[:k]
        else:
            raise ValueError(mode)
        out.extend(block)
    return out


def treatment(seed,mode):
    """A separate random draw per pair. Zero is sham. One or two select the gate."""
    rng = Random(3718000+2*seed+int(mode=='ramp'))
    rows=[]
    for _ in range(DURATION*RATES[mode]//2):
        leg = rng.randrange(2)
        stage = rng.choice((0,0,1,2))
        hold = rng.choice((.35,.85,1.6))
        rows.append((leg,stage,hold if stage else 0.))
    return rows


def schedule(seed, mode):
    if seed not in SEEDS:
        raise ValueError("invalid schedule id")
    rng = Random(1953000 + seed)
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
