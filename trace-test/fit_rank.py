"""Rebuild all fitted scores from the public historical burst measurement tables."""
from pathlib import Path
from collections import Counter
import csv
import os
import json
import argparse

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from rank import History, MODEL

TABLES = Path(__file__).resolve().parents[1] / "burst-test" / "tables"


def development():
    for seed in range(9100, 9136):
        folder = TABLES / str(seed)
        info = json.loads((folder / "streams.json").read_text())
        with (folder / "pairs.csv").open() as fp:
            rows = csv.reader(fp)
            next(rows)
            for r in map(json.loads, (folder / "network.jsonl").read_text().splitlines()):
                cap = {"A": 1000, "C": 900}[r["arm"]]
                meta = info[r["mode"]]
                hist = History(cap)
                a = np.array([next(rows) for _ in range(meta["count"] // 2)], float)
                frames = r["frames"]
                sizes = Counter(a[:, 1::2].flatten())
                assert [sizes[k] for k in sorted(sizes)] == [n for _, _, n in frames]
                times = dict(zip(sorted(sizes), (t for t, _, _ in frames), strict=True))
                x, y, expiry = [], [], []
                for j, (t1, n1, t2, n2) in enumerate(a):
                    visible = [f for f in frames if f[0] < t2 - .1 and f[1] <= t2]
                    row = hist.add(t1, t2, visible)
                    if j < len(a) // 3:
                        continue
                    assert row is not None
                    x.append(row)
                    y.append((times[n1] - t1 <= 5) != (times[n2] - t2 <= 5))
                    expiry.append(min(times[n1], times[n2]))
                yield (seed, r["mode"], cap, np.array(x), np.array(y, int),
                       a[len(a) // 3:, 2] - meta["start"], np.array(expiry) - meta["start"])
            assert next(rows, None) is None

GRID = np.arange(100, 1501, 20) / 1000


def replay(row, policies, rate=5):
    seed, mode, cap, x, y, sent, expiry = row
    scores = np.array(policies, dtype=float, copy=True)
    total = np.zeros(len(scores))
    columns = np.arange(len(scores))
    for stamp in 10 + np.arange(1, 20 * rate + 1) / rate:
        l, r = np.searchsorted(sent, [stamp - 1, stamp], side="right")
        indices = r - 1 - np.argmax(scores[:, l:r][:, ::-1], axis=1)
        assert np.isfinite(scores[columns, indices]).all()
        total += y[indices] * (expiry[indices] > stamp)
        scores[columns, indices] = -np.inf
    return 100 * total / y.sum()


def tune(rows):
    leads = {}
    for cap in (900, 1000):
        rates = np.mean([replay(r, -abs(r[3][:, 0] - GRID[:, None]))
                         for r in rows if r[2] == cap], axis=0)
        leads[str(cap)] = GRID[np.argmax(rates)].item()
        print("fixed", cap, leads[str(cap)], "recall", rates.max())
    return leads


def fit(rows):
    from sklearn.ensemble import HistGradientBoostingClassifier
    x, y = np.vstack([r[3] for r in rows]), np.hstack([r[4] for r in rows])
    clf = HistGradientBoostingClassifier(max_iter=45, max_leaf_nodes=12, min_samples_leaf=200,
        l2_regularization=2, learning_rate=.1, random_state=0, early_stopping=False)
    clf.fit(x,y)

    def tree(nodes, i=0):
        n = nodes[i]
        if n["is_leaf"]:
            return float(n["value"])
        return [int(n["feature_idx"]), float(n["num_threshold"]), tree(nodes, n["left"]),
                tree(nodes, n["right"])]

    model = dict(trees=[tree(p[0].nodes) for p in clf._predictors],
                 offset=clf._baseline_prediction.item(), leads=tune(rows), pairs=len(y),
                 events=int(y.sum()))
    from rank import probability
    assert np.allclose([probability(row, model) for row in x],
                       clf.predict_proba(x)[:, 1], rtol=1e-12, atol=1e-12)
    return model


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--write", action="store_true")
    rows = list(development())
    assert len(rows) == 108
    model = fit(rows)
    if args.parse_args().write:
        MODEL.write_text(json.dumps(model, separators=(",", ":"), sort_keys=True) + "\n")
    assert model == json.loads(MODEL.read_text())
    print("Reproduced", model["pairs"], "development pairs and", model["events"], "events")
