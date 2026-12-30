"""Frozen offline forecast comparison. See model-plan.md for the protocol."""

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
from scipy.stats import t as student_t
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
ENDPOINTS = ("pair", "payment")
MODELS = ("mean", "phase", "grid", "logit", "boost")
GUARD = 0.1


def features(sent, arrivals, cap):
    """Rows at dispatch of the second member, excluding any late-arriving inputs.

    arrivals contains one timestamp per receipt. Ties denote one observer frame.
    This feature builder receives no mapping from payments to their outcomes.
    """
    now = sent[1::2]
    interval = cap / 200
    frames, counts = np.unique(arrivals, return_counts=True)
    k = np.searchsorted(frames, now - GUARD, side="left")
    # With no observed frame, use the first send as a provisional origin.
    last = np.r_[sent[0], frames][k]
    completed = np.r_[0, counts.cumsum()][k]
    age = now - last
    phase = age / interval
    pressure = (np.arange(2, len(sent) + 1, 2) - completed) / cap
    carried = (np.searchsorted(sent, last, side="right") - completed) / cap
    # Realized traffic changes the meaning of an outstanding count.
    rate = (np.arange(2, len(sent) + 1, 2) - np.searchsorted(sent, now - 1)) / 200
    history = np.arange(2, len(sent) + 1, 2) - np.searchsorted(sent, now - interval)
    normalized = pressure * cap / np.maximum(history, 1)
    slack = age + 5 - 2 * interval
    gap = np.minimum(now - sent[::2], .05)
    # Include nonlinear phase terms for the regularized linear comparator.
    theta = 2 * np.pi * phase
    return np.column_stack((
        np.full(len(now), interval), phase, pressure, carried, rate, gap,
        age, slack, normalized, phase * carried, age - interval,
        np.cos(theta), np.sin(theta), np.cos(2 * theta), np.sin(2 * theta),
    ))


def extract(rows, cap, rate):
    rows.sort()
    assert len(rows) == 30 * rate and all(r[0] == i for i, r in enumerate(rows))
    sent, arrived, hit = np.asarray(rows).T[1:]
    assert np.all(np.diff(sent) > 0)
    # The position of a send, never its final treatment, determines inclusion.
    arrived = np.sort(arrived[np.isfinite(arrived)])
    x = features(sent, arrived, cap)
    start = 5 * rate  # ten planned seconds, two sends per pair
    # Prefix checks remove later sends and withhold even recently received frames.
    for i in np.linspace(start, len(x) - 1, 7, dtype=int):
        prefix = sent[:2 * i + 2]
        available = arrived[arrived < prefix[-1] - GUARD]
        np.testing.assert_array_equal(features(prefix, available, cap)[-1], x[i])
    misses = 1 - hit.reshape(-1, 2)
    y = np.column_stack((misses.sum(1) == 1, misses.mean(1)))
    return x[start:], y[start:]


def read(folder, training):
    groups = defaultdict(list)
    with zipfile.ZipFile(folder / "tables" / "attempts.csv.zip") as z:
        with z.open("attempts.csv") as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding="utf8")):
                if training and r["arm"] == "B":
                    continue
                seed, mode, arm = int(r["seed"]), r["mode"], r["arm"]
                assert arm in ("A", "C")
                cap = 1000 if arm == "A" else 900
                rate = 190 if training else {"steady": 100, "surge": 180}[mode]
                assert (int(r["cap"]), int(r["rate"]), int(r["ms"])) == (cap, rate, cap * 5)
                sent, observed = float(r["sent"]), float(r["observed"] or "nan")
                assert np.isnan(observed) or observed >= sent
                timely = r["result"] == "0" and observed <= sent + 5
                assert int(r["hit"]) == int(timely)
                groups[seed, mode, arm].append((int(r["index"]), sent, observed, int(timely)))
    data = {}
    for key, rows in sorted(groups.items()):
        seed, mode, arm = key
        cap = 1000 if arm == "A" else 900
        rate = 190 if training else {"steady": 100, "surge": 180}[mode]
        data[key] = extract(rows, cap, rate)
    return data


def design_codes(x):
    arm = (x[:, 0] < 5).astype(int)
    phase = 24 * arm + np.clip(np.floor(20 * x[:, 1]), 0, 23).astype(int)
    grid = 5 * phase + np.digitize(x[:, 2], [.75, .9, 1., 1.1])
    return (arm, phase, grid)


def references(x, y):
    tables = []
    for keys, n in zip(design_codes(x), (2, 48, 240)):
        total = np.bincount(keys, weights=y, minlength=n)
        size = np.bincount(keys, minlength=n)
        if not tables:
            assert size.min() > 0
            table = total / size
        else:
            prior = np.repeat(tables[-1], n // len(tables[-1]))
            table = (total + 50 * prior) / (size + 50)
        tables.append(table)
    return tables


def fit(data):
    x, targets = [np.vstack(r) for r in zip(*data.values())]
    fitted = {}
    for i, endpoint in enumerate(ENDPOINTS):
        y = targets[:, i]
        # For a uniformly selected member of a pair, 0.5 is one success and
        # one miss. Each pair contributes two equally weighted binary outcomes.
        xx = np.repeat(x, 2, axis=0)
        yy = np.column_stack((y > 0, y == 1)).ravel().astype(int)
        linear = make_pipeline(StandardScaler(), LogisticRegression(C=.01, max_iter=1000))
        boosted = HistGradientBoostingClassifier(
            loss="log_loss", learning_rate=.06, max_iter=50, max_leaf_nodes=4,
            min_samples_leaf=500, l2_regularization=8, max_bins=128,
            early_stopping=False, random_state=419,
        )
        fitted[endpoint] = (references(x, y), linear.fit(xx, yy), boosted.fit(xx, yy))
    return fitted, x.min(0), x.max(0)


def capture(y, p):
    """Expected recall if a tied group shares the remaining review slots."""
    if y.sum() == 0:
        return None
    slots, remainder = divmod(len(y), 10)
    assert slots and not remainder
    cutoff = np.partition(p, -slots)[-slots]
    above, tied = p > cutoff, p == cutoff
    fraction = (slots - above.sum()) / tied.sum()
    return float((y[above].sum() + fraction * y[tied].sum()) / y.sum())


def score(training, data):
    fitted, low, high = training
    result = []
    for (seed, mode, arm), (x, targets) in sorted(data.items()):
        r = dict(seed=seed, mode=mode, arm=arm, scored=len(x))
        recall = {}
        for i, name in enumerate(ENDPOINTS):
            y = targets[:, i]
            tables, linear, boosted = fitted[name]
            predictions = [a[b] for a, b in zip(tables, design_codes(x))]
            # Avoid extrapolation of linear odds outside the training range.
            bounded = np.clip(x, low, high)
            predictions.extend(m.predict_proba(bounded)[:, 1] for m in (linear, boosted))
            for label, p in zip(MODELS, predictions, strict=True):
                # Average the two binary Brier losses, not the squared error
                # against the fractional target. The distinction matters at y=.5.
                loss = y * (1 - p) ** 2 + (1 - y) * p ** 2
                r[name + "_" + label] = float(loss.mean())
                if name == "pair":
                    recall["recall_" + label] = capture(y, p)
        r.update(recall)
        result.append(r)
    return result


def summarize(rows):
    summary = {}
    for location, seeds in (("local", range(4600, 4608)), ("ci", range(5100, 5104))):
        runs = [r for r in rows if r["seed"] in seeds]
        if not runs:
            continue
        modes = ("steady", "surge")
        ids = sorted({r["seed"] for r in runs})
        assert {(r["seed"], r["mode"], r["arm"]) for r in runs} == {
            (s, m, a) for s in ids for m in modes for a in ("A", "C")
        }
        assert len(runs) == 4 * len(ids)
        summary[location] = groups = {}
        for mode in ("all", *modes):
            subset = [r for r in runs if mode in ("all", r["mode"])]
            groups[mode] = block = {"seeds": ids}
            for endpoint in (*ENDPOINTS, "recall"):
                ranking = endpoint == "recall"
                eligible = [r for r in subset if r[endpoint + "_mean"] is not None]
                active = sorted({r["seed"] for r in eligible})
                if not active:
                    block[endpoint] = None
                    continue
                values = {
                    model: np.array([
                        np.mean([r[endpoint + "_" + model] for r in eligible if r["seed"] == seed])
                        for seed in active
                    ]) for model in MODELS
                }
                means = {k: float(x.mean()) for k, x in values.items()}
                best = (max if ranking else min)(MODELS[:-1], key=means.get)
                deltas = {}
                for ref in MODELS[:-1]:
                    diff = (values[ref] - values["boost"]) * (-1 if ranking else 1)
                    avg = float(diff.mean())
                    ci = None
                    if len(active) > 1:
                        h = student_t.ppf(.975, len(active)-1) * diff.std(ddof=1) / np.sqrt(len(active))
                        ci = [float(avg-h), float(avg+h)]
                    deltas[ref] = dict(mean=avg, ci=ci, deltas=diff.tolist())
                skill = 100 * (1 - means["boost"] / means[best]) if means[best] else None
                if ranking and skill is not None:
                    skill = -skill
                block[endpoint] = dict(
                    scores=means, best_reference=best, skill_pct=skill, improvements=deltas,
                    seeds=active, runs=len(eligible)
                )
    assert sum(4 * len(group["all"]["seeds"]) for group in summary.values()) == len(rows) > 0
    return summary


def main():
    if not __debug__:
        raise SystemExit("Checks require assertions enabled.")
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--check-training", action="store_true", help="Use only the two old series")
    action.add_argument("--write", action="store_true", help="Generate score files")
    args = cli.parse_args()
    y_check = np.r_[1., np.zeros(9)]
    assert capture(y_check, np.ones(10)) == .1
    assert capture(y_check, y_check) == 1
    assert capture(y_check, -y_check) == 0
    assert capture(np.zeros(10), y_check) is None
    first = read(ROOT.parent / "rate-test", True)
    second = read(ROOT.parent / "ingress-test", True)
    assert set(first) == {(seed, "contrast", a) for seed in range(2400, 2404) for a in "AC"}
    assert set(second) == {(seed, m, a) for seed in range(3500, 3504)
                           for m in ("contrast", "identical") for a in "AC"}
    train = first | second
    assert sum(len(x) for x, _ in train.values()) == 45600
    fitted = fit(train)
    print("Trained on 24 historical runs, 45,600 pairs after warmup.")
    if args.check_training:
        validation = score(fitted, first)
        assert len(validation) == 8
        assert all(row["recall_mean"] == .1 or np.isclose(row["recall_mean"], .1)
                   for row in validation)
        print("Training checks passed. No test archive opened.")
        return
    test = read(ROOT, False)
    assert set(train).isdisjoint(test)
    records = score(fitted, test)
    for r in records:
        for k in set(r) - {"seed", "mode", "arm", "scored"}:
            if r[k] is not None:
                r[k] = round(r[k], 12)
    summary = summarize(records)
    buf = io.StringIO(newline="")
    csvout = csv.DictWriter(buf, fieldnames=list(records[0]), lineterminator="\n")
    csvout.writeheader()
    csvout.writerows(records)
    for name, contents in (
        ("scores.csv", buf.getvalue()),
        ("scores.json", json.dumps(summary, allow_nan=False, indent=2) + "\n"),
    ):
        dst = ROOT / "tables" / name
        if args.write:
            dst.write_bytes(contents.encode())
        else:
            assert dst.read_bytes() == contents.encode(), name + " changed"
    print(f"Scored {sum(r['scored'] for r in records):,} pairs from {len(records)} held-out runs.")
    for location, group in summary.items():
        for name in ENDPOINTS:
            result = group["all"][name]
            print(location, name, result["scores"])


if __name__ == "__main__":
    main()
