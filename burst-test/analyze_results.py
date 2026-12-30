"""Reconstruct outcomes, credit decisions and paired surge contrasts from raw tables.

Use Python 3.12 or newer, standard library only. The schedule is the unit
for uncertainty. All payment outcomes include warm-up. Alerts do not.
"""
import argparse
import csv
import io
from functools import lru_cache
import json
import math
import re
import statistics as st
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

TABLES = Path(__file__).resolve().parent / "tables"
SEEDS = tuple(range(9100, 9136))
RATES = {"flash": 180, "train": 170, "level": 140}
SURGES = ("flash", "train")
ARMS = {"A": (5000, 1000), "C": (4500, 900)}
CANDIDATE = "burst"
REFERENCE = "pace"
FAMILY = ("phase", "grid", "boost", "rule", "slope", "recent", "timing", "pulse")
METHODS = (CANDIDATE, REFERENCE, *FAMILY, "logit", "clock", "pacegrid", "pacephase")


def cells(seed):
    return tuple((mode, "AC"[seed % 2]) for mode in RATES)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def pct(count, total):
    return count * 100 / total if total else None


def quantiles(measurements):
    """Nearest rank, in milliseconds. Negative lead means a decision was late."""
    x = sorted(measurements)
    return {f"p{p}": x[math.ceil(len(x) * p / 100) - 1] if x else None
            for p in (50, 95, 99)}


def beta_small(x, a, b):
    """Integral of the binomial expansion for the regularized beta function.

    Calls below have either b=1/2 with x<=.9 or a=1/2 with x<=.1 and
    b<=17.5. Check independently with scipy.stats in audit.py.
    """
    if x == 0:
        return 0.
    scale = math.exp(math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)+a*math.log(x))
    terms = [1./a]
    weight = 1.
    for i in range(1, 2049):
        weight *= x * (i-b) / i
        terms.append(weight / (a+i))
        if abs(terms[-1]) <= 1e-18 * terms[0]:
            return scale * math.fsum(terms)
    raise ArithmeticError("Incomplete beta series did not converge")


def t_pvalue(t, df):
    """Two-sided paired t test for a zero mean change."""
    if t == 0:
        return 1.
    x = df / (df + t*t)
    if x <= .9:
        return beta_small(x, df/2, .5)
    return 1. - beta_small(t*t/(df + t*t), .5, df/2)


@lru_cache(None)
def critical(n):
    """Positive 97.5th percentile, n-1 degrees of freedom."""
    low, high = 0., 13.
    for _ in range(55):
        mid = (low + high)/2
        if t_pvalue(mid, n-1) > .05:
            low = mid
        else:
            high = mid
    return (low + high)/2


def contrast(by_seed):
    """Mean percentage-point change and two-sided 95% paired t interval.

    Non-varying contrasts do not qualify as evidence for the mean test.
    Sign sensitivity removes numerical ties up to 1e-12 percentage points.
    """
    d = list(by_seed.values())
    wins = sum(z > 1e-12 for z in d)
    losses = sum(z < -1e-12 for z in d)
    n, m = len(d), wins + losses
    p = 2 * sum(math.comb(m, k) for k in range(min(wins, losses)+1)) / 2**m
    center = st.mean(d) if d else None
    t_p = ci = lo = hi = None
    if n >= 2:
        se = st.stdev(d) / math.sqrt(n)
        if se > 0.:
            half = critical(n) * se
            ci = [center-half, center+half]
            t_p = t_pvalue(center / se, n-1)
        lo = (math.fsum(d)-max(d))/(n-1)
        hi = (math.fsum(d)-min(d))/(n-1)
    return dict(seeds=list(by_seed), mean=center, ci=ci, t_p=t_p, deltas=d,
                wins=wins, ties=n-m, losses=losses, sign_p=min(1., p) if d else None,
                min_leave_one_out=lo, max_leave_one_out=hi)


def holm(pvalues):
    """Preserve the full family size even for undefined tests."""
    order = sorted(pvalues, key=lambda k: 1. if pvalues[k] is None else pvalues[k])
    out, last = {}, 0.
    for rank, key in enumerate(order):
        p = pvalues[key]
        last = min(1., max(last, (len(order)-rank) * (p if p is not None else 1.)))
        out[key] = last
    return out


def read_groups(folder, name):
    result = defaultdict(list)
    with zipfile.ZipFile(folder / (name + ".zip")) as z:
        check(z.namelist() == [name], f"Unexpected archive members in {folder}/{name}")
        with z.open(name) as stream, io.TextIOWrapper(stream, encoding="utf-8", newline="") as file:
            source = csv.DictReader(file) if name.endswith(".csv") else map(json.loads, file)
            for row in source:
                key = int(row["seed"]), row["mode"], row["arm"]
                result[key].append(row)
    return result


def payment_outcomes(key, rows, hashes):
    seed, mode, arm = key
    rate, (ms, cap) = RATES[mode], ARMS[arm]
    check(len(rows) == 30 * rate, f"{key} wrong attempted count")
    rows.sort(key=lambda x: int(x["index"]))
    observed, ledger_time = Counter(), {}
    previous = -math.inf
    for i, r in enumerate(rows):
        where = f"{key} payment {i}"
        check((int(r["index"]), int(r["rate"]), int(r["ms"]), int(r["cap"])) ==
              (i, rate, ms, cap), f"{where} settings or sequence mismatch")
        tx = r["txhash"]
        check(re.fullmatch("[0-9a-f]{64}", tx) and tx not in hashes, f"{where} invalid hash")
        hashes.add(tx)
        sent, planned = float(r["sent"]), float(r["planned"])
        check(math.isfinite(sent) and math.isfinite(planned) and sent > previous
              and sent >= planned - 1e-7, f"{where} bad send time")
        previous = sent
        # These tables describe complete, successful experiments. Stop rather
        # than silently deleting a failed payment or inventing a ledger ID.
        check(r["status"] == "PENDING" and r["result"] == "0" and r["ledger"] and
              r["observed"], f"{where} incomplete payment requires separate analysis")
        receipt, ledger = float(r["observed"]), int(r["ledger"])
        check(math.isfinite(receipt) and receipt > sent and ledger > 0 and
              ledger_time.setdefault(ledger, receipt) == receipt and
              float(r["latency"]) == receipt - sent, f"{where} bad ledger frame")
        observed[receipt] += 1
        hit = int(receipt - sent <= 5.)
        check(hit == int(r["hit"]), f"{where} deadline discrepancy")
        r.update(sent=sent, observed=receipt, hit=hit, ledger=ledger)
    times = [ledger_time[n] for n in sorted(ledger_time)]
    check(all(x < y for x, y in zip(times, times[1:])) and max(observed.values()) <= cap,
          f"{key} ledger order or cap discrepancy")
    completed, cumulative = 0, {rows[0]["sent"]: 0}
    for t in times:
        completed += observed[t]
        cumulative[t] = completed
    paired, splits = Counter(), 0
    for left, right in zip(rows[::2], rows[1::2], strict=True):
        check({left["path"], right["path"]} == {"burst", "shuffle"} and
              {int(left["node"]), int(right["node"])} == {4, 5}, f"{key} unmatched paths")
        paired[left["hit"] + right["hit"]] += 1
        splits += left["ledger"] != right["ledger"]
    pairs = len(rows) // 2
    result = dict(attempts=len(rows), pairs=pairs, on_time=paired[1] + 2 * paired[2],
                  splits=splits, both_late=paired[0], discordant=paired[1], both_timely=paired[2],
                  on_time_pct=pct(paired[1] + 2 * paired[2], len(rows)),
                  split_pct=pct(splits, pairs), both_late_pct=pct(paired[0], pairs),
                  discordant_pct=pct(paired[1], pairs), both_timely_pct=pct(paired[2], pairs))
    return result, cumulative


def timing():
    return {"compute": [], "dispatch_to_decision": [], "lead": []}


def assess(key, attempts, decisions, hashes):
    seed, mode, arm = key
    rate = RATES[mode]
    result, frames = payment_outcomes(key, attempts, hashes)
    # Ten seconds removed by planned order, independent of realized timing.
    n = 10 * rate
    config = json.loads(Path(__file__).with_name("model.json").read_bytes())
    threshold = dict.fromkeys(METHODS, .5)
    threshold.update(config["thresholds"][str(ARMS[arm][1])])
    check(len(decisions) == n, f"{key} wrong decision count")
    spent = Counter()
    outcomes = {k: Counter() for k in METHODS}
    samples = timing()
    alert_lead = {k: [] for k in METHODS}
    events = before = 0
    previous_frame = attempts[0]["sent"]
    for j, d in enumerate(decisions, 1):
        i = 10 * rate + 2 * j - 1
        a, b = attempts[i-1:i+1]
        where = f"{key} decision {j}"
        check(d["index"] == i and d["sent"] == b["sent"], f"{where} mismatched send")
        sent, begin, end = d["sent"], d["begin"], d["end"]
        check(sent <= begin <= end and math.isfinite(end) and
              (i+1 == len(attempts) or end <= attempts[i+1]["sent"]), f"{where} inconsistent clocks")
        frame = d["frame_t"]
        check(frame in frames and frame >= previous_frame and frame < sent - .1 and
              frames[frame] == d["completed"], f"{where} unrecognized or recent frame")
        previous_frame = frame
        event = a["hit"] != b["hit"]
        events += event
        lead = (min(a["observed"], b["observed"]) - end) * 1000
        before += lead > 0
        samples["compute"].append((end - begin) * 1000)
        samples["dispatch_to_decision"].append((end - sent) * 1000)
        samples["lead"].append(lead)
        check(set(d["alerts"]) == set(d["credits"]) == set(METHODS),
              f"{where} method set mismatch")
        check(set(d["scores"]) == set(METHODS) and
              all(math.isfinite(x) for x in d["scores"].values()), f"{where} invalid score")
        for k in METHODS:
            flag = d["alerts"][k]
            check(type(flag) is bool, f"{where} invalid {k} alert")
            # A below-threshold alert counts as forced even if it happens to
            # catch an event. Priority goes to expiry when both reasons apply.
            balance = j // 10 - spent[k]
            limit = 10
            expiry = balance == limit and j % 10 == 9
            drain = n // 10 - spent[k] == n - j + 1
            high = d["scores"][k] >= threshold[k]
            check(flag == bool(balance and (high or expiry or drain)),
                  f"{where} {k} not consistent with the locked threshold or quota")
            spent[k] += flag
            left = j // 10 - spent[k]
            check(0 <= left <= 10 and
                  d["credits"][k] == left, f"{where} wrong {k} credit balance")
            if k == "clock":
                check(flag == (j % 10 == 0), f"{where} wrong periodic schedule")
            if flag:
                v = outcomes[k]
                if not high:
                    v["forced"] += 1
                    v["forced_expiry" if expiry else "forced_drain"] += 1
                    v["forced_tp"] += event
                v["tp"] += event
                v["before"] += lead > 0
                v["tp_before"] += event and lead > 0
                v["tp_250ms"] += event and lead >= 250
                alert_lead[k].append(lead)
    methods = {}
    for k, v in outcomes.items():
        count = spent[k]
        check(count == n // 10, f"{key} {k} missed the exact review budget")
        methods[k] = dict(alerts=count, tp=v["tp"], fp=count-v["tp"], fn=events-v["tp"],
                          before_receipt=v["before"], tp_before=v["tp_before"], tp_250ms=v["tp_250ms"],
                          recall_250ms_pct=pct(v["tp_250ms"], events),
                          forced=v["forced"], forced_pct=pct(v["forced"], count),
                          forced_expiry=v["forced_expiry"], forced_drain=v["forced_drain"],
                          forced_tp=v["forced_tp"],
                          early_recall_pct=pct(v["tp_before"], events),
                          recall_pct=pct(v["tp"], events), precision_pct=pct(v["tp"], count),
                          before_receipt_pct=pct(v["before"], count),
                          lead_ms=quantiles(alert_lead[k]))
    result.update(seed=seed, mode=mode, arm=arm, scored=n, events=events,
                  before_receipt=before, before_receipt_pct=pct(before, n),
                  timing_ms={k: quantiles(v) for k, v in samples.items()}, methods=methods)
    return result, samples, alert_lead


def load_block(folder, hashes, seed=None):
    attempts = read_groups(folder, "attempts.csv")
    decisions = read_groups(folder, "decisions.jsonl")
    if seed is None:
        seed = next(iter(attempts))[0]
    check(set(attempts) == set(decisions) == {(seed, *cell) for cell in cells(seed)},
          f"Missing or extra cells in {folder}")
    for cell in cells(seed):
        k = (seed, *cell)
        yield assess(k, attempts[k], decisions[k], hashes)


def by_group(rows):
    """Give each profile equal weight within job, then each job equal weight.

    Exclude a job from a group's *descriptive* macro recall when any of its
    component recalls is undefined. An empty surge run blocks the primary
    claim. Pooled counts always include the full set.
    """
    blocks = defaultdict(list)
    for r in rows:
        blocks[r["seed"]].append(r)
    valid = {s: b for s, b in blocks.items() if all(r["events"] for r in b)}
    events = sum(r["events"] for r in rows)
    results, early, lead = {}, {}, {}
    for k in METHODS:
        def per_seed(metric, data):
            return {s: st.mean(r["methods"][k][metric] for r in b) for s,b in data.items()}

        early[k] = per_seed("early_recall_pct", valid)
        lead[k] = per_seed("recall_250ms_pct", valid)
        t = {m: sum(r["methods"][k][m] for r in rows)
             for m in ("alerts", "tp", "fp", "fn", "before_receipt", "tp_before", "tp_250ms",
                       "forced", "forced_expiry", "forced_drain", "forced_tp")}
        results[k] = dict(**t,
            recall_pct=st.mean(per_seed("recall_pct", valid).values()) if valid else None,
            precision_pct=st.mean(per_seed("precision_pct", blocks).values()),
            forced_pct=pct(t["forced"], t["alerts"]),
            pooled_recall_pct=pct(t["tp"], events),
            pooled_precision_pct=pct(t["tp"], t["alerts"]),
            before_receipt_pct=pct(t["before_receipt"], t["alerts"]),
            pooled_early_recall_pct=pct(t["tp_before"], events),
            early_recall_pct=st.mean(early[k].values()) if valid else None,
            recall_250ms_pct=st.mean(lead[k].values()) if valid else None)

    def compare(scores, other):
        return contrast({s: scores[CANDIDATE][s] - scores[other][s] for s in valid})

    return dict(seeds=list(blocks), valid_seeds=list(valid), events=events,
                scored=sum(r["scored"] for r in rows), methods=results,
                comparisons={k: compare(early, k) for k in METHODS if k != CANDIDATE},
                lead_250ms=compare(lead, REFERENCE))


def population(runs):
    """Prespecified gate and descriptive subgroup estimates.

    Each seed carries only one ledger arm. Arm stratification therefore
    describes allocation contrasts, never a within-job ledger effect.
    """
    expected = {(s,m,a) for s in SEEDS for m,a in cells(s)}
    seen = {(r["seed"], r["mode"], r["arm"]) for r in runs}
    check(len(runs) == len(seen) and seen == expected, "Unbalanced or duplicate runs")
    shocks = [r for r in runs if r["mode"] in SURGES]
    groups = {"all": by_group(runs), "bursts": by_group(shocks)}
    for name in RATES:
        groups[name] = by_group([r for r in runs if r["mode"] == name])
    for arm in ARMS:
        groups[arm] = by_group([r for r in shocks if r["arm"] == arm])
    missing = [[r["seed"], r["mode"], r["arm"]] for r in runs if not r["events"]]
    comps = groups["bursts"]["comparisons"]
    primary = comps[REFERENCE]
    passed = (not any(m in SURGES for s,m,a in missing) and primary["ci"] is not None
              and primary["ci"][0] > 0 and primary["t_p"] < .05
              and all(groups[name]["comparisons"][REFERENCE]["mean"] > 0 for name in SURGES))
    adjusted = holm({k: comps[k]["t_p"] for k in FAMILY})
    for k, p in adjusted.items():
        comps[k]["holm_p"] = p
    secondary = {k: passed and adjusted[k] < .05 and comps[k]["mean"] > 0 for k in FAMILY}
    return groups, missing, passed, secondary


def analyze():
    hashes, runs, times = set(), [], timing()
    lead = {k: [] for k in METHODS}
    for seed in SEEDS:
        for r, samples, alerts in load_block(TABLES / str(seed), hashes, seed):
            runs.append(r)
            for k, v in samples.items():
                times[k].extend(v)
            for k, v in alerts.items():
                lead[k].extend(v)
    totals = {k: sum(r[k] for r in runs) for k in (
        "attempts", "pairs", "on_time", "splits", "discordant", "both_late",
        "both_timely", "scored", "events", "before_receipt")}
    totals["before_receipt_pct"] = pct(totals["before_receipt"], totals["scored"])
    totals["review_slots_per_method"] = totals["scored"] // 10
    groups, missing, passed, controls = population(runs)
    return dict(runs=runs, totals=totals, no_event_runs=missing,
                timing_ms={k: quantiles(v) for k, v in times.items()},
                alert_lead_ms={k: quantiles(v) for k, v in lead.items()},
                groups=groups, passed=passed, secondary_pass=controls)


def write_or_verify(result, write):
    # Long format. Payment columns repeat across methods. Do not sum them
    # across methods when computing the total number of transactions.
    buf = io.StringIO(newline="")
    writer = None
    for run in result["runs"]:
        common = {k: v for k, v in run.items() if k not in ("timing_ms", "methods")}
        for metric, stats in run["timing_ms"].items():
            common.update({f"{metric}_{q}_ms": x for q, x in stats.items()})
        for k, values in run["methods"].items():
            row = dict(method=k, **common)
            row.update({"alert_" + a: b for a, b in values.items() if a != "lead_ms"})
            row.update({f"alert_lead_{q}_ms": x for q, x in values["lead_ms"].items()})
            if writer is None:
                writer = csv.DictWriter(buf, fieldnames=list(row), lineterminator="\n")
                writer.writeheader()
            writer.writerow(row)
    for name, body in [("outcomes.csv", buf.getvalue()),
                       ("summary.json", json.dumps(result, indent=2, allow_nan=False) + "\n")]:
        dest = TABLES / name
        if write:
            dest.write_bytes(body.encode("utf-8"))
        else:
            check(dest.read_bytes() == body.encode("utf-8"), f"Mismatch in {dest.name}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="Save summary.json and outcomes.csv")
    mode.add_argument("--smoke", type=Path, help="Check a single three-run directory only")
    args = cli.parse_args()
    if args.smoke is not None:
        rows = [r for r, _, _ in load_block(args.smoke, set())]
        print("Validated", len(rows), "runs and", sum(r["scored"] for r in rows), "decisions.")
        return
    report = analyze()
    write_or_verify(report, args.write)
    print(report["totals"])
    print("No-event runs:", report["no_event_runs"])
    print("Early recall on both shocks, pp:", report["groups"]["bursts"]["comparisons"][REFERENCE])
    print("Primary passed:", report["passed"], "Secondary passes:", report["secondary_pass"])


if __name__ == "__main__":
    main()
