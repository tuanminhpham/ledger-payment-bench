"""Retrospective transfer check. See forecast-plan.txt for the fixed comparison."""

import csv
from collections import defaultdict
from pathlib import Path
import hashlib
import io
import json
from statistics import mean, stdev
import zipfile
import sys

ROOT = Path(__file__).resolve().parent
N = 5700
END_HISTORY = 12 * 190
START_TEST = 18 * 190
METHODS = ("constant", "marginal", "time_bins", "paired")


def read(folder):
    grouped = defaultdict(list)
    with zipfile.ZipFile(folder / "tables" / "attempts.csv.zip") as archive:
        with (
            archive.open("attempts.csv") as binary,
            io.TextIOWrapper(binary, newline="") as src,
        ):
            for r in csv.DictReader(src):
                if r["arm"] not in ("A", "C"):
                    continue
                assert r["result"] == "0"
                hit = float(r["observed"]) - float(r["sent"]) <= 5
                assert hit == bool(int(r["hit"]))
                grouped[int(r["seed"]), r["mode"], r["arm"]].append(
                    (int(r["index"]), r["path"], hit, float(r["sent"]))
                )
    for rows in grouped.values():
        rows.sort()
        assert len(rows) == N and all(j == x[0] for j, x in enumerate(rows))
        assert max(x[3] for x in rows[:END_HISTORY]) + 5 <= min(
            x[3] for x in rows[START_TEST:]
        )
    return grouped


def outcomes(rows):
    for left, right in zip(rows[::2], rows[1::2], strict=True):
        assert left[1] != right[1]
        yield int(left[2]) + int(right[2])


def risk(rows):
    events = list(outcomes(rows))
    return events.count(1) / len(events)


def independent(rows):
    p, q = (mean(t[2] for t in rows if t[1] == label) for label in ("burst", "shuffle"))
    return p * (1 - q) + q * (1 - p)


def inputs(history):
    assert len(history) == END_HISTORY
    return dict(
        constant=0.0,
        marginal=independent(history),
        time_bins=mean(
            independent(history[i : i + 190]) for i in range(0, END_HISTORY, 190)
        ),
        paired=risk(history),
    )


def calibrate(train):
    residual = defaultdict(list)
    for (_, _, arm), rows in train.items():
        truth = risk(rows[START_TEST:])
        for m, v in inputs(rows[:END_HISTORY]).items():
            residual[arm, m].append(truth - v)
    assert set(map(len, residual.values())) == {4}
    return {k: mean(v) for k, v in residual.items()}


def check():
    assert (
        hashlib.sha256((ROOT / "forecast-plan.txt").read_bytes()).hexdigest()
        == (ROOT / "forecast-plan.sha256").read_text().split()[0]
    )
    train = read(ROOT.parent / "rate-test")
    assert len(train) == 8 and set(k[0] for k in train) == set(range(2400, 2404))
    offsets = calibrate(train)
    heldout = read(ROOT)
    assert len(heldout) == 16 and set(k[0] for k in heldout) == set(range(3500, 3504))
    report = []
    for (seed, mode, arm), rows in sorted(heldout.items()):
        history = inputs(rows[:END_HISTORY])
        pred = {
            k: 100 * min(1, max(0, x + offsets[arm, k])) for k, x in history.items()
        }
        value = 100 * risk(rows[START_TEST:])
        counts = list(outcomes(rows))
        record = dict(
            seed=seed,
            mode=mode,
            arm=arm,
            all_both_on_time=counts.count(2),
            all_one_on_time=counts.count(1),
            all_both_late=counts.count(0),
            test_pct=value,
        )
        for key, v in pred.items():
            record[key + "_pct"] = v
            record[key + "_error_pp"] = abs(value - v)
        report.append(record)

    def errors(rows):
        return {m: mean(t[m + "_error_pp"] for t in rows) for m in METHODS}

    deltas = []
    for s in range(3500, 3504):
        est = errors([v for v in report if v["seed"] == s])
        deltas.append(est["paired"] - est["time_bins"])
    half = 3.182446305284263 * stdev(deltas) / 2
    total = dict(
        mean_absolute_errors_pp=errors(report),
        paired_minus_bins_pp=mean(deltas),
        block_differences=deltas,
        ci95_pp=[mean(deltas) - half, mean(deltas) + half],
    )
    for mode in ("contrast", "identical"):
        total[mode] = errors([t for t in report if t["mode"] == mode])
    return report, total


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    report, summary = check()
    text = io.StringIO(newline="")
    w = csv.DictWriter(text, fieldnames=report[0].keys(), lineterminator="\n")
    w.writeheader()
    w.writerows(report)
    for name, data in [
        ("forecast.csv", text.getvalue()),
        ("forecast.json", json.dumps(summary, indent=2, allow_nan=False) + "\n"),
    ]:
        dst = ROOT / "tables" / name
        if "--write" in sys.argv:
            dst.write_bytes(data.encode("utf-8"))
        else:
            assert dst.read_bytes() == data.encode("utf-8"), name
    print(json.dumps(summary, indent=2))
