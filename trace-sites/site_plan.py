"""Schedule private three-site measurements without contacting any host."""
from datetime import date, timedelta
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SITE = ROOT / "sites"
TRACE = ROOT / "trace-test"
sys.path[:0] = [str(TRACE), str(SITE)]
import hosts
import worker as worker
from worker import require
import trace_schedule as workload

SEEDS = workload.SITES
CALIBRATION = SEEDS[:12]
EVALUATION = SEEDS[12:]


def digest(record):
    data = json.dumps(record, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def provenance():
    files = [SITE / n for n in ("hosts.py", "worker.py", "run_sites.py")]
    files += [HERE / n for n in ("site_plan.py", "run_trace.py", "physical.py")]
    files += [TRACE / "frozen.txt", ROOT / "pacing-test" / "measure.py"]
    return {str(p.relative_to(ROOT)): sha256(p.read_bytes()).hexdigest() for p in files}


def original(seed):
    require(seed in SEEDS, "unknown site day")
    return hosts.SEEDS[(seed - SEEDS[0]) % 12]


def placement(seed):
    return hosts.placement(original(seed))


def window(seed, day_zero):
    """Reserve one two-hour window each day. Rotate time slots every 12 days."""
    local = original(seed)
    epoch = (seed - SEEDS[0]) // 12
    day = date.fromisoformat(day_zero) + timedelta(days=12 * epoch)
    start = hosts.window(local, day.isoformat())[0]
    start = start.replace(hour=(start.hour + 8 * epoch) % 24)
    return start, start + timedelta(hours=2)


def cell(seed, position, variable=False):
    mode, arm = hosts.cell(original(seed), position)
    return {"steady": "spike", "surge": "wave"}[mode] + ("var" if variable else ""), arm


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("day0", help="First UTC date, YYYY-MM-DD")
    args = parser.parse_args()
    for s in SEEDS:
        start, end = window(s, args.day0)
        print(s, "calibrate" if s in CALIBRATION else "evaluate",
              start.isoformat(), end.isoformat(), "controller V0 V1", *placement(s),
              "order", *(cell(s, k) for k in range(4)))
