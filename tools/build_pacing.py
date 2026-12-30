"""Check the live and hindsight tables before building the static pacing demo."""
import argparse
import csv
import json
import math
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "pacing-test/tables"
TARGET = ROOT / "docs/pacing/data.js"
BASE = ("boost", "rule", "slope", "phase", "grid")
METHODS = ("pace", *BASE, "pacegrid", "pacephase", "logit", "clock")
METRICS = ("before", "lead250")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def equal(x, y):
    require(math.isclose(x, y, abs_tol=1e-9), f"Mismatch between sources: {x} and {y}")


def transform(summary, oracle, rows):
    seeds = summary["groups"]["all"]["seeds"]
    require(len(set(seeds)) == len(seeds) == 12, "Expected 12 schedules")
    actual = {(r["seed"], r["mode"], r["arm"]): r for r in summary["runs"]}
    expected = {(s, m, a) for s in seeds for m in ("steady", "surge") for a in "AC"}
    require(set(actual) == expected and len(rows) == len(summary["runs"]) == len(actual),
            "Unexpected run set")
    seen = set()
    for r in rows:
        k = int(r["seed"]), r["mode"], r["arm"]
        require(k not in seen and k in expected, "Unexpected run")
        seen.add(k)
        a = actual[k]
        equal(int(r["events"]), a["events"])
        equal(int(r["pairs"]), a["scored"])
        require(a["events"] > 0, "Undefined run recall")
        for method in METHODS:
            stats = a["methods"][method]
            equal(stats["alerts"] * 10, a["scored"])
            equal(float(r["before_" + method + "_hits"]), stats["tp_before"])
            require(0 <= float(r["lead250_" + method + "_hits"]) <= stats["tp_before"],
                    "Inconsistent lead times")
    timing = json.loads((TABLES / "clustering.json").read_bytes())
    require(timing["draws_per_run"] == 500, "Unexpected draws")
    groups = {}
    for name in ("all", "steady", "surge", "A", "C"):
        g = summary["groups"][name]
        h = oracle[name]
        selected = [r for r in rows if name in ("all", r["mode"], r["arm"])]
        require(h["valid_seeds"] == g["valid_seeds"] == seeds, "Incomplete blocks")
        for src, dest in (("events", "events"), ("pairs", "scored")):
            equal(sum(int(r[src]) for r in selected), g[dest])
        item = dict(runs=len(selected), pairs=g["scored"], events=g["events"], peaks={})
        for method in METHODS:
            peak = max(int(r[method + "_peak_1s"]) for r in selected)
            equal(peak, h["peak_1s"][method])
            item["peaks"][method] = peak
        for metric in METRICS:
            rates = h[metric]["recall_pct"]
            comparisons, by_seed, hits = {}, {}, {}
            for m, value in rates.items():
                field = metric + "_" + m
                values = [st.mean(float(r[field + "_pct"]) for r in selected
                                  if int(r["seed"]) == s) for s in seeds]
                equal(st.mean(values), value)
                by_seed[m] = values
                if m in METHODS:
                    hits[m] = sum(int(float(r[field + "_hits"])) for r in selected)
                    if metric == "before":
                        equal(value, g["methods"][m]["early_recall_pct"])
            for m in METHODS[1:]:
                d = [a - b for a, b in zip(by_seed["pace"], by_seed[m])]
                mean = st.mean(d)
                half = 2.2009851601 * st.stdev(d) / math.sqrt(len(d))
                ci = [mean - half, mean + half]
                if metric == "before":
                    original = g["comparisons"][m]
                    equal(mean, original["mean"])
                    for a, b in zip(ci, original["ci"]):
                        equal(a, b)
                comparisons[m] = dict(mean=mean, ci=ci, wins=sum(t > 1e-12 for t in d))
            item[metric] = dict(rates=rates, hits=hits, comparisons=comparisons)
        cl = timing["groups"][name]
        equal(cl["observed"],h["any"]["recall_pct"]["ceiling"])
        equal(cl["phase"] - cl["observed"],cl["phase_minus_observed"]["mean"])
        for k in ("observed","phase","random"):
            equal(cl[k],st.mean(r[k] for r in timing["rows"]
                        if name in ("all",r["mode"],r["arm"])))
        item["cluster"] = dict(observed=cl["observed"],phase=cl["phase"],
                               random=cl["random"],change=cl["phase_minus_observed"])
        groups[name] = item
    passed = all(groups["all"]["before"]["comparisons"][m]["ci"][0] > 0 and
                 all(g["before"]["comparisons"][m]["mean"] > 0 for g in groups.values())
                 for m in BASE)
    require(passed == summary["passed"], "Primary test mismatch")
    return dict(groups=groups, passed=passed, n=len(seeds))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    summary = json.loads((TABLES / "summary.json").read_bytes())
    oracle = json.loads((TABLES / "oracle.json").read_bytes())
    with (TABLES / "oracle.csv").open(encoding="utf-8", newline="") as source:
        data = transform(summary, oracle, list(csv.DictReader(source)))
    js = json.dumps(data, allow_nan=False, separators=(",", ":"), sort_keys=True)
    bundle = ("window.PACING=" + js.replace("<", "\\u003c") + ";\n").encode("ascii")
    if args.check:
        require(TARGET.read_bytes() == bundle, "Regenerate docs/pacing/data.js")
    else:
        TARGET.write_bytes(bundle)
    print(len(summary["runs"]), "runs with complete pacing and hindsight tables")


if __name__ == "__main__":
    main()
