"""Exploratory stratified resampling, separate from the prespecified tests.

Use Python 3.12 and NumPy. Run after analyze_results.py. Neither the
bootstrap nor any subgroup or deletion analysis changes the primary or
secondary decision. These results concern the sampled schedules only.
"""
import argparse
import json
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent / "tables"
ITERATIONS = 100_000
RNG_SEED = 610093
TARGETS = ("A", "C")
REFERENCES = ("pace", "pulse")
PROFILES = ("flash", "train")


def prepare(runs):
    """Keep the two shock profiles and all three methods together within a job."""
    rows = {}
    for r in runs:
        if r["mode"] not in PROFILES:
            continue
        key = (r["seed"], r["mode"])
        if key in rows:
            raise ValueError(f"Duplicate run {key}")
        if r["arm"] != TARGETS[r["seed"] % 2]:
            raise ValueError(f"Misassigned ledger setting {key}")
        rows[key] = r
    required = {(s, p) for s in range(9100, 9136) for p in PROFILES}
    if rows.keys() != required:
        raise ValueError("Need both surge profiles from all 36 jobs")
    empty = [list(key) for key in sorted(rows) if rows[key]["events"] == 0]
    if empty:
        return empty, {}, {}
    ids = {arm: list(range(9100+i, 9136, 2)) for i, arm in enumerate(TARGETS)}

    def difference(seed, profile):
        r = rows[seed, profile]
        m = r["methods"]
        return [100 * (m["burst"]["tp_before"] - m[k]["tp_before"]) / r["events"]
                for k in REFERENCES]

    effects = {arm: np.array([[difference(s, p) for p in PROFILES] for s in ids[arm]])
                       .mean(axis=1)
               for arm in TARGETS}
    return empty, ids, effects


def summarize(values, ids, draws):
    """Jobs carry equal weight within arm and each arm has weight one half.

    Removing one job renormalizes only its own arm. For a single-arm
    summary the sole arm has weight one. Percentile intervals use the
    empirical inverse CDF, with no interpolation between order statistics.
    """
    estimates = {}
    for j, reference in enumerate(REFERENCES):
        numbers = {arm: x[:, j] for arm, x in values.items()}
        means = {arm: y.mean() for arm, y in numbers.items()}
        estimate = float(np.mean(list(means.values())))
        deletions = {}
        for arm, y in numbers.items():
            for i, seed in enumerate(ids[arm]):
                leave = np.delete(y, i).mean()
                deletions[seed] = estimate + (leave - means[arm])/len(numbers)
        samples = np.mean([draws[arm][:, j] for arm in values], axis=0)
        interval = np.quantile(samples, [.025, .975], method="inverted_cdf")
        estimates[reference] = {
            "mean_pp": round(estimate, 9),
            "percentile_95_pp": [round(float(v), 9) for v in interval],
            "leave_one_job_out_pp": [round(float(v), 9) for v in
                                     (min(deletions.values()), max(deletions.values()))],
            "leave_one_job_out": {str(k): round(float(deletions[k]), 9) for k in sorted(deletions)}
        }
    return estimates


def compute(runs, iterations=ITERATIONS):
    empty, ids, effects = prepare(runs)
    result = {"exploratory": True, "statistic": "burst minus reference in early recall (pp)",
              "rng": "PCG64", "seed": RNG_SEED, "draws": iterations,
              "empty_surge_runs": empty, "estimates": {}}
    if empty:
        result["draws"] = 0
        return result
    rng = np.random.Generator(np.random.PCG64(RNG_SEED))
    draws = {}
    for arm in TARGETS:
        n = len(ids[arm])
        # One n-job sample with replacement per replicate. The same indices
        # apply to both contrasts, with no pair- or ledger-level resampling.
        index = rng.integers(0, n, size=(iterations, n), dtype=np.int64)
        draws[arm] = effects[arm][index].mean(axis=1)
    out = result["estimates"]
    out["stratified"] = summarize(effects, ids, draws)
    for arm in TARGETS:
        out[arm] = summarize({arm: effects[arm]}, ids, draws)
    return result


def self_test():
    """Artificial counts isolate weighting, stratification and missingness."""
    runs = []
    for s in range(9100, 9136):
        for p in PROFILES:
            n = 100 if p == "flash" else 200
            hits = {"pace": 10, "pulse": 11, "burst": 20 if s % 2 == 0 else 8}
            runs.append(dict(seed=s, arm=TARGETS[s%2], mode=p, events=n,
                             methods={k: {"tp_before": v} for k, v in hits.items()}))
    out = compute(runs, 100)["estimates"]
    # Homogeneous within strata, different across arms. A pooled bootstrap
    # would incorrectly spread these replicates and vary the 18:18 design.
    for scope, expected in {"A": 7.5, "C": -1.5, "stratified": 3.}.items():
        for key, delta in {"pace": 0., "pulse": -.75}.items():
            block = out[scope][key]
            if any(x != expected + delta for x in
                   [block["mean_pp"], *block["percentile_95_pp"], *block["leave_one_job_out_pp"]]):
                raise AssertionError((scope, key, block))
    runs[0]["methods"]["burst"]["tp_before"] += 18
    out = compute(runs, 100)["estimates"]
    if out["stratified"]["pace"]["leave_one_job_out"]["9100"] != 3.:
        raise AssertionError("Dropping a job changed the arm weights")
    runs[0]["events"] = 0
    if compute(runs, 100)["estimates"]:
        raise AssertionError("Estimates reported on incomplete denominator")
    print("Stratified bootstrap checks passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Save tables/sensitivity.json")
    mode.add_argument("--test", action="store_true", help="Check artificial cases")
    args = parser.parse_args()
    if args.test:
        self_test()
        return
    runs = json.loads((HERE / "summary.json").read_bytes())["runs"]
    result = compute(runs)
    path = HERE / "sensitivity.json"
    if args.write:
        path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    elif json.loads(path.read_bytes()) != result:
        raise ValueError("Different sensitivity results")
    if result["empty_surge_runs"]:
        print("Bootstrap withheld for empty denominators", result["empty_surge_runs"])
    for scope, estimates in result["estimates"].items():
        for k, v in estimates.items():
            print(scope, "burst minus", k, "in pp", v["mean_pp"],
                  "95% percentile interval", v["percentile_95_pp"],
                  "leave-one-job-out range", v["leave_one_job_out_pp"])


if __name__ == "__main__":
    main()
