"""Exploratory checks on the already inspected 32-run ranking experiment.

Refit the unchanged tree algorithm on (a) the exact three table codes,
(b) the three unbinned quantities and (c) the full feature matrix. Retain
the original test pairs, cutoff rule and comparator. No hyperparameter search.
"""
import argparse
import csv
import io
import json
from pathlib import Path

from evaluate import ROOT, RESERVED, check_cells, historical, predict
import numpy as np
from sklearn.base import clone
from scipy.stats import t


def columns(x, variant):
    if variant == "codes":
        arm, phase, grid = predict.design_codes(x)
        return np.column_stack((arm, phase % 24, grid % 5))
    if variant == "raw":
        return x[:, :3]
    raise ValueError(variant)


def run():
    train = historical()
    models, lo, hi = predict.fit(train)
    tables, _, full = models["pair"]
    x, y = [np.vstack(v) for v in zip(*train.values())]
    target = np.repeat(y[:, 0].astype(int), 2)
    reduced = {}
    for variant in ("codes", "raw"):
        a = columns(x, variant)
        reduced[variant] = clone(full).fit(np.repeat(a, 2, axis=0), target)
    test = predict.read(ROOT, training=False)
    check_cells(test, RESERVED)
    assert set(test).isdisjoint(train)
    root = ROOT / "tables"
    with (root / "alerts.csv").open() as f:
        old = {(int(r["seed"]), r["mode"], r["arm"]): r
               for r in csv.DictReader(f) if r["fit"] == "frozen"}
    assert set(old) == set(test)
    rows = []
    for key, (x, targets) in sorted(test.items()):
        y = targets[:, 0]
        assert y.sum() > 0
        bounded = np.clip(x, lo, hi)
        g = predict.design_codes(x)[2]
        c = columns(x, "codes")
        np.testing.assert_array_equal((24 * c[:, 0] + c[:, 1]) * 5 + c[:, 2], g)
        # Table codes use native bins with terminal buckets. The continuous
        # columns use the same training-range clipping as the frozen model.
        probs = dict(grid=tables[2][g], codes=reduced["codes"].predict_proba(c)[:, 1],
                     raw=reduced["raw"].predict_proba(columns(bounded, "raw"))[:, 1],
                     boost=full.predict_proba(bounded)[:, 1])
        row = dict(seed=key[0], mode=key[1], arm=key[2], pairs=len(x),
                   slots=len(x)//10, events=int(y.sum()))
        for k, p in probs.items():
            score = predict.capture(y, p)
            if k in ("boost", "grid"):
                assert abs(score - float(old[key]["recall_" + k])) < 1e-11
            row[k] = round(score, 12)
        rows.append(row)

    slots = sum(r["slots"] for r in rows)
    assert slots == 4480
    summary = dict(slots=slots, events=sum(r["events"] for r in rows), models={})
    def by_seed(k):
        return np.array([np.mean([r[k] for r in rows if r["seed"] == seed]) for seed in RESERVED])
    for k in ("grid", "codes", "raw", "boost"):
        captured = sum(r["events"] * r[k] for r in rows)
        values = by_seed(k)
        delta = values - by_seed("grid")
        half = t.ppf(.975, 7) * delta.std(ddof=1) / np.sqrt(8)
        summary["models"][k] = dict(recall=round(float(values.mean()), 9),
            expected_captured=round(captured, 6), precision=round(captured / slots, 9),
            gain=round(float(delta.mean()), 9),
            descriptive_interval=[round(float(delta.mean() + sign * half), 9) for sign in (-1, 1)])
    return rows, summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows, summary = run()
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    report = json.dumps(summary, indent=2, allow_nan=False) + "\n"
    for ext, body in (("csv", buf.getvalue()), ("json", report)):
        dst = ROOT / "tables" / ("ablation." + ext)
        if args.write:
            dst.write_bytes(body.encode())
        else:
            assert dst.read_bytes() == body.encode(), dst
    print(report)
