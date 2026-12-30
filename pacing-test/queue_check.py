"""Exploratory replay only. Delay the start of a trace behind earlier alerts.

Each policy has its own empty work-conserving single-server FIFO at the
start of the eligible period. Every alert occupies it for exactly 200 ms.
This is an illustrative capacity of five starts/second, not a measured
operator. Expired work is not removed or prioritized. Count only starts
strictly before the first receipt. We never refit a policy in this test.
"""
import argparse
from collections import defaultdict
import json
from statistics import mean
from analyze import TABLES, CELLS, METHODS, SEEDS, read_groups, check, contrast


def replay(decisions, attempts, method, service):
    free = float("-inf")
    events = eligible = hits = spent = 0
    for row in decisions:
        j = row["index"]
        x, y = attempts[j - 1], attempts[j]
        check(row["sent"] == float(y["sent"]), "wrong dispatch")
        pos = x["hit"] != y["hit"]
        events += pos
        if row["alerts"][method]:
            spent += 1
            receipt = min(float(t["observed"]) for t in (x, y))
            start = max(row["end"], free)
            free = start + service
            eligible += pos and row["end"] < receipt
            hits += pos and start < receipt
    check(0 <= hits <= eligible <= events and spent * 10 == len(decisions), "invalid schedule")
    return dict(events=events, issued=eligible, started=hits, slots=spent)


def analyze():
    rows = []
    summary = json.loads((TABLES / "summary.json").read_bytes())
    previous = {(r["seed"], r["mode"], r["arm"]): r for r in summary["runs"]}
    for seed in SEEDS:
        folder = TABLES / str(seed)
        attempts = read_groups(folder, "attempts.csv")
        decisions = read_groups(folder, "decisions.jsonl")
        for mode, arm in CELLS:
            key = (seed, mode, arm)
            a = sorted(attempts[key], key=lambda r: int(r["index"]))
            baseline = previous[key]
            for m in METHODS:
                if m.endswith("100"):
                    continue
                result = replay(decisions[key], a, m, .2)
                check(result["issued"] == baseline["methods"][m]["tp_before"] and
                      result["events"] == baseline["events"] > 0, "replay differs")
                rows.append(dict(seed=seed, mode=mode, arm=arm, method=m, **result))
    groups = {}
    for group in ("all", "steady", "surge"):
        scores = defaultdict(lambda: defaultdict(list))
        for r in rows:
            if group in ("all", r["mode"]):
                scores[r["method"]][r["seed"]].append(100 * r["started"] / r["events"])
        by_seed = {m: {s: mean(c) for s, c in t.items()} for m, t in scores.items()}
        groups[group] = dict(recall={m: mean(t.values()) for m, t in by_seed.items()},
                             differences={m: contrast({s: by_seed["pace"][s] - t[s] for s in SEEDS})
                                          for m, t in by_seed.items() if m != "pace"})
    return dict(service_ms=200, groups=groups, runs=rows)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--write", action="store_true")
    path = TABLES / "queue.json"
    args = cmd.parse_args()
    result = analyze()
    if args.write:
        path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    check(result == json.loads(path.read_bytes()), "different results")
    for g, row in result["groups"].items():
        print(g, row["recall"])
