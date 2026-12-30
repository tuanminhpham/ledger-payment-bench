"""Exploratory timing counterfactual, using the historical label ceiling.

Hold event count and eligibility length fixed within every run. First
permute positive positions freely. Then permute only within the same
observed ledger-phase bin. These are timing diagnostics, not extra trials.
"""
import argparse
import csv
import itertools
import json
import math
import random
from collections import defaultdict
from statistics import mean, stdev
from analyze import SEEDS, TABLES, CELLS, ARMS, check, read_groups, contrast
from oracle import optimum

DRAWS = 500


def hits(positions, limit=10, every=10):
    """One-based positive positions only. Spend on the earliest affordable hit.

    For binary rewards, taking an available positive now can forgo at most one
    later positive, and frees storage. Excess credits can always be spent on
    preceding negatives immediately before expiry. Any surplus at the end can
    be placed in previously unused slots following its arrival. Thus the
    maximum hit count is unchanged by dropping expired or surplus credits.
    Cross-check against the exact path recursion below.
    """
    balance = previous = total = 0
    for p in positions:
        earned = p // every
        balance = min(limit, balance + earned - previous)
        if balance:
            balance -= 1
            total += 1
        previous = earned
    return total


def reference(y, strata, seed):
    rng = random.Random(seed)
    bins = defaultdict(list)
    for i, label in enumerate(strata, 1):
        bins[label].append(i)
    groups = [(positions, sum(y[p - 1] for p in positions)) for positions in bins.values()]
    draws = []
    for _ in range(DRAWS):
        positive = sorted(p for pos, n in groups if n for p in rng.sample(pos, n))
        draws.append(100 * hits(positive) / sum(y))
    return mean(draws), stdev(draws) / math.sqrt(DRAWS)


def verify():
    for n in (2, 4, 6, 8):
        for y in itertools.product((0, 1), repeat=n):
            for cap in (1, 2, 3):
                got = hits([i for i, t in enumerate(y, 1) if t], cap, 2)
                check(got == optimum(y, cap, 2)[0], "binary replay discrepancy")


def main():
    verify()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    opts = parser.parse_args()
    rows = []
    with (TABLES / "oracle.csv").open() as f:
        raw = {(int(r["seed"]),r["mode"],r["arm"]): r for r in csv.DictReader(f)}
    for seed in SEEDS:
        folder = TABLES / str(seed)
        attempts = read_groups(folder, "attempts.csv")
        records = read_groups(folder, "decisions.jsonl")
        for cell, (mode, arm) in enumerate(CELLS):
            k = seed, mode, arm
            r = sorted(attempts[k], key=lambda x:int(x["index"]))
            y, phase = [], []
            for d in records[k]:
                j = d["index"]
                y.append(int(r[j]["hit"] != r[j - 1]["hit"]))
                age = d["sent"] - d["frame_t"]
                phase.append(min(23, max(0, int(20 * (age / (ARMS[arm][0] / 1000))))))
            count = hits([i for i, b in enumerate(y,1) if b])
            check(count == int(raw[k]["any_ceiling_hits"]) == optimum(y)[0], "check labels")
            obs = 100 * count / sum(y)
            row = dict(seed=seed, mode=mode, arm=arm, events=sum(y), observed=obs)
            for t, bins, tag in ((0, [0]*len(y), "random"), (1, phase, "phase")):
                row[tag], row[tag + "_mcse"] = reference(y, bins, 100 * seed + 2 * cell + t)
            rows.append(row)
    results = {}
    for name in ("all", "steady", "surge", "A", "C"):
        sub = [r for r in rows if name in ("all", r["mode"], r["arm"])]
        report = {k: mean(r[k] for r in sub) for k in ("observed","random","phase")}
        for tag in ("random", "phase"):
            report[tag + "_minus_observed"] = contrast({
                s: mean(r[tag] - r["observed"] for r in sub if r["seed"] == s) for s in SEEDS})
            report[tag+"_mcse"] = math.sqrt(sum(r[tag+"_mcse"]**2 for r in sub)) / len(sub)
        results[name] = report
    paired = {}
    for mode in ("steady", "surge"):
        r = {(z["seed"], z["arm"]): z for z in rows if z["mode"] == mode}
        cost = {k:v["phase"] - v["observed"] for k, v in r.items()}
        paired[mode] = contrast({u:cost[u,"C"]-cost[u,"A"] for u in SEEDS})
    out = dict(draws_per_run=DRAWS, groups=results, rows=rows,
               phase_gap_C_minus_A=paired)
    path = TABLES / "clustering.json"
    if opts.write:
        path.write_text(json.dumps(out, indent=2, allow_nan=False) + "\n")
    check(json.loads(path.read_bytes()) == out, "changed result")
    print(results["all"])


if __name__ == "__main__":
    main()
