"""Rebuild the live spending rules from the preceding 48 cross-VM runs only."""
import argparse
import csv
import io
import json
import os
import sys
import zipfile
from pathlib import Path

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from pacing import FILE, INPUTS, margin

PREVIOUS = Path(__file__).resolve().parent.parent / "live-test"
sys.path.insert(0, str(PREVIOUS))
from online import features


def groups(folder, name):
    out = {}
    with zipfile.ZipFile(folder / (name + ".zip")) as z:
        with z.open(name) as f, io.TextIOWrapper(f) as txt:
            rows = csv.DictReader(txt) if name.endswith("csv") else map(json.loads, txt)
            for row in rows:
                out.setdefault((row["mode"], row["arm"]), []).append(row)
    return out


def training():
    for seed in range(6100, 6112):
        path = PREVIOUS / "tables" / str(seed)
        runs = groups(path, "attempts.csv")
        choices = groups(path, "decisions.jsonl")
        assert len(choices) == len(runs) == 4
        for key in sorted(choices):
            a = runs[key]
            cap, rate = int(a[0]["cap"]), int(a[0]["rate"])
            sent = [float(t["sent"]) for t in a]
            x, y = [], []
            for i, c in enumerate(choices[key], 1):
                j = c["index"]
                assert j == 10 * rate + 2 * i - 1
                y.append(int(a[j]["hit"] != a[j - 1]["hit"]))
                history = features(sent[:j + 1], cap, c["frame_t"], c["completed"])
                x.append((*history[:5], *(c["scores"][col] for col in INPUTS.values())))
            assert len(y) == rate * 10 and sum(y)
            yield f"{cap}/{rate}", np.array(x), np.array(y)


def margins(y):
    """Best future label count when carrying b credits, then the net spend advantage.

    Extra credits may expire unused in this recursion. This relaxation leaves
    the optimum unchanged at reachable states for nonnegative rewards.
    """
    v = np.zeros(11, dtype=int)
    z = np.zeros((len(y), 10), dtype=int)
    for i in range(len(y), 0, -1):
        z[i - 1] = y[i - 1] - np.diff(v)
        v[1:] = np.maximum(v[1:], v[:-1] + y[i - 1])
        if i % 10 == 0:
            v[:-1] = v[1:].copy()
    assert (abs(z) <= 1).all()
    return z.ravel()


def pack(model):
    def node(n):
        if n["is_leaf"]:
            return [float(n["value"])]
        return [int(n["feature_idx"]), float(n["num_threshold"]), int(n["left"]), int(n["right"])]
    return {"base": float(model._baseline_prediction[0, 0]),
            "trees": [[node(n) for n in tree[0].nodes] for tree in model._predictors]}


def tree_fit(records, col, target):
    rows = []
    for _, x, _ in records:
        n = len(x)
        ix = np.repeat(np.arange(1, n + 1), 10)
        b = np.tile(np.arange(1, 11), n)
        h = np.repeat(x[:, [0, 1, 2, 3, 4, col]], 10, axis=0)
        rows.append(np.column_stack((h, b, ix % 10, np.minimum(n - ix, 100))))
    x = np.vstack(rows)
    reg = HistGradientBoostingRegressor(max_iter=50, max_leaf_nodes=14,
                                       min_samples_leaf=100, early_stopping=False,
                                       random_state=42).fit(x, target)
    out = pack(reg)
    np.testing.assert_allclose(reg.predict(x[::101]),
                               [margin(r, out) for r in x[::101]], atol=1e-12)
    return out


def simple(runs, control):
    # A calibrated decision rule. Use separate constant and sloping cutoffs.
    params = [(c / 100, s / 1000) for s in ((0,) if control == "rule" else (5, 10, 20, 30, 40, 50))
              for c in range(0, 61)]
    cut, slope = np.array(params).T[:, :, None]
    scores = np.stack([x[:, 5] for _, x, _ in runs], axis=1)
    labels = np.stack([y for _, _, y in runs], axis=1)
    b = np.zeros((len(params), len(runs)), dtype=int)
    hits = np.zeros_like(b)
    n = len(labels)
    for i in range(1, n + 1):
        b += int(i % 10 == 0)
        high = scores[i - 1] >= cut + slope * (5 - b)
        use = (b > 0) & (high | ((b == 10) & (i % 10 == 9)) |
                         (b + n // 10 - i // 10 == n - i + 1))
        hits += use * labels[i - 1]
        b -= use
        assert b.min() >= 0 and b.max() <= 10
    assert b.max() == 0
    return list(params[int(np.mean(hits / labels.sum(axis=0), axis=1).argmax())])


def fit():
    runs = list(training())
    assert len(runs) == 48 and sum(len(y) for _, _, y in runs) == 67200
    out = {ctrl: {k: simple([r for r in runs if r[0] == k], ctrl)
                  for k in sorted({r[0] for r in runs})} for ctrl in ("rule", "slope")}
    target = np.concatenate([margins(y) for _, _, y in runs])
    for col, name in enumerate(INPUTS, 5):
        out[name] = tree_fit(runs, col, target)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    result = fit()
    if opts.write:
        FILE.write_text(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    if result != json.loads(FILE.read_bytes()):
        raise RuntimeError("calibration mismatch")
    print("Matched spending policies from 67,200 historical decisions")
