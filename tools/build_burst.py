"""Build the local burst explorer from audited run summaries and frozen schedules."""
import argparse
import json
from pathlib import Path
import statistics as st
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "burst-test"
TARGET = ROOT / "docs/burst/data.js"
sys.path.insert(0, str(SOURCE))
import analyze_results as analysis
from burst_schedule import SEEDS, RATES, per_second, plan

METRICS = {
    "before": ("tp_before", "early_recall_pct"),
    "lead250": ("tp_250ms", "recall_250ms_pct"),
}


def require(value, message):
    if not value:
        raise ValueError(message)


def transform(report):
    rows = report["runs"]
    groups, missing, passed, secondary = analysis.population(rows)
    require(groups == report["groups"], "Group estimates or intervals changed")
    require(missing == report["no_event_runs"], "Missing outcome records changed")
    require(passed == report["passed"] and secondary == report["secondary_pass"],
            "Decision differs from the recorded test")
    require(set(analysis.METHODS) == {"burst", "pace", "recent", "timing", "pulse", "rule",
            "slope", "phase", "grid", "boost", "clock", "logit", "pacephase", "pacegrid"},
            "Check method labels")
    index = {(r["seed"], r["mode"]): r for r in rows}
    jobs = {}
    for seed in SEEDS:
        streams = {}
        for mode, arm in plan(seed):
            r = index[seed, mode]
            rates = per_second(seed, mode)
            require(r["arm"] == arm and r["attempts"] == sum(rates) == 30*RATES[mode],
                    "Schedule and attempt count disagree")
            require(2*r["scored"] == sum(rates[10:]) and 0 <= r["events"] <= r["scored"],
                    "Invalid count")
            item = dict(events=r["events"], rates=rates, alerts=r["scored"]//10)
            for name, (field, measure) in METRICS.items():
                item[name] = {}
                for k in analysis.METHODS:
                    m = r["methods"][k]
                    require(10*m["alerts"] == r["scored"], "Unequal budget")
                    require(0 <= m["tp_250ms"] <= m["tp_before"] <= min(r["events"], m["alerts"]),
                            "Inconsistent hits")
                    require(analysis.pct(m[field], r["events"]) == m[measure], "Recall differs")
                    item[name][k] = m[field]
            streams[mode] = item
        jobs[seed] = dict(arm=arm, streams=streams)
    views = {}
    for key, group in groups.items():
        modes = ([key] if key in RATES else
                 list(RATES) if key == "all" else list(analysis.SURGES))
        valid = group["valid_seeds"]
        seeds = group["seeds"]
        item = dict(events=group["events"], pairs=group["scored"], modes=modes, valid=valid,
                    seeds=seeds, runs=len(modes)*len(seeds))
        require(sum(index[s, m]["events"] for s in seeds for m in modes) == group["events"],
                "Profile mapping mismatch")
        require(sum(index[s, m]["scored"] for s in seeds for m in modes) == group["scored"],
                "Incorrect profile sizes")
        for name, (field, measure) in METRICS.items():
            rates, hits, changes, per_job = {}, {}, {}, {}
            for k in analysis.METHODS:
                h = group["methods"][k]
                rates[k], hits[k] = h[measure], h[field]
                per_job[k] = {s: st.mean(index[s, m]["methods"][k][measure] for m in modes)
                              for s in valid}
                require((st.mean(per_job[k].values()) if valid else None) == rates[k],
                        "Job weights differ")
            for k in analysis.METHODS:
                if k == analysis.CANDIDATE:
                    continue
                c = analysis.contrast({s: per_job[analysis.CANDIDATE][s] - per_job[k][s]
                                       for s in valid})
                if name == "before":
                    recorded = group["comparisons"][k]
                    require(all(recorded[z] == c[z] for z in c), "Different contrast")
                    c = recorded
                elif k == analysis.REFERENCE:
                    require(c == group["lead_250ms"], "Different lead sensitivity")
                changes[k] = {z: v for z, v in c.items() if z not in ("seeds", "deltas")}
                changes[k]["byJob"] = dict(zip(c["seeds"], c["deltas"], strict=True))
            item[name] = dict(rates=rates, hits=hits, comparisons=changes)
        views[key] = item
    return dict(groups=views, jobs=jobs, passed=passed, secondary=secondary)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    data = transform(json.loads((SOURCE / "tables/summary.json").read_bytes()))
    payload = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":"))
    bundle = ("window.BURST_DATA=" + payload.replace("<", "\\u003c") + ";\n").encode("ascii")
    if args.check:
        require(TARGET.read_bytes() == bundle, "Regenerate docs/burst/data.js")
    else:
        TARGET.write_bytes(bundle)
    print(len(data["jobs"]), "scheduled jobs checked,", len(bundle), "bytes")


if __name__ == "__main__":
    main()
