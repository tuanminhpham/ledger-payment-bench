"""Export a portable streaming model and fixed cutoffs using only earlier archives.

Run with the dependencies in transfer-test/requirements.txt. The online path
uses only online.py, model.json and Python's standard library.
"""
import argparse
import json
import sys
from pathlib import Path

from online import LIMITS, MODEL, score
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "alert-test"))
import evaluate as archive
import numpy as np

prior = archive.predict
MODELS = ("grid", "phase", "logit", "boost", "grid100", "boost100")


def serialize(training):
    models, lo, hi = training
    tables, pipeline, trees = models["pair"]
    scale, logit = pipeline.steps[0][1], pipeline.steps[1][1]
    nodes = []
    for estimator, in trees._predictors:
        tree = []
        for r in estimator.nodes:
            if r["is_leaf"]:
                tree.append([float(r["value"])])
            else:
                assert not r["is_categorical"]
                tree.append([int(r["feature_idx"]), float(r["num_threshold"]),
                             int(r["left"]), int(r["right"])])
        nodes.append(tree)
    assert len(nodes) == 50
    return dict(grid=tables[2].tolist(), phase=tables[1].tolist(), lo=lo.tolist(),
                hi=hi.tolist(), means=scale.mean_.tolist(), scales=scale.scale_.tolist(),
                weights=logit.coef_[0].tolist(), intercept=float(logit.intercept_[0]),
                offset=float(trees._baseline_prediction[0, 0]), trees=nodes)


def check_model(training, data, model):
    models, lo, hi = training
    tables, linear, tree = models["pair"]
    for x, _ in data.values():
        bounded = np.clip(x, lo, hi)
        _, phase, grid = prior.design_codes(x)
        reference = np.stack((tables[2][grid], tables[1][phase],
                              linear.predict_proba(bounded)[:, 1],
                              tree.predict_proba(bounded)[:, 1]), axis=1)
        portable = np.array([list(score(row, model).values()) for row in x])
        np.testing.assert_allclose(portable, reference, atol=1.e-11, rtol=0)


def calibrate(armdata, model):
    """Calibrate each method on the same 16 old runs under its own budget.

    Search the 0th through 100th percentiles in half-point steps. Maximize
    average per-run recall, breaking ties by proximity to the 90th percentile,
    then by the smaller percentile. Thresholding includes exact score ties.
    """
    runs = []
    for x, y in armdata:
        assert y[:, 0].sum() > 0
        probs = [score(row, model) for row in x]
        p = np.array([[s[m.removesuffix("100")] for m in MODELS] for s in probs])
        runs.append((p, y[:, 0].astype(int)))
    assert len(runs) == 16
    percentiles = sorted(range(201), key=lambda i: (abs(i-180), i))
    cuts = np.quantile(np.vstack([p for p, y in runs]), np.array(percentiles)/200, axis=0)
    limits = np.array([LIMITS[m] for m in MODELS])
    rewards = []
    for n in sorted({len(y) for _, y in runs}):
        p = np.stack([p for p, y in runs if len(y) == n])
        y = np.stack([y for _, y in runs if len(y) == n])
        credit = np.zeros((len(p), *cuts.shape), dtype=int)
        tp = np.zeros_like(credit)
        for i in range(1, n+1):
            if i % 10 == 0:
                credit += 1
            eligible = p[:, None, i-1, :] >= cuts
            if i % 10 == 9:
                eligible |= credit == limits
            eligible |= credit + (n//10-i//10) == n-i+1
            alert = eligible & (credit > 0)
            credit -= alert
            tp += alert * y[:, None, None, i-1]
        assert not credit.any()
        rewards.extend(tp / y.sum(axis=1)[:, None, None])
    optimum = np.argmax(np.round(np.mean(rewards, axis=0), 12), axis=0)
    return dict(clock=1., **{m: float(cuts[optimum[j], j]) for j, m in enumerate(MODELS)})


def build():
    historical = archive.historical()
    transfer = prior.read(ROOT / "transfer-test", training=False)
    assert set(transfer) == {(s, w, a) for s in (*range(4600, 4608), *range(5100, 5104))
                            for w in ("steady", "surge") for a in "AC"}
    training = historical | transfer
    assert len(training) == 72 and sum(len(y) for x, y in training.values()) == 112800
    fitted = prior.fit(training)
    model = serialize(fitted)
    calibration = prior.read(ROOT / "alert-test", training=False)
    archive.check_cells(calibration, archive.RESERVED)
    assert not set(training) & set(calibration)
    check_model(fitted, calibration, model)
    model["thresholds"] = {
        str(cap): calibrate([v for (_, _, arm), v in calibration.items() if arm == a], model)
        for a, cap in (("A", 1000), ("C", 900))}
    return model


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    model = build()
    content = json.dumps(model, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    if args.write:
        MODEL.write_text(content)
    else:
        assert MODEL.read_text() == content, "Model bytes differ, check runtime and library versions."
    print("Checked 112,800 training and 44,800 calibration pairs.")
    print(json.dumps(model["thresholds"], indent=2))
