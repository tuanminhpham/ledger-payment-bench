"""Audit timing and compare live schedules with two hindsight allocations."""
import argparse
import csv
import io
import itertools as it
import json
import math
import statistics as st
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_EVEN

from analyze import ARMS, CELLS, METHODS, RATES, SEEDS, TABLES, check, contrast, read_groups

SCORES = ("phase", "grid", "boost")
PACED = {"phase": "pacephase", "grid": "pacegrid", "boost": "pace"}
LIVE = tuple(k for k in METHODS if not k.endswith("100"))
LEADS = ("any", "before", "lead250")
SCALE = 10**12


def integer_score(x):
    """Represent all three scores on the same 12-decimal grid."""
    check(math.isfinite(x), "invalid score")
    return int((Decimal(str(x)) * SCALE).to_integral_value(rounding=ROUND_HALF_EVEN))


def optimum(values, cap=10, every=10):
    """Return max total, optimal paths spending at each position and path count.

    Forward passes retain the best attainable reward and number of paths for
    each ending balance. The backward pass follows only optimal edges from
    balance zero at the end. Multiplying prefix counts by suffix counts counts
    all optimal paths taking each edge. No random tie breaking is needed.
    """
    n = len(values)
    check(n > 0 and every > 0 and n % every == 0 and cap > 0, "bad horizon")
    layers = [{0: (0, 1)}]
    for i, value in enumerate(values, 1):
        nxt = {}
        for prior, (reward, count) in layers[-1].items():
            balance = prior + (i % every == 0)
            if balance > cap:
                continue
            for use in range(min(balance, 1) + 1):
                end, total = balance - use, reward + use * value
                if end not in nxt or nxt[end][0] < total:
                    nxt[end] = total, count
                elif nxt[end][0] == total:
                    nxt[end] = total, nxt[end][1] + count
        layers.append(nxt)

    best, ways = layers[-1][0]
    spending = [0] * n
    suffix = {0: 1}
    for i in range(n, 0, -1):
        back = defaultdict(int)
        for end, continuations in suffix.items():
            for use in range(2):
                balance = end + use
                prior = balance - (i % every == 0)
                if balance > cap or prior not in layers[i - 1]:
                    continue
                reward, count = layers[i - 1][prior]
                if reward + use * values[i - 1] == layers[i][end][0]:
                    back[prior] += continuations
                    if use:
                        spending[i - 1] += count * continuations
        suffix = back
    check(suffix == {0: ways} and sum(spending) == ways * (n // every),
          "optimal paths do not conserve volume")
    check(sum(v * c for v, c in zip(values, spending)) == ways * best,
          "optimal paths do not conserve score")
    return best, spending, ways


def unrestricted(values):
    """Highest tenth after the run, splitting cutoff ties proportionally."""
    n = len(values) // 10
    threshold = sorted(values, reverse=True)[n - 1]
    need = n - sum(x > threshold for x in values)
    tied = values.count(threshold)
    return [tied if x > threshold else need if x == threshold else 0 for x in values], tied


def peak(times):
    """Largest number of logged alerts in any trailing interval (t - 1, t]."""
    left = high = 0
    for right, t in enumerate(times):
        while times[left] <= t - 1:
            left += 1
        high = max(high, right - left + 1)
    return high


def test():
    """Compare optimal values, tie counts and marginal spends with enumeration."""
    for cap in (1, 2, 3):
        feasible = []
        for chosen in it.combinations(range(6), 3):
            b = 0
            for i in range(6):
                b += (i + 1) % 2 == 0
                if b > cap or (i in chosen and not b):
                    break
                b -= i in chosen
            else:
                feasible.append(chosen)
        for values in it.product(range(3), repeat=6):
            rewards = [sum(values[i] for i in s) for s in feasible]
            best = max(rewards)
            tied = [s for s, v in zip(feasible, rewards) if v == best]
            counts = [sum(i in s for s in tied) for i in range(6)]
            check(optimum(values, cap, 2) == (best, counts, len(tied)), "bad path counts")
    check(optimum([1] * 9 + [0])[0] == 0, "future borrowing")
    check(unrestricted([1] * 20) == ([2] * 20, 20), "bad cutoff ties")
    check(peak([0., .5, 1., 1.25, 2.25]) == 3 and peak([]) == 0, "bad burst metric")
    check(integer_score(.1250000000005) == 125000000000, "bad rounding")


def differences():
    pairs = []
    for k in SCORES:
        pairs.extend([(k + "_free", k + "_feasible"), (k + "_feasible", k)])
        if PACED[k] in LIVE:
            pairs.extend([(k + "_feasible", PACED[k]), (PACED[k], k)])
    for other in ("grid", "phase"):
        for suffix in ("_free", "_feasible", ""):
            pairs.append(("boost" + suffix, other + suffix))
    if "pace" in LIVE:
        pairs += [("pace", k) for k in ("phase", "grid", "rule", "slope", "pacephase", "pacegrid")
                  if k in LIVE]
    return pairs


def run(key, attempts, decisions):
    seed, mode, arm = key
    seq = sorted(attempts, key=lambda a: int(a["index"]))[10 * RATES[mode]:]
    n = len(decisions)
    check(n * 2 == len(seq) and n % 10 == 0, f"{key} pair count")
    labels, leads = [], []
    prev = -math.inf
    for d, a, b in zip(decisions, seq[::2], seq[1::2], strict=True):
        check(d["index"] == int(b["index"]) and d["sent"] == float(b["sent"])
              and d["end"] >= d["sent"] > prev, f"{key} decision ordering")
        prev = d["end"]
        labels.append(int(a["hit"]) != int(b["hit"]))
        leads.append(min(float(a["observed"]), float(b["observed"])) - d["end"])
    metrics = {"any": labels,
               "before": [y and t > 0 for y, t in zip(labels, leads)],
               "lead250": [y and t >= .250 for y, t in zip(labels, leads)]}
    check(tuple(metrics) == LEADS, "lead metrics")
    events = sum(labels)
    row = dict(seed=seed, mode=mode, arm=arm, pairs=n, events=events, slots=n // 10)
    allocations = {}
    for k in LIVE:
        flags = [d["alerts"][k] for d in decisions]
        bank = 0
        for i, flag in enumerate(flags, 1):
            bank += i % 10 == 0
            check(bank <= 10 and type(flag) is bool and flag <= bank,
                  f"{key} invalid live balance for {k}")
            bank -= flag
        check(not bank, f"{key} wrong final balance for {k}")
        allocations[k] = flags, 1
        row[k + "_peak_1s"] = peak([d["end"] for d in decisions if d["alerts"][k]])
    for k in SCORES:
        values = [integer_score(d["scores"][k]) for d in decisions]
        allocations[k + "_free"] = unrestricted(values)
        best, counts, paths = optimum(values)
        allocations[k + "_feasible"] = counts, paths
        check(sum(sorted(values, reverse=True)[:n // 10]) >= best, "impossible optimum")
        for policy in (k, PACED[k]) + (("rule", "slope") if k == "boost" else ()):
            if policy in LIVE:
                flags = allocations[policy][0]
                check(sum(v for v, f in zip(values, flags) if f) <= best, "live score infeasible")
    for metric, mask in metrics.items():
        upper = optimum(mask)[0]
        row[metric + "_ceiling_hits"] = upper
        row[metric + "_ceiling_pct"] = 100 * upper / events if events else None
        for k, (counts, paths) in allocations.items():
            correct = sum(c for c, event in zip(counts, mask) if event)
            if not k.endswith("_free"):
                check(correct <= upper * paths, "label ceiling violated")
            hits = correct / paths
            row[metric + "_" + k + "_hits"] = hits
            row[metric + "_" + k + "_pct"] = 100 * hits / events if events else None
        for a, b in differences():
            left, right = (row[metric + "_" + m + "_pct"] for m in (a, b))
            row[f"{metric}_{a}_minus_{b}_pp"] = left - right if events else None
        for k in ("grid", "phase"):
            prefix = metric + "_boost"
            row[f"{metric}_advantage_drop_vs_{k}_pp"] = (
                row[f"{prefix}_free_minus_{k}_free_pp"] - row[f"{prefix}_minus_{k}_pp"]
                if events else None)
            row[f"{metric}_feasible_advantage_drop_vs_{k}_pp"] = (
                row[f"{prefix}_feasible_minus_{k}_feasible_pp"] - row[f"{prefix}_minus_{k}_pp"]
                if events else None)
    return row


def summarize(rows):
    blocks = defaultdict(list)
    for r in rows:
        blocks[r["seed"]].append(r)
    valid = {s: group for s, group in blocks.items() if all(r["events"] for r in group)}
    summary = dict(seeds=list(blocks), valid_seeds=list(valid),
                   peak_1s={k: max(r[k + "_peak_1s"] for r in rows) for k in LIVE})
    for metric in LEADS:
        pct, delta = {}, {}
        for k in rows[0]:
            if not k.startswith(metric + "_") or not k.endswith(("_pct", "_pp")):
                continue
            means = {s: st.mean(r[k] for r in group) for s, group in valid.items()}
            if k.endswith("_pct"):
                pct[k[len(metric) + 1:-4]] = st.mean(means.values()) if means else None
            else:
                delta[k[len(metric) + 1:-3]] = contrast(means)
        summary[metric] = dict(recall_pct=pct, contrast_pp=delta)
    return summary


def rebuild():
    rows = []
    for seed in SEEDS:
        folder = TABLES / str(seed)
        attempts = read_groups(folder, "attempts.csv")
        choices = read_groups(folder, "decisions.jsonl")
        check(set(attempts) == set(choices) == {(seed, *cell) for cell in CELLS},
              f"{seed} incomplete archive")
        for mode, arm in CELLS:
            key = seed, mode, arm
            rows.append(run(key, attempts[key], choices[key]))
    groups = {"all": summarize(rows)}
    for group in (*RATES, *ARMS):
        groups[group] = summarize([r for r in rows if group in (r["mode"], r["arm"])])
    return rows, groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true", help="Run exhaustive unit tests only")
    parser.add_argument("--write", action="store_true", help="Create output tables")
    args = parser.parse_args()
    test()
    if args.test:
        print("Passed exhaustive schedule and tie checks.")
        return
    rows, groups = rebuild()
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    for name, body in (("oracle.csv", buf.getvalue()),
                       ("oracle.json", json.dumps(groups, indent=2, allow_nan=False) + "\n")):
        dest = TABLES / name
        if args.write:
            dest.write_bytes(body.encode())
        else:
            check(dest.read_bytes() == body.encode(), f"mismatch in {name}")
    print("Runs:", len(rows), "Eligible pairs:", sum(r["pairs"] for r in rows))
    for metric in LEADS:
        print(metric, groups["all"][metric]["recall_pct"])
    print("Peak alerts in a second:", groups["all"]["peak_1s"])


if __name__ == "__main__":
    main()
