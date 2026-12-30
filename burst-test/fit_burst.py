"""Fit and check the portable peak model from historical tables, without new trials."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
from zipfile import ZipFile

os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from sklearn.linear_model import LogisticRegression

from burst import BURST, FILE, inputs, request

ROOT = Path(__file__).resolve().parents[1]


def grouped(folder, name):
    rows = {}
    with ZipFile(folder / (name + ".zip")) as z, z.open(name) as f, io.TextIOWrapper(f) as text:
        stream = csv.DictReader(text) if name.endswith("csv") else map(json.loads, text)
        for row in stream:
            rows.setdefault((row["mode"], row["arm"]), []).append(row)
    return rows


def development():
    for test, first in (("live-test", 6100), ("pacing-test", 7100)):
        for seed in range(first, first + 12):
            folder = ROOT / test / "tables" / str(seed)
            attempts = grouped(folder, "attempts.csv")
            choices = grouped(folder, "decisions.jsonl")
            frames = {(r["mode"], r["arm"]): r["frames"]
                      for r in map(json.loads, (folder / "network.jsonl").read_text().splitlines())}
            for key in sorted(choices):
                a = attempts[key]
                sent = [float(t["sent"]) for t in a]
                cap = int(a[0]["cap"])
                x, y, old = [], [], []
                for c in choices[key]:
                    j = c["index"]
                    prior = [(t, size) for t, decoded, size in frames[key] if t <= c["frame_t"]]
                    assert prior and sum(size for _, size in prior) == c["completed"]
                    x.append(inputs(sent[:j+1], prior, cap))
                    y.append(int(a[j]["hit"] != a[j-1]["hit"]))
                    old.append(c["alerts"].get("pace", False))
                assert sum(y)
                yield test, key, np.array(x), np.array(y), old


def fit(rows):
    x = np.vstack([r[2] for r in rows])
    y = np.hstack([r[3] for r in rows])
    d = x[:, 0]
    v = np.column_stack((np.ones(len(x)), x[:, 2:4]))
    z = np.column_stack((v, v*d[:, None], d*d))
    local = abs(d) < .45
    model = LogisticRegression(C=.25, fit_intercept=False, tol=1e-8)
    coef = model.fit(z[local], y[local]).coef_[0]
    assert coef[-1] < 0
    return {"logit": list(coef.round(8)), "shift": list((coef[3:6] / (2*coef[-1])).round(8)),
            "pairs": len(x), "local": int(local.sum())}


def validate(rows, model):
    from online import spend
    for mode in ("steady", "surge"):
        rates = []
        for _, key, x, y, old in rows:
            if key[0] != mode:
                continue
            b, h = dict.fromkeys(BURST, 0), dict.fromkeys(BURST, 0)
            for i, (features, hit) in enumerate(zip(x, y, strict=True), 1):
                votes = request(features, model["shift"], b, i)
                for method in BURST:
                    use, b[method] = spend(i, len(y), b[method], 10, votes[method] >= .5)
                    h[method] += int(use) * hit
            assert not any(b.values())
            rates.append([*h.values(), np.dot(y, old)] / y.sum())
        print(mode, dict(zip((*BURST, "pace"), (100*np.mean(rates, axis=0)).round(3).tolist())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    rows = list(development())
    assert len(rows) == 96
    full = fit(rows)
    if opts.write:
        FILE.write_text(json.dumps(full, sort_keys=True) + "\n")
    assert full == json.loads(FILE.read_bytes())
    print("Reproduced full fit", full)
    print("Development only, 6100–6111 to 7100–7111. Features were selected using both sets.")
    validate(rows[48:], fit(rows[:48]))
