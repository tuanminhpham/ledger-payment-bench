"""Secondary forecast of the last 12 seconds. See aggregate-plan.md."""

import argparse
import csv
import io
import json
import os
import zipfile
from collections import defaultdict
from pathlib import Path

for var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[var] = "1"

import numpy as np
from scipy.stats import t
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
REFERENCES = ("mean", "paired", "ridge")
METHODS = (*REFERENCES, "trees")


def read(folder, *, historical):
    data = defaultdict(list)
    with zipfile.ZipFile(folder / "tables" / "attempts.csv.zip") as archive:
        with archive.open("attempts.csv") as src:
            for row in csv.DictReader(io.TextIOWrapper(src, encoding="utf8")):
                arm, mode, seed = row["arm"], row["mode"], int(row["seed"])
                if historical and arm == "B":
                    continue
                rate = 190 if historical else {"steady": 100, "surge": 180}[mode]
                assert int(row["rate"]) == rate
                assert int(row["ms"]) == {"A": 5000, "C": 4500}[arm]
                sent = float(row["sent"])
                obs = float(row["observed"] or "inf")
                assert sent <= obs
                timely = row["result"] == "0" and obs - sent <= 5
                assert int(row["hit"]) == int(timely)
                # Never expose the eventually observed time of a late outcome.
                data[seed, mode, arm].append((
                    int(row["index"]), row["path"], int(timely),
                    sent, obs if timely else None,
                ))
    runs = {}
    for key, rows in sorted(data.items()):
        rows.sort()
        rate = 190 if historical else {"steady": 100, "surge": 180}[key[1]]
        assert len(rows) == 30 * rate and all(r[0] == i for i, r in enumerate(rows))
        assert all(a[3] < b[3] for a, b in zip(rows, rows[1:]))
        prefix, suffix = rows[:12 * rate], rows[18 * rate:]
        margin = suffix[0][3] - prefix[-1][3] - 5
        assert margin > 0 and len(prefix) == len(suffix)
        runs[key] = prefix, suffix, margin
    return runs


def events(rows):
    return np.array([int(a[2] != b[2]) for a, b in zip(rows[::2], rows[1::2], strict=True)])


def features(prefix, arm):
    period = {"A": 5., "C": 4.5}[arm]
    assert all(a[1] != b[1] for a, b in zip(prefix[::2], prefix[1::2], strict=True))
    timely = np.array([r[2] for r in prefix])
    codes = events(prefix)
    first, last = np.split(codes, 2)
    paths = sorted({r[1] for r in prefix})
    assert len(paths) == 2
    rates = [np.mean([r[2] for r in prefix if r[1] == p]) for p in paths]
    arrivals = [r[4] for r in prefix if r[2]]
    first_delay = (min(arrivals) - prefix[0][3]) / period if arrivals else 0.
    return [period, codes.mean(), timely.mean(), abs(rates[0] - rates[1]),
            last.mean() - first.mean(), first_delay]


def inputs(runs):
    return np.array([features(prefix, key[2]) for key, (prefix, _, _) in runs.items()])


def labels(runs):
    return np.array([events(suffix).mean() for _, suffix, _ in runs.values()])


def fit(train):
    x, y = inputs(train), labels(train)
    by_arm = {}
    for arm in ("A", "C"):
        match = np.array([k[2] == arm for k in train])
        by_arm[arm] = y[match].mean(), (y[match] - x[match, 1]).mean()
    scaler = StandardScaler()
    z = scaler.fit_transform(x)
    ridge = Ridge(alpha=24., solver="svd").fit(z, y)
    trees = ExtraTreesRegressor(
        n_estimators=128, max_depth=3, min_samples_leaf=3, max_features=1.,
        bootstrap=False, random_state=419, n_jobs=1,
    ).fit(z, y)
    return by_arm, scaler, ridge, trees


def forecasts(models, runs):
    by_arm, scaler, ridge, trees = models
    x = inputs(runs)
    z = scaler.transform(x)
    corrections = np.array([by_arm[k[2]] for k in runs])
    out = np.column_stack((corrections[:, 0], x[:, 1] + corrections[:, 1],
                           ridge.predict(z), trees.predict(z)))
    return np.clip(out, 0., 1.)


def evaluate(models, runs):
    predicted = forecasts(models, runs)
    # Check that the entire set of predictions survives removing test labels.
    censored = {k: (prefix, None, None) for k, (prefix, _, _) in runs.items()}
    np.testing.assert_array_equal(predicted, forecasts(models, censored))
    observed = labels(runs)
    report = []
    for k, actual, preds in zip(runs, observed, predicted, strict=True):
        seed, mode, arm = k
        prefix, suffix, margin = runs[k]
        row = dict(seed=seed, mode=mode, arm=arm, pairs_per_window=len(suffix)//2,
                   guard_margin_s=margin, prefix_pct=100*events(prefix).mean(),
                   actual_pct=100*actual)
        for method, p in zip(METHODS, preds, strict=True):
            row[method + "_pct"] = 100*p
            row[method + "_error_pp"] = 100*abs(actual - p)
        report.append({k: round(float(v), 10) if isinstance(v, float) else v
                       for k, v in row.items()})
    return report


def interval(values):
    center = float(np.mean(values))
    ci = None
    n = len(values)
    if n > 1:
        h = t.ppf(.975, n-1)*np.std(values, ddof=1)/np.sqrt(n)
        ci = [float(center-h), float(center+h)]
    return dict(mean=center, ci=ci, deltas=[float(v) for v in values])


def summarize(rows):
    summary = {}
    covered = 0
    for env, seeds in (("local", range(4600, 4608)), ("ci", range(5100, 5104))):
        group = [r for r in rows if r["seed"] in seeds]
        if not group:
            continue
        ids = sorted({r["seed"] for r in group})
        modes = ("steady", "surge")
        assert {(r["seed"], r["mode"], r["arm"]) for r in group} == {
            (s, m, a) for s in ids for m in modes for a in "AC"
        }
        assert len(group) == 4 * len(ids)
        covered += len(group)
        summary[env] = {}
        for mode in ("all", *modes):
            subset = [r for r in group if mode in ("all", r["mode"])]
            errs = {m: np.array([
                np.mean([r[m + "_error_pp"] for r in subset if r["seed"] == s])
                for s in ids
            ]) for m in METHODS}
            mae = {m: float(errs[m].mean()) for m in METHODS}
            summary[env][mode] = dict(
                seeds=ids, runs=len(subset), mae_pp=mae,
                mae_ci_pp={m: interval(errs[m])["ci"] for m in METHODS},
                best_reference=min(REFERENCES, key=mae.get),
                improvements_pp={m: interval(errs[m] - errs["trees"]) for m in REFERENCES},
                paired_minus_mean_pp=interval(errs["paired"] - errs["mean"]),
            )
    assert covered == len(rows) > 0
    return summary


def check_old_target(train):
    """Recover each old holdout rate and both original 8-run calibrations."""
    old = {k: v for k, v in train.items() if k[0] < 3000}
    held = {k: v for k, v in train.items() if k[0] >= 3000}
    assert len(old) == 8 and len(held) == 16
    historical = evaluate(fit(old), held)
    with (ROOT.parent / "ingress-test/tables/forecast.csv").open(newline="") as f:
        expected = {(int(r["seed"]), r["mode"], r["arm"]): r for r in csv.DictReader(f)}
    assert set(expected) == set(held)
    for row in historical:
        ref = expected[row["seed"], row["mode"], row["arm"]]
        for name, source in (("actual_pct", "test_pct"), ("mean_pct", "constant_pct"),
                             ("paired_pct", "paired_pct")):
            assert abs(row[name] - float(ref[source])) < 1e-8


def main():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--write", action="store_true")
    action.add_argument("--check-training", action="store_true")
    args = parser.parse_args()
    train = (read(ROOT.parent / "rate-test", historical=True)
             | read(ROOT.parent / "ingress-test", historical=True))
    assert len(train) == 24 and set(k[0] for k in train) == set(range(2400, 2404)) | set(range(3500, 3504))
    check_old_target(train)
    models = fit(train)
    print("Recovered all 16 historical targets and mean and paired predictions.")
    if args.check_training:
        print("Fitted using 24 historical runs. No test archive opened.")
        return
    runs = read(ROOT, historical=False)
    assert set(train).isdisjoint(runs)
    rows = evaluate(models, runs)
    summary = summarize(rows)
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, contents in (
        ("aggregate.csv", text.getvalue()),
        ("aggregate.json", json.dumps(summary, indent=2, allow_nan=False) + "\n"),
    ):
        path = ROOT / "tables" / name
        if args.write:
            path.write_bytes(contents.encode())
        else:
            assert path.read_bytes() == contents.encode(), name
    for env, details in summary.items():
        print(env, details["all"]["mae_pp"])


if __name__ == "__main__":
    main()
