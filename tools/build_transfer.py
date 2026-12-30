"""Build the static comparison from checked run counts and forecast scores."""
import csv
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "transfer-test" / "tables"
MODELS = {"mean": "Arm historical mean", "phase": "Smoothed phase bins",
          "grid": "Phase × load", "logit": "Logistic regression",
          "boost": "Gradient-boosted trees"}
CONDITIONS = {"steady": "Steady · 100 payments/s", "surge": "Surge · 120 / 240 payments/s"}


def index(item):
    return int(item["seed"]), item["mode"], item["arm"]


def build():
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    cells = json.loads((TABLES/"results.json").read_text())
    summaries = json.loads((TABLES/"scores.json").read_text())
    with (TABLES/"scores.csv").open(encoding="utf-8", newline="") as data:
        scores = list(csv.DictReader(data))
    other = ROOT / "alert-test" / "tables"
    cells["runs"] += json.loads((other/"results.json").read_text())["runs"]
    cells["groups"]["alerts"] = list(range(5200, 5208))
    with (other/"alerts.csv").open(encoding="utf-8", newline="") as data:
        scores += [r for r in csv.DictReader(data) if r["fit"] == "frozen"]
    summaries["alerts"] = {k:v for k,v in json.loads((other/"alerts.json").read_text())["frozen"].items()
                           if k in ("all","steady","surge")}
    forecasts = {index(r):r for r in scores}
    assert len(scores) == len(forecasts) == len(cells["runs"])
    runs = []
    for row in cells["runs"]:
        seed, mode, arm = index(row)
        record = forecasts.pop(index(row))
        entry = dict(seed=seed, mode=mode, arm=arm, n=row["attempts"],
                     split=row["split"], discordant=row["discordant"],
                     hit=row["on_time"], scored=int(record["scored"]))
        assert entry["scored"]*3 == entry["n"] == row["success"]
        assert entry["n"] == 2*row["both_late"] + entry["discordant"] + entry["hit"]
        for endpoint in ("pair", "payment", "recall"):
            series = {}
            for name in MODELS:
                raw = record[endpoint + "_" + name]
                series[name] = float(raw) if raw else None
                assert (endpoint == "recall" and not raw) or 0 <= series[name] <= 1
            entry[endpoint] = series
        runs.append(entry)
    assert not forecasts
    assert set(summaries) == set(cells["groups"])
    for group in summaries.values():
        for mode, stats in group.items():
            for endpoint in ("pair", "payment"):
                items = [r for r in runs if r["seed"] in stats["seeds"] and mode in ("all",r["mode"])]
                assert len(items) == stats[endpoint]["runs"]
                for k in MODELS:
                    assert abs(mean(r[endpoint][k] for r in items)-stats[endpoint]["scores"][k]) < 1e-10
    dataset = dict(conditions=CONDITIONS, models=MODELS, runs=runs)
    (ROOT/"docs"/"transfer-data.js").write_text(
        "window.TRANSFER_TEST=" + json.dumps(dataset, ensure_ascii=False,
                                            separators=(",", ":"), allow_nan=False) + ";\n",
        encoding="utf-8")
    print(len(runs), "run summaries and", sum(r["scored"] for r in runs), "test pairs verified")


if __name__ == "__main__":
    build()
