"""Bundle the validated live trial summary into the static explorer."""
import argparse
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "live-test/tables/summary.json"
TARGET = ROOT / "docs/live/data.js"
METHODS = ("grid", "phase", "logit", "boost", "clock", "grid100", "boost100")


def ensure(test, reason):
    if not test:
        raise ValueError(reason)


def project(summary):
    groups = summary["groups"]
    raw = summary["runs"]
    seeds = groups["all"]["seeds"]
    ensure(len(set(seeds)) == len(seeds) > 1, "Incomplete schedule list")
    ensure(len(raw) == len(seeds) * 4, "Unexpected run count")
    ensure({(r["seed"], r["mode"], r["arm"]) for r in raw} == {
        (s, m, a) for s in seeds for m in ("steady", "surge") for a in "AC"
    }, "Unmatched schedule")
    for name in ("all", "steady", "surge", "A", "C"):
        g = groups[name]
        rows = [r for r in raw if name in ("all", r["mode"], r["arm"])]
        ensure(g["seeds"] == seeds, name + " incomplete")
        for k in ("scored", "events"):
            ensure(g[k] == sum(r[k] for r in rows), name + " inconsistent " + k)
        for k in METHODS:
            method = g["methods"][k]
            ensure(method["alerts"] * 10 == g["scored"], name + " unequal review slots")
            for field in ("alerts", "tp", "forced", "forced_expiry", "forced_drain", "forced_tp"):
                ensure(method[field] == sum(r["methods"][k][field] for r in rows),
                       name + " inconsistent " + field)
            ensure(method["forced"] == method["forced_expiry"] + method["forced_drain"],
                   "Invalid forced alert count")
        for left, right, comparison in [
            *(("boost", k, g["comparisons"][k]) for k in ("grid", "clock", "logit", "phase")),
            ("boost100", "grid100", g["secondary_comparison"]),
            ("boost100", "boost", g["boost_capacity_change"]),
            ("grid100", "grid", g["grid_capacity_change"]),
        ]:
            valid = comparison["seeds"]
            ensure(valid == g["valid_seeds"] and len(comparison["deltas"]) == len(valid),
                   "Invalid paired contrasts")
            if valid:
                mean = g["methods"][left]["recall_pct"] - g["methods"][right]["recall_pct"]
                ensure(math.isclose(mean, comparison["mean"], abs_tol=1.e-10),
                       "Invalid mean contrast")
    runs = []
    for r in raw:
        item = {k: r[k] for k in ("seed", "mode", "arm", "attempts", "on_time_pct",
                                    "split_pct", "scored", "events", "before_receipt")}
        item["time"] = r["timing_ms"]["dispatch_to_decision"]["p95"]
        item["methods"] = {
            name: {k: r["methods"][name][k] for k in
                   ("alerts", "tp", "recall_pct", "precision_pct", "forced", "forced_tp")}
            for name in METHODS}
        runs.append(item)
    data = {k: summary[k] for k in ("groups", "totals", "passed", "timing_ms", "payments")}
    data["runs"] = runs
    return data


def add_limits(data):
    """Optionally include the same-stream, offline spending constraints."""
    path = SOURCE.with_name("limits.json")
    if not path.is_file():
        return
    by_group = json.loads(path.read_text(encoding="utf-8"))
    data["limits"] = {}
    for group, g in data["groups"].items():
        diagnostic = by_group[group]
        values = diagnostic["recall_pct"]
        ensure(diagnostic["seeds"] == g["valid_seeds"], "Unmatched ceiling estimates")
        if diagnostic["seeds"]:
            ensure(0 <= values["upper10"] <= values["upper100"] <= values["free"] <= 100,
                   "Invalid recall bound")
            for model in ("grid", "boost"):
                for cap in (10, 100):
                    method = model + ("100" if cap == 100 else "")
                    live = g["methods"][method]["recall_pct"]
                    ensure(math.isclose(values[f"{model}_cap{cap}_fit{cap}"], live, abs_tol=1.e-10)
                           and live <= values[f"upper{cap}"] + 1.e-10, "Live check failed")
        data["limits"][group] = dict(values=values, above=diagnostic["above_bound"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify without rewriting data.js")
    opt = parser.parse_args()
    summary = json.loads(SOURCE.read_text(encoding="utf-8"))
    data = project(summary)
    add_limits(data)
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False,
                         sort_keys=True, ensure_ascii=True).replace("<", "\\u003c")
    content = ("window.LIVE_RESULTS=" + payload + ";\n").encode("ascii")
    if opt.check:
        ensure(TARGET.read_bytes() == content, "Regenerate docs/live/data.js")
    else:
        TARGET.write_bytes(content)
    print(len(summary["runs"]), "run summaries,", summary["totals"]["scored"], "decisions")


if __name__ == "__main__":
    main()
