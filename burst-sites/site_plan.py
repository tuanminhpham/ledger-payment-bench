"""Offline plan and code identities for a separate twelve-day physical pilot."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SITE = ROOT / "sites"
BURST = ROOT / "burst-test"
sys.path[:0] = [str(BURST), str(SITE)]

import hosts
import worker
from worker import require
import burst_schedule as workload

SEEDS = tuple(range(9200, 9212))
# Use a fresh RNG sequence, outside the calibration and virtual trial ranges.
# Only this process changes the generator's accepted IDs.
workload.SEEDS = SEEDS
MODES = {"steady": "flash", "surge": "train"}


def original(seed):
    require(seed in SEEDS, "unknown site-day")
    return hosts.SEEDS[seed - SEEDS[0]]


def placement(seed):
    return hosts.placement(original(seed))


def window(seed, day_zero):
    return hosts.window(original(seed), day_zero)


def cell(seed, position):
    mode, arm = hosts.cell(original(seed), position)
    return MODES[mode], arm


def provenance():
    paths = [SITE / n for n in ("hosts.py", "worker.py", "run_sites.py")]
    paths += [HERE / n for n in ("site_plan.py", "run_burst.py", "regional_summary.py")]
    paths += [BURST / "frozen.txt"]
    return {str(path.relative_to(ROOT)): sha256(path.read_bytes()).hexdigest() for path in paths}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day0", help="First UTC date, YYYY-MM-DD")
    args = parser.parse_args()
    for s in SEEDS:
        start, end = window(s, args.day0)
        print(s, start.isoformat(), end.isoformat(), "controller V0 V1", *placement(s),
              "order", *(cell(s, k) for k in range(4)))
