"""Export a labeled, illustrative pair from the held-out diagnostic replay.

The caller supplies the earliest correctly diagnosed pair chosen by the
planner in a run. Offsets are milliseconds relative to the first entry.
This is the completed record for display. It contains future outcomes that
are unavailable to the policy at capture time.
"""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'diag-test'))
from traffic8 import RATES, treatment


def example(r, idx, tick):
    """idx counts from zero including warm-up. tick is a monotonic timestamp."""
    if not RATES[r['mode']] * 5 <= idx < len(r['pairs']):
        raise ValueError('Unscored pair')
    leg, stage, hold = treatment(r['seed'], r['mode'])[idx]
    if stage not in (1, 2):
        raise ValueError('No injected hold')
    counts = Counter(seq for pair in r['pairs'] for seq in (pair[4], pair[9]))
    arrivals = {}
    for seq, (stamp, _, n) in zip(sorted(counts), r['frames'], strict=True):
        if n != counts[seq]:
            raise ValueError('Receipt count mismatch')
        arrivals[seq] = stamp
    pair = r['pairs'][idx]
    origin = pair[0]
    legs = []
    for i in range(2):
        a, middle, http, ack, ledger = pair[i*5:i*5+5]
        receipt = arrivals[ledger]
        if (receipt - a > 5) != (i == leg):
            raise ValueError('Pair does not match the diagnostic endpoint')
        if not a <= tick < receipt or not a <= middle <= http <= ack:
            raise ValueError('Invalid capture time or gateway timestamps')
        legs.append([1000 * (t - origin) for t in (a, middle, http, ack, receipt)])
    return dict(idx=idx, leg=leg, stage=stage, hold=1000 * hold,
                tick=1000 * (tick - origin), legs=legs)
