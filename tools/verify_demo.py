"""Read-only regression check of the offline demo data using raw attempt archives."""

import csv
import io
import json
import math
import re
import statistics
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from itertools import accumulate, product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not __debug__:
    raise SystemExit("Run without -O")


def read(path):
    with zipfile.ZipFile(ROOT / path) as zipf:
        assert len(zipf.namelist()) == 1
        with (
            zipf.open(zipf.namelist()[0]) as member,
            io.TextIOWrapper(member, newline="") as data,
        ):
            yield from csv.DictReader(data)


source = (ROOT / "docs/data.js").read_text(encoding="utf-8")
obj = json.loads(
    re.fullmatch(r"\s*window\.PILOT\s*=\s*(\{.*\});\s*", source, re.S).group(1)
)
assert [obj[k] for k in ("startMs", "endMs", "stepMs")] == [1000, 8000, 50]
deadlines = [i / 20 for i in range(20, 161)]
assert len(deadlines) == 141
targets = 4500, 5000
seeds = list(map(str, range(1300, 1304)))
raw = defaultdict(list)
all_tx = set()
for stage, archive in [
    ("main", "pilot/payments.csv.zip"),
    ("diagnostic", "pilot/diagnostic_payments.csv.zip"),
    ("follow", "crossover/tables/attempts.csv.zip"),
]:
    for r in read(archive):
        assert r["txhash"] not in all_tx
        all_tx.add(r["txhash"])
        lag = float(r["observed"]) - float(r["sent"])
        assert lag == float(r["latency"]) > 0 and r["result"] == "0"
        assert int(r["hit"]) == int(lag <= 5)
        rev = int(r.get("reversed", "0"))
        assert rev in [0, 1] and (rev == 0 or stage == "follow")
        key = (stage, int(r["rate"]), r["seed"], int(r["ms"]), rev)
        raw[key].append(
            (
                int(r["index"]),
                r["path"],
                int(r["ledger"]),
                lag,
                float(r["planned"]),
                float(r["sent"]),
            )
        )
assert len(all_tx) == 243000 and len(raw) == 36
expected_pairs = {}
for key, rows in raw.items():
    stage, rate, seed, ms, rev = key
    rows.sort()
    assert [r[0] for r in rows] == list(range(45 * rate))
    assert all(a[-1] < b[-1] for a, b in zip(rows, rows[1:]))
    if stage == "diagnostic" or rate != 190:
        continue
    base = raw[("main", 190, seed, ms, 0)]
    for idx, row in enumerate(rows):
        assert row[1] == base[idx ^ rev][1], (key, idx)
        assert abs(row[4] - rows[0][4] - (base[idx][4] - base[0][4])) < 1e-7, (key, idx)
    first = rows[0][1]
    outcomes = Counter()
    for a, b in zip(rows[::2], rows[1::2]):
        assert {a[1], b[1]} == {"burst", "shuffle"} and a[1] == first
        later = (
            "ties" if a[2] == b[2] else max((a, b), key=lambda r: r[2])[1] + "_later"
        )
        outcomes[later] += 1
    pkey = (stage == "main", seed, ms, rev)
    expected_pairs[pkey] = dict(
        periodic=stage == "main",
        seed=seed,
        ms=ms,
        reverse=rev,
        first=first,
        n=len(rows) // 2,
        burst_later=outcomes["burst_later"],
        shuffle_later=outcomes["shuffle_later"],
        ties=outcomes["ties"],
    )
assert len(expected_pairs) == len(obj["pairs"]) == 24
for p in obj["pairs"]:
    key = (p["periodic"], p["seed"], p["ms"], p["reverse"])
    expected = expected_pairs.pop(key)
    assert expected == p, (key, p, expected)
assert not expected_pairs
print(
    "24 per-run ledger comparisons match all counts, schedule, order, first and reverse labels."
)
curves = {
    (r["cohort"], r["rate"], r["seed"], r["ms"], r["path"]): r for r in obj["rows"]
}
assert len(curves) == len(obj["rows"]) == 168
counts = Counter()
for cohort, rate in [
    ("main", 10),
    ("main", 190),
    ("diagnostic", 190),
    ("original", 190),
    ("reversed", 190),
    ("balanced", 190),
]:
    case_seeds = seeds[:2] if cohort == "diagnostic" else seeds
    stage = cohort if cohort in ("main", "diagnostic") else "follow"
    orders = {"balanced": [0, 1], "reversed": [1]}.get(cohort, [0])
    for seed, ms, path in product(
        ["all"] + case_seeds, targets, ["both", "burst", "shuffle"]
    ):
        key = (cohort, rate, seed, ms, path)
        curve = curves.pop(key)
        values = []
        for sched, rev in product(case_seeds if seed == "all" else [seed], orders):
            values.extend(
                q[3]
                for q in raw[stage, rate, sched, ms, rev]
                if path == "both" or path == q[1]
            )
        assert len(values) == curve["sent"] == curve["success"], key
        assert curve["p50"] == statistics.median(values), key
        assert curve["p95"] == sorted(values)[(95 * len(values) - 1) // 100], key
        # Independently bucket each transaction by the earliest qualifying deadline.
        bins = Counter(bisect_left(deadlines, v) for v in values)
        hits = list(accumulate(bins[i] for i in range(len(deadlines))))
        assert hits == curve["hits"], (
            key,
            next(
                (d, a, b) for d, a, b in zip(deadlines, hits, curve["hits"]) if a != b
            ),
        )
        counts[cohort] += len(hits)
assert not curves
print(
    f"{len(all_tx):,} attempts, {len(raw)} runs, 168 curves and {sum(counts.values()):,} deadlines verified.",
    dict(counts),
)
traces = {
    str(r["seed"]): r
    for r in json.loads((ROOT / "crossover/tables/traces.json").read_text())
}
assert len(obj["traces"]) == len(traces) == 4
for trace in obj["traces"]:
    record = traces.pop(trace["seed"])
    for axis in ["burst_ms", "shuffle_ms"]:
        assert trace[axis] == record[axis][:450]
        assert Counter(trace[axis]) == {20: 360, 120: 90}
assert not traces
print("3,600 demo delay bins match the eight measured 45-second traces.")
