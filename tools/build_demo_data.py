"""Build deadline curves, paired ledger counts and delay traces using Python 3.10+."""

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
SEEDS = ("1300", "1301", "1302", "1303")
ORDERS = {"0": "original", "1": "reversed"}
HITS = {"both": "on_time", "burst": "burst_hits", "shuffle": "shuffle_hits"}


def read_rows(path):
    if path.with_suffix(".csv.zip").exists():
        with zipfile.ZipFile(path.with_suffix(".csv.zip")) as archive:
            with (
                archive.open(path.name) as raw,
                io.TextIOWrapper(raw, encoding="utf-8", newline="") as source,
            ):
                yield from csv.DictReader(source)
    else:
        with path.open(encoding="utf-8", newline="") as source:
            yield from csv.DictReader(source)


def collect(source, cohort=None):
    """Pool actual observations before computing quantiles. Count all attempts."""
    totals = Counter()
    delays = defaultdict(list)
    for tx in read_rows(source):
        rate, ms = int(tx["rate"]), int(tx["ms"])
        lag = float(tx["latency"]) if tx["result"] == "0" else None
        groups = (cohort,) if cohort else ("balanced", ORDERS[tx["reversed"]])
        for group in groups:
            for seed in ("all", tx["seed"]):
                for path in ("both", tx["path"]):
                    key = group, rate, seed, path, ms
                    totals[key] += 1
                    if lag is not None:
                        delays[key].append(lag)
    return totals, delays


def curve(key, totals, delays):
    cohort, rate, seed, path, ms = key
    sent = totals.pop(key)
    values = sorted(delays.pop(key))
    n = len(values)
    return dict(
        cohort=cohort,
        rate=rate,
        seed=seed,
        path=path,
        ms=ms,
        sent=sent,
        success=n,
        p50=median(values),
        p95=values[math.ceil(0.95 * n) - 1],
        hits=[bisect_right(values, limit / 1000) for limit in GRID],
    )


def build_cohort(folder, cohort):
    prefix = COHORTS[cohort]
    totals, delays = collect(folder / (prefix + "payments.csv"), cohort)

    # Check the visible figures against the archived summary for every selection.
    for ref in read_rows(folder / (prefix + "metrics.csv")):
        rate, seed, path, ms = (
            int(ref["rate"]),
            ref["seed"],
            ref["path"],
            int(ref["ms"]),
        )
        key = cohort, rate, seed, path, ms
        row = curve(key, totals, delays)
        if (
            row["sent"] != int(ref["n"])
            or row["success"] != int(ref["success"])
            or row["hits"][GRID.index(5000)] != int(ref["hits"])
            or row["p50"] != float(ref["median_s"])
            or row["p95"] != float(ref["p95_s"])
        ):
            raise ValueError(f"Summary mismatch for {key}")
        for limit in (4000, 4950, 5050, 6000):
            pct = 100 * row["hits"][GRID.index(limit)] / row["sent"]
            if not math.isclose(pct, float(ref[f"pct_{limit}"]), abs_tol=1e-9):
                raise ValueError(f"Deadline mismatch at {limit} ms for {key}")
        yield row
    if totals:
        raise ValueError(f"Unmatched payment groups in {cohort}")


def build_crossover(folder, rows):
    tables = folder / "tables"
    summary = json.loads((tables / "results.json").read_text(encoding="utf-8"))
    counts = ("n", "burst_later", "shuffle_later", "ties", *HITS.values())
    totals, delays = collect(tables / "attempts.csv")
    pairs = []
    for periodic, source in [
        (True, folder / "baseline_pairs.csv"),
        (False, tables / "pairs.csv"),
    ]:
        for ref in read_rows(source):
            pair = dict(periodic=periodic, seed=ref["seed"], first=ref["first"])
            pair.update({k: int(ref[k]) for k in ("ms", "reverse", *counts)})
            if pair["n"] != pair["burst_later"] + pair["shuffle_later"] + pair["ties"]:
                raise ValueError(f"Ledger counts do not reconcile for {pair}")
            pairs.append(pair)

    # Use the run counts for each schedule and the published totals for pooled curves.
    for cohort in ("balanced", "original", "reversed"):
        selected = [
            p
            for p in pairs
            if not p["periodic"]
            and (cohort == "balanced" or ORDERS[str(p["reverse"])] == cohort)
        ]
        pooled = summary["all" if cohort == "balanced" else cohort]
        for seed in ("all", *SEEDS):
            for ms in (4500, 5000):
                runs = [
                    p
                    for p in selected
                    if p["ms"] == ms and (seed == "all" or p["seed"] == seed)
                ]
                ref = {k: sum(p[k] for p in runs) for k in counts}
                if seed == "all" and any(ref[k] != pooled[str(ms)][k] for k in counts):
                    raise ValueError(
                        f"Run counts disagree with summary for {cohort} {ms}"
                    )
                for path, field in HITS.items():
                    key = cohort, 190, seed, path, ms
                    row = curve(key, totals, delays)
                    expected = ref["n"] * (2 if path == "both" else 1)
                    if (
                        row["sent"] != expected
                        or row["success"] != expected
                        or row["hits"][GRID.index(5000)] != ref[field]
                    ):
                        raise ValueError(f"Crossover mismatch for {key}")
                    rows.append(row)
    if totals:
        raise ValueError("Unmatched crossover payment groups")

    traces = []
    for trace in json.loads((tables / "traces.json").read_text(encoding="utf-8")):
        # Only the first 45 seconds cover the measured workload.
        clipped = {"seed": str(trace["seed"])}
        for field in ("burst_ms", "shuffle_ms"):
            clipped[field] = trace[field][:450]
            if Counter(clipped[field]) != {20: 360, 120: 90}:
                raise ValueError(f"Unexpected delay bins for {trace['seed']} {field}")
        traces.append(clipped)
    if sorted(t["seed"] for t in traces) != list(SEEDS):
        raise ValueError("Expected one trace per schedule")
    for pair in pairs:
        for field in HITS.values():
            del pair[field]
    return pairs, traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=ROOT / "pilot",
        help="Directory with payment tables (CSV or zipped CSV) and summary CSVs",
    )
    parser.add_argument("--crossover", type=Path, default=ROOT / "crossover")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/data.js")
    args = parser.parse_args()
    rows = [row for cohort in COHORTS for row in build_cohort(args.source, cohort)]
    pairs, traces = build_crossover(args.crossover, rows)
    data = dict(
        startMs=GRID[0],
        stepMs=GRID.step,
        endMs=GRID[-1],
        rows=rows,
        pairs=pairs,
        traces=traces,
    )
    encoded = json.dumps(data, separators=(",", ":"), allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(f"window.PILOT = {encoded};\n".encode("utf-8"))
    print(f"Saved {len(rows)} curves to {args.output}")


if __name__ == "__main__":
    main()
