"""Verify paired payment records across two entry validators and two delay modes.

Within each schedule, subtract A from C in each mode. The interaction is
that change under contrasting traces minus the change under identical
traces. The comparator carries the label "shuffle" in both modes.
Discordance means exactly one payment met its five-second deadline.
All scheduled pairs count. Latency quantiles use successful payments.
A pair lacking two successful results is flagged separately. For the shifted
pairing we keep only opposite-path neighbors and report the excluded count.
"""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import statistics as st
import sys
from typing import NamedTuple
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "rate-test"))
from schedule import CELLS, DURATION, RATE, schedule

sys.path.pop(0)

SEEDS = (3500, 3501, 3502, 3503)
MODES = ("contrast", "identical")
ARMS = ("A", "C")
DESIGN = tuple((mode, arm) for mode in MODES for arm in ARMS)
TABLES = ROOT / "tables"
SIZE = RATE * DURATION
T975_DF3 = 3.182446305284263
METRICS = (
    "split_pct",
    "gap_pp",
    "on_time_pct",
    "planned_pct",
    "median_s",
    "p95_s",
    "p99_dispatch_lag_ms",
    "offset_split_pct",
    "offset_gap_pp",
    "burst_on_time_pct",
    "shuffle_on_time_pct",
    "discordant_pct",
    "planned_discordant_pct",
    "median_planned_separation_ms",
    "median_separation_ms",
    "p95_separation_ms",
    "offset_discordant_pct",
)


class Payment(NamedTuple):
    path: str
    ledger: int | None
    latency: float | None
    dispatch_lag: float
    hit: int
    planned_hit: int
    scheduled: float
    sent: float


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_manifest(path):
    """Check the experiment and shared schedule and node code."""
    for line in path.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        item = (path.parent / name).resolve()
        shared = {ROOT.parent / "rate-test" / "schedule.py"} | {
            ROOT.parent / "crossover" / filename
            for filename in ("network.py", "load.py", "readmeta.py")
        }
        check(
            item.is_relative_to(path.parent.resolve()) or item in shared,
            f"Invalid manifest path {name}",
        )
        check(
            hashlib.sha256(item.read_bytes()).hexdigest() == digest,
            f"Hash mismatch for {name}",
        )


def load_attempts(folder):
    groups = defaultdict(list)
    hashes = set()
    with zipfile.ZipFile(folder / "attempts.csv.zip") as archive:
        check(archive.namelist() == ["attempts.csv"], "Expected a single attempts.csv")
        with (
            archive.open("attempts.csv") as stream,
            io.TextIOWrapper(stream, encoding="utf-8", newline="") as file,
        ):
            for row in csv.DictReader(file):
                key = int(row["seed"]), row["mode"], row["arm"]
                check(key[0] in SEEDS and key[1:] in DESIGN, f"Unknown run {key}")
                tx = row["txhash"]
                check(
                    re.fullmatch("[0-9a-f]{64}", tx) and tx not in hashes,
                    f"Invalid or duplicate transaction hash in {key}",
                )
                hashes.add(tx)
                groups[key].append(row)
    return groups


def validate_run(seed, mode, arm, rows, diag):
    """Reconstruct path, dispatch slot, and relative planned time for every index."""
    ms, cap = CELLS[arm]
    tag = f"{seed}_{mode}_{arm}"
    check(len(rows) == SIZE, f"{tag}: expected {SIZE} attempts")
    burst, shuffle, slots, times, phase = schedule(seed)
    check(
        Counter(burst[:300]) == Counter(shuffle[:300]) == {0.02: 240, 0.12: 60},
        f"{tag}: wrong assigned delay histogram",
    )
    check(
        Counter(slots[::2]) == {0: SIZE // 4, 1: SIZE // 4},
        f"{tag}: unbalanced first send",
    )
    rows.sort(key=lambda r: int(r["index"]))
    start = float(rows[0]["planned"]) - times[0]
    previous = -math.inf
    ledger_times = {}
    batch = Counter()
    payments = []
    for i, row in enumerate(rows):
        where = f"{tag} index {i}"
        check(int(row["index"]) == i, f"{where}: missing or duplicate index")
        check(
            (int(row["rate"]), int(row["ms"]), int(row["cap"]), row["mode"])
            == (RATE, ms, cap, mode),
            f"{where}: incorrect settings",
        )
        path = "burst" if slots[i] == seed % 2 else "shuffle"
        check(
            int(row["node"]) == slots[i] + 4 and row["path"] == path,
            f"{where}: path or slot mismatch",
        )
        planned, sent = float(row["planned"]), float(row["sent"])
        check(
            abs(planned - start - times[i]) < 1e-7
            and math.isfinite(sent)
            and sent > previous
            and sent >= planned - 1e-7,
            f"{where}: bad dispatch time",
        )
        previous = sent
        check(row["status"], f"{where}: no submission status")
        ledger = latency = None
        hit = planned_hit = 0
        if row["ledger"]:
            ledger, observed = int(row["ledger"]), float(row["observed"])
            check(
                ledger > 0 and math.isfinite(observed) and observed > sent,
                f"{where}: invalid ledger or observation time",
            )
            check(
                ledger_times.setdefault(ledger, observed) == observed,
                f"{where}: inconsistent frame receipt",
            )
            batch[ledger] += 1
            check(batch[ledger] <= cap, f"{where}: ledger cap exceeded")
            if int(row["result"]) == 0:
                latency = observed - sent
                check(
                    row["status"] == "PENDING" and float(row["latency"]) == latency,
                    f"{where}: successful result disagrees with submission or timing",
                )
                hit = int(latency <= 5)
                planned_hit = int(observed - planned <= 5)
        else:
            check(not row["result"] and not row["observed"], f"{where}: orphan result")
        check(int(row["hit"]) == hit, f"{where}: incorrect deadline flag")
        payments.append(
            Payment(
                path, ledger, latency, sent - planned, hit, planned_hit, times[i], sent
            )
        )
    observations = [ledger_times[k] for k in sorted(ledger_times)]
    check(
        all(a < b for a, b in zip(observations, observations[1:])),
        f"{tag}: receipt times out of order",
    )
    check(
        (diag["mode"], int(diag["ms"]), int(diag["cap"]), int(diag["attempts"]))
        == (mode, ms, cap, SIZE),
        f"{tag}: incorrect run metadata",
    )
    check(
        int(diag["periods"]) > 0 and float(diag["close_median_ms"]) > 0,
        f"{tag}: missing interval measurements",
    )
    if "rate" in diag:
        check(int(diag["rate"]) == RATE, f"{tag}: wrong planned rate")
    if "pending" in diag:
        check(
            int(diag["pending"]) == sum(r["status"] == "PENDING" for r in rows),
            f"{tag}: incorrect submission count",
        )
    if "max_dispatch_lag_ms" in diag:
        maximum = 1000 * max(p.dispatch_lag for p in payments)
        check(
            abs(float(diag["max_dispatch_lag_ms"]) - maximum) < 1e-5,
            f"{tag}: maximum dispatch lag mismatch",
        )
    if "phase" in diag:
        check(abs(float(diag["phase"]) - phase) < 1e-7, f"{tag}: phase mismatch")
    return payments


def nearest(values, percent):
    if not values:
        return None
    return sorted(values)[(percent * len(values) - 1) // 100]


def classify(runs, offset):
    totals = Counter()
    planned_separations, actual_separations = [], []
    for run in runs:
        for a, b in zip(run[offset::2], run[1 + offset :: 2]):
            if a.path == b.path:
                check(offset == 1, "Same path in primary pair")
                totals["same_path"] += 1
                continue
            totals["n"] += 1
            totals["discordant"] += a.hit != b.hit
            totals["planned_discordant"] += a.planned_hit != b.planned_hit
            planned_separations.append(1000 * (b.scheduled - a.scheduled))
            actual_separations.append(1000 * (b.sent - a.sent))
            if a.latency is None or b.latency is None:
                totals["incomplete"] += 1
            elif a.ledger == b.ledger:
                totals["ties"] += 1
            else:
                later = a if a.ledger > b.ledger else b
                totals[later.path + "_later"] += 1
    n = totals["n"]
    count = totals["burst_later"] + totals["shuffle_later"]
    check(
        n > 0 and n == count + totals["ties"] + totals["incomplete"],
        "Pair counts do not reconcile",
    )
    check(
        n + totals["same_path"] == len(runs) * (SIZE // 2 - offset),
        "Pair denominator mismatch",
    )
    return dict(
        n=n,
        discordant=totals["discordant"],
        discordant_pct=100 * totals["discordant"] / n,
        planned_discordant=totals["planned_discordant"],
        planned_discordant_pct=100 * totals["planned_discordant"] / n,
        median_planned_separation_ms=st.median(planned_separations),
        median_separation_ms=st.median(actual_separations),
        p95_separation_ms=nearest(actual_separations, 95),
        burst_later=totals["burst_later"],
        shuffle_later=totals["shuffle_later"],
        ties=totals["ties"],
        incomplete=totals["incomplete"],
        split=count,
        same_path=totals["same_path"],
        split_pct=100 * count / n,
        gap_pp=100 * (totals["burst_later"] - totals["shuffle_later"]) / n,
    )


def summarize(seed, mode, arm, runs):
    """Pool measurements for an arm, never pairing across run boundaries."""
    ms, cap = CELLS[arm]
    rows = [r for run in runs for r in run]
    n = len(rows)
    durations = [r.latency for r in rows if r.latency is not None]
    included = sum(r.ledger is not None for r in rows)
    hits, planned_hits = sum(r.hit for r in rows), sum(r.planned_hit for r in rows)
    result = dict(
        seed=seed,
        arm=arm,
        mode=mode,
        ms=ms,
        cap=cap,
        attempts=n,
        included=included,
        success=len(durations),
        failed=included - len(durations),
        missing=n - included,
        on_time=hits,
        planned_hits=planned_hits,
        on_time_pct=100 * hits / n,
        planned_pct=100 * planned_hits / n,
        median_s=st.median(durations) if durations else None,
        p95_s=nearest(durations, 95),
        p99_dispatch_lag_ms=1000 * nearest([r.dispatch_lag for r in rows], 99),
    )
    for path in ("burst", "shuffle"):
        selected = [r for r in rows if r.path == path]
        check(len(selected) == n // 2, "Unbalanced path counts")
        result[path + "_hits"] = sum(r.hit for r in selected)
        result[path + "_on_time_pct"] = 100 * result[path + "_hits"] / len(selected)
    result.update(classify(runs, 0))
    result.update({"offset_" + k: v for k, v in classify(runs, 1).items()})
    return result


def check_audits(file, payments, runs):
    """Cross-check exported raw-frame audit counts, without requiring a live node."""
    indexed = {f"trials/{s}_{m}_{a}": (s, m, a) for s, m, a in payments}
    for line in file.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        check(entry["run"] in indexed, f"Unexpected or repeated audit {entry['run']}")
        key = indexed.pop(entry["run"])
        run = runs[key]
        expected = dict(
            sent=SIZE,
            included=run["included"],
            successful=run["success"],
            failed=run["failed"],
            missing=run["missing"],
            duplicates=0,
            unique_sources=run["included"],
            payment_stroops=10000,
            fee_stroops=100,
        )
        for path in ("burst", "shuffle"):
            expected[path + "_attempted"] = SIZE // 2
            expected[path + "_successful"] = sum(
                p.path == path and p.latency is not None for p in payments[key]
            )
            expected[path + "_within_5"] = run[path + "_hits"]
        for field, value in expected.items():
            check(entry[field] == value, f"{key}: XDR mismatch on {field}")
    check(not indexed, f"Missing XDR audits {list(indexed)}")


def paired(runs, seeds, comparison, metric):
    """Pair schedules before estimating variability, including for the interaction."""
    deltas = []
    for seed in seeds:
        changes = {}
        for mode in MODES:
            a = runs[seed, mode, "A"][metric]
            c = runs[seed, mode, "C"][metric]
            changes[mode] = c - a if a is not None and c is not None else None
        if comparison == "interaction":
            value = (
                None
                if None in changes.values()
                else changes["contrast"] - changes["identical"]
            )
        else:
            value = changes[comparison]
        deltas.append(value)
    if None in deltas:
        return dict(mean=None, ci=[], deltas=deltas)
    mean = st.mean(deltas)
    ci = []
    if len(deltas) == 4:
        width = T975_DF3 * st.stdev(deltas) / 2
        ci = [mean - width, mean + width]
    return dict(mean=mean, ci=ci, deltas=deltas)


def analyze(folder=TABLES, partial=False):
    """Read archived observations. Partial mode considers complete four-run blocks only."""
    folder = Path(folder)
    groups = load_attempts(folder)
    with (folder / "runs.csv").open(encoding="utf-8", newline="") as stream:
        diagnostics = {}
        for row in csv.DictReader(stream):
            key = int(row["seed"]), row["mode"], row["arm"]
            check(key not in diagnostics, f"Repeated run {key}")
            diagnostics[key] = row
    seeds = [
        seed
        for seed in SEEDS
        if all(
            (seed, mode, arm) in diagnostics
            and len(groups.get((seed, mode, arm), [])) == SIZE
            for mode, arm in DESIGN
        )
    ]
    check(seeds, "No complete four-run block")
    if not partial:
        check(
            tuple(seeds) == SEEDS and set(groups) == set(diagnostics),
            "Expected all four schedules and matching diagnostics",
        )
    payments, runs = {}, {}
    for seed in seeds:
        for mode, arm in DESIGN:
            key = seed, mode, arm
            diag = diagnostics[key]
            run = payments[key] = validate_run(seed, mode, arm, groups.pop(key), diag)
            result = runs[key] = summarize(seed, mode, arm, [run])
            for field in ("success", "included", "failed", "missing"):
                if field in diag:
                    check(
                        int(diag[field]) == result[field], f"{key}: wrong {field} count"
                    )
            check(
                abs(float(diag["p99_dispatch_lag_ms"]) - result["p99_dispatch_lag_ms"])
                < 1e-5,
                f"{key}: dispatch lag mismatch",
            )
    audits = folder / "verified.jsonl"
    if not partial and audits.exists():
        check_audits(audits, payments, runs)
    arms = {
        f"{mode}_{arm}": summarize(
            "all", mode, arm, [payments[s, mode, arm] for s in seeds]
        )
        for mode, arm in DESIGN
    }
    contrasts = {
        name: {field: paired(runs, seeds, name, field) for field in METRICS}
        for name in (*MODES, "interaction")
    }
    return dict(seeds=seeds, runs=list(runs.values()), arms=arms, contrasts=contrasts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help="Rebuild tables/results.json and summary.csv",
    )
    mode.add_argument(
        "--partial",
        action="store_true",
        help="Print complete blocks without XDR checks",
    )
    args = parser.parse_args()
    if (ROOT / "frozen.txt").exists():
        verify_manifest(ROOT / "frozen.txt")
    if not (args.write or args.partial) and (ROOT / "SHA256SUMS").exists():
        verify_manifest(ROOT / "SHA256SUMS")
    result = analyze(partial=args.partial)
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.partial:
        print(rendered, end="")
        return
    csvout = io.StringIO(newline="")
    writer = csv.DictWriter(
        csvout, fieldnames=list(result["runs"][0]), lineterminator="\n"
    )
    writer.writeheader()
    writer.writerows(result["runs"])
    for name, content in (
        ("results.json", rendered),
        ("summary.csv", csvout.getvalue()),
    ):
        path = TABLES / name
        if args.write:
            path.write_bytes(content.encode("utf-8"))
        else:
            check(
                path.read_bytes() == content.encode("utf-8"),
                f"{name} does not match attempts",
            )
    print("16 runs, 91,200 attempts, 4 matched schedules.")
    if (TABLES / "verified.jsonl").exists():
        print("All XDR audit counts match.")
    else:
        print("No verified.jsonl supplied. XDR counts were not checked.")
    for name, metrics in result["contrasts"].items():
        split = metrics["split_pct"]
        print(
            f"{name} split change {split['mean']:+.3f} pp "
            f"(descriptive 95% t interval {split['ci'][0]:+.3f} to {split['ci'][1]:+.3f} pp)"
        )
    missing = sum(r["incomplete"] for r in result["runs"])
    print(f"Pairs without two successful payments: {missing}")


if __name__ == "__main__":
    main()
