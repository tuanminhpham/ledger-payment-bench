"""Build the offline deadline curves from the pilot payment logs, using Python 3.10+."""

import argparse
import csv
import json
import io
import zipfile
import math
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
GRID = range(1000, 8001, 50)  # milliseconds, inclusive
COHORTS = {"main": "", "diagnostic": "diagnostic_"}


def read_rows(path):
    if path.name.endswith('payments.csv') and path.with_suffix('.csv.zip').exists():
        with zipfile.ZipFile(path.with_suffix('.csv.zip')) as archive:
            with archive.open(path.name) as raw, io.TextIOWrapper(raw, encoding='utf-8', newline='') as source:
                yield from csv.DictReader(source)
    else:
        with path.open(encoding='utf-8', newline='') as source:
            yield from csv.DictReader(source)


def build_cohort(folder, cohort):
    """Pool payments before computing percentiles. Every attempt counts toward sent."""
    prefix = COHORTS[cohort]
    totals = Counter()
    delays = defaultdict(list)
    for tx in read_rows(folder / (prefix + "payments.csv")):
        rate, ms = int(tx["rate"]), int(tx["ms"])
        lag = float(tx["latency"]) if tx["result"] == "0" else None
        for seed in ("all", tx["seed"]):
            for path in ("both", tx["path"]):
                key = rate, seed, path, ms
                totals[key] += 1
                if lag is not None:
                    delays[key].append(lag)

    # Check the visible figures against the archived summary for every selection.
    for ref in read_rows(folder / (prefix + "metrics.csv")):
        rate, seed, path, ms = int(ref["rate"]), ref["seed"], ref["path"], int(ref["ms"])
        key = rate, seed, path, ms
        sent = totals.pop(key)
        values = sorted(delays.pop(key))
        n = len(values)
        p50 = median(values)
        p95 = values[math.ceil(0.95 * n) - 1]
        hits = [bisect_right(values, ms_limit / 1000) for ms_limit in GRID]
        if (sent != int(ref["n"]) or n != int(ref["success"])
                or hits[GRID.index(5000)] != int(ref["hits"])
                or p50 != float(ref["median_s"]) or p95 != float(ref["p95_s"])):
            raise ValueError(f"Summary mismatch for {cohort} {key}")
        for limit in (4000, 4950, 5050, 6000):
            pct = 100 * hits[GRID.index(limit)] / sent
            if not math.isclose(pct, float(ref[f"pct_{limit}"]), abs_tol=1e-9):
                raise ValueError(f"Deadline mismatch at {limit} ms for {cohort} {key}")
        yield dict(cohort=cohort, rate=rate, seed=seed, path=path, ms=ms,
                   sent=sent, success=n, p50=p50, p95=p95, hits=hits)
    if totals:
        raise ValueError(f"Unmatched payment groups in {cohort}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "pilot",
                        help="Directory with payment tables (CSV or zipped CSV) and summary CSVs")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/data.js")
    args = parser.parse_args()
    rows = [row for cohort in COHORTS for row in build_cohort(args.source, cohort)]
    data = dict(startMs=GRID[0], stepMs=GRID.step, endMs=GRID[-1], rows=rows)
    encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(f"window.PILOT = {encoded};\n".encode("utf-8"))
    print(f"Saved {len(rows)} curves to {args.output}")


if __name__ == "__main__":
    main()
