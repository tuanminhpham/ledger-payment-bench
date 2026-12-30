"""Planned diagnostic contrasts. Always keep the observed decision stream.

Rate is the design rate of the planned second. Replaying a queue delays
service and never reprioritizes, removes, or adds alerts. All intervals
here describe schedules, not individual transactions or causal effects.
"""
import argparse
import json
from collections import Counter, deque
from statistics import mean
from analyze_results import TABLES, METHODS, SEEDS, SURGES, check, contrast, read_groups
from burst_schedule import per_second, plan


def seconds(seed, mode):
    # Absolute seconds since planned start, including the unscored warm-up.
    return [r for r in per_second(seed, mode) for _ in range(r)]


def stream(seed, mode, arm, attempts, decisions):
    rates = seconds(seed, mode)
    assert len(attempts) == len(rates)
    busy = {k: -float("inf") for k in METHODS}
    rolling = {k: deque() for k in METHODS}
    tally = {k: Counter() for k in METHODS}
    events, exposure = Counter(), Counter()
    swaps = {k: Counter() for k in ("pace","pulse","timing","recent")}
    for d in decisions:
        i = d["index"]
        x, y = attempts[i - 1:i + 1]
        check(i % 2 == 1 and i == int(y["index"]) and float(y["sent"]) == d["sent"],
              "wrong pair or send time")
        check(rates[i-1] == rates[i], "cross-rate pair")
        scale = "high" if rates[i] >= 260 else ("low" if rates[i] <= 110 else "level")
        event = int(x["hit"] != y["hit"])
        receipt = min(float(x["observed"]), float(y["observed"]))
        t = d["end"]
        events[scale] += event
        exposure[scale] += 1
        # Separate displaced reviews from additional timely detections.
        for k, rec in swaps.items():
            selected, other = d["alerts"]["burst"], d["alerts"][k]
            which = "both" if selected and other else ("new" if selected else ("old" if other else "neither"))
            rec[which] += 1
            rec[which+"_hit"] += event and t < receipt
        for method, alert in d["alerts"].items():
            if not alert:
                continue
            counter = tally[method]
            q = rolling[method]
            while q and q[0] <= t - 1.:
                q.popleft()
            q.append(t)
            start = max(t, busy[method])
            busy[method] = start + .2
            counter["peak"] = max(counter["peak"], len(q))
            counter[scale+"_alerts"] += 1
            counter[scale] += event and t < receipt
            counter["start"] += event and start < receipt
            counter["alerts"] += 1
    for name, counter in tally.items():
        check(counter["alerts"]*10 == len(decisions) and
              counter["start"] <= sum(counter[i] for i in events) <= sum(events.values()),
              "queue or volume mismatch")
    for k, rec in swaps.items():
        check(rec["new"] == rec["old"],"one-sided volume change")
        for m, label in [("burst","new"), (k,"old")]:
            check(rec["both_hit"]+rec[label+"_hit"] == sum(tally[m][r] for r in events), "hit swap")
    return dict(seed=seed, mode=mode, arm=arm, events=events, exposure=exposure, methods=tally,
                overlaps=swaps)


def group(streams, metric):
    scores = {k: {} for k in METHODS}
    empty = []
    event_count = 0
    pooled = Counter()
    for seed in SEEDS:
        rows = [s for s in streams if s["seed"] == seed and s["mode"] in SURGES]
        check(len(rows) == 2, "missing burst")
        queue = metric == "start"
        n = [sum(r["events"].values()) if queue else r["events"][metric] for r in rows]
        event_count += sum(n)
        for k in METHODS:
            h = [r["methods"][k][metric] for r in rows]
            pooled[k] += sum(h)
            if queue and min(n) > 0:
                scores[k][seed] = mean(100*x/y for x,y in zip(h,n,strict=True))
            elif not queue and sum(n):
                scores[k][seed] = 100*sum(h)/sum(n)
        if seed not in scores["burst"]:
            empty.append(seed)
    return dict(events=event_count, omitted=empty, pooled_hits=pooled,
                mean={k:mean(t.values()) if t else None for k,t in scores.items()},
                comparisons={k:contrast({s:scores["burst"][s]-v for s,v in t.items()})
                             for k,t in scores.items() if k!="burst"})


def analyze():
    rows = []
    summary = json.loads((TABLES / "summary.json").read_bytes())
    main = {(r["seed"], r["mode"], r["arm"]): r for r in summary["runs"]}
    for seed in SEEDS:
        folder = TABLES / str(seed)
        attempts = read_groups(folder,"attempts.csv")
        decisions = read_groups(folder,"decisions.jsonl")
        for mode,arm in plan(seed):
            k = seed,mode,arm
            row = stream(*k,attempts[k],decisions[k])
            check(sum(row["events"].values()) == main[k]["events"], "events")
            for name, tally in row["methods"].items():
                check(sum(tally[key] for key in row["events"]) ==
                      main[k]["methods"][name]["tp_before"], "hits")
            rows.append(row)
    paired = {k:sum((r["overlaps"][k] for r in rows if r["mode"] in SURGES),Counter())
              for k in rows[0]["overlaps"]}
    return dict(overlaps=paired, peak_per_second={k:max(row["methods"][k]["peak"] for row in rows)
                                 for k in METHODS},
                groups={name:group(rows,name) for name in ("high","low","start")}, runs=rows)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    dest=TABLES/"stress.json"
    result=analyze()
    if parser.parse_args().write:
        dest.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    check(json.loads(dest.read_bytes())==result,"different stress results")
    for group_name,z in result["groups"].items():
        print(group_name,z["events"],"events. Omitted",z["omitted"],z["mean"])
