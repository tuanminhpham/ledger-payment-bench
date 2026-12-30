"""Validate a fixed top-decile ranking on eight new four-cell schedules.

The primary comparison uses 24 historical runs. The secondary comparison
refits every method with 16 earlier external runs added. Each model is
fitted before opening the reserved test archive. No result is used for tuning.
"""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
TRANSFER = ROOT.parent / "transfer-test"
SHA256 = "62ed9c3accda71b3fd46bc5ecf9ac93bcef880a193a7d10290d46df1e17c055d"
if hashlib.sha256((TRANSFER / "predict.py").read_bytes()).hexdigest() != SHA256:
    raise RuntimeError("Unexpected model source")

sys.path.insert(0, str(TRANSFER))
import predict

sys.path.pop(0)
if Path(predict.__file__).resolve() != TRANSFER / "predict.py":
    raise RuntimeError("Wrong model module")

ADDITIONAL = range(5100, 5104)
RESERVED = range(5200, 5208)
MODES = ("steady", "surge")


def check_cells(data, seeds):
    expected = {(s, m, a) for s in seeds for m in MODES for a in "AC"}
    assert set(data) == expected
    for (_, mode, _), (x, y) in data.items():
        assert len(x) == len(y) == {"steady": 1000, "surge": 1800}[mode]


def historical():
    single = predict.read(ROOT.parent / "rate-test", training=True)
    double = predict.read(ROOT.parent / "ingress-test", training=True)
    assert set(single) == {
        (s, "contrast", a) for s in range(2400, 2404) for a in "AC"
    }
    assert set(double) == {
        (s, m, a) for s in range(3500, 3504) for m in ("contrast", "identical") for a in "AC"
    }
    data = single | double
    assert sum(len(x) for x, _ in data.values()) == 45600
    return data


def selected_external():
    """Select by seed before any feature construction, scaling or label use.

    The temporary archive lets both series use exactly the original reader.
    Only the initial external runs may enter the additional fit.
    """
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        (folder / "tables").mkdir()
        with zipfile.ZipFile(TRANSFER / "tables" / "attempts.csv.zip") as source, \
                zipfile.ZipFile(folder / "tables" / "attempts.csv.zip", "w") as target:
            with source.open("attempts.csv") as src, target.open("attempts.csv", "w") as dst:
                header = src.readline()
                seed_column = next(csv.reader([header.decode("utf8")])).index("seed")
                dst.write(header)
                for line in src:
                    # Each archived attempt is a single line of plain CSV.
                    if int(line.split(b",", seed_column + 1)[seed_column]) in ADDITIONAL:
                        dst.write(line)
        data = predict.read(folder, training=False)
    check_cells(data, ADDITIONAL)
    return data


def primary_rule(groups):
    """Require all four paired comparisons, never just the easiest one."""
    combined = groups["all"]["recall"]
    if combined is None or combined["seeds"] != list(RESERVED):
        return False
    for ref in predict.MODELS[:-1]:
        interval = combined["improvements"][ref]["ci"]
        if interval is None or interval[0] <= 0:
            return False
        for mode in MODES:
            record = groups[mode]["recall"]
            if record is None or record["scores"]["boost"] <= record["scores"][ref]:
                return False
    return True


def summarize(records):
    # The original summary routine has a fixed eight-seed slot. Only aggregated
    # scores receive temporary indexing. No model sees a remapped seed.
    assert len(records) == 32 and {r["seed"] for r in records} == set(RESERVED)
    to_slot = dict(zip(RESERVED, range(4600, 4608), strict=True))
    from_slot = {v: k for k, v in to_slot.items()}
    slots = [dict(row, seed=to_slot[row["seed"]]) for row in records]
    groups = predict.summarize(slots)["local"]
    for group in groups.values():
        for obj in (group, group["pair"], group["payment"], group["recall"]):
            if obj is not None:
                obj["seeds"] = [from_slot[s] for s in obj["seeds"]]
        assert group["seeds"] == list(RESERVED)
    groups["recall_pass"] = primary_rule(groups)
    return groups


def evaluate(models, test):
    check_cells(test, RESERVED)
    results, rows = {}, []
    for name, fitted in models.items():
        records = predict.score(fitted, test)
        for row in records:
            for field in set(row) - {"seed", "mode", "arm", "scored"}:
                if row[field] is not None:
                    row[field] = round(row[field], 12)
            rows.append(dict(fit=name, **row))
        results[name] = summarize(records)
    return rows, results


def export(rows, results, write):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, body in (
        ("alerts.csv", buf.getvalue()),
        ("alerts.json", json.dumps(results, indent=2, allow_nan=False) + "\n"),
    ):
        path = ROOT / "tables" / name
        if write:
            path.write_bytes(body.encode())
        else:
            assert path.read_bytes() == body.encode(), name + " changed"


def main():
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-training", action="store_true",
                      help="Read only the original 24 historical runs")
    mode.add_argument("--write", action="store_true", help="Save both score tables")
    args = parser.parse_args()
    train = historical()
    frozen = predict.fit(train)
    if args.check_training:
        check = predict.score(frozen, train)
        assert len(check) == 24
        assert all(abs(r["recall_mean"] - .1) < 1e-10 for r in check)
        print("Verified the 24 historical runs. No external archive opened.")
        return
    extra = selected_external()
    assert set(train).isdisjoint(extra) and len(train | extra) == 40
    adapted = predict.fit(train | extra)
    test = predict.read(ROOT, training=False)
    assert set(train | extra).isdisjoint(test)
    rows, results = evaluate({"frozen": frozen, "adapted": adapted}, test)
    export(rows, results, args.write)
    print("32 reserved runs, 44,800 scored pairs evaluated under both fits.")
    for name, result in results.items():
        print(name, "recall rule satisfied:", result["recall_pass"])
        print(name, "top-decile recall:", result["all"]["recall"])


if __name__ == "__main__":
    main()
