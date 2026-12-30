"""Secondary offline checks of which budget inputs change the recorded decisions.

Rebuild the frozen controls with --calibrate using only the previous live-test.
The default compares them on the new runs. Check the original replay first.
"""
import argparse
import json
import statistics as st
from pathlib import Path

from analyze import read_groups, CELLS, SEEDS, RATES, ARMS, contrast, check
from online import spend, features
from pacing import FILE, margin

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "live-test" / "tables"
CUTOFFS = HERE / "static.json"
NAMES = ("pace", "no_balance", "no_clock", "fixed", "fixed_tuned")


def traces(folder, seeds):
    for seed in seeds:
        a = read_groups(folder / str(seed), "attempts.csv")
        d = read_groups(folder / str(seed), "decisions.jsonl")
        check(set(a) == set(d) == {(seed, *cell) for cell in CELLS}, "incomplete job")
        for mode, arm in CELLS:
            key = seed, mode, arm
            rows, logs = a[key], d[key]
            rows.sort(key=lambda row: int(row["index"]))
            rate = RATES[mode]
            cap = ARMS[arm][1]
            n = len(logs)
            check(len(rows) == rate * 30 and n == rate * 10, "incomplete trace")
            sent = [float(r["sent"]) for r in rows]
            points = []
            for i, log in enumerate(logs, 1):
                j = 10 * rate + 2 * i - 1
                check(j == log["index"] and log["sent"] == sent[j], "bad pair")
                x = features(sent[:j + 1], cap, log["frame_t"], log["completed"])
                state = (*x[:5], log["scores"]["boost"])
                pair = rows[j - 1:j + 1]
                event = pair[0]["hit"] != pair[1]["hit"]
                timely = log["end"] < min(float(p["observed"]) for p in pair)
                points.append((state, event, timely, log["alerts"].get("pace")))
            yield key, points


def calibrate(model):
    # The clamped margin is independent of spending history. Evaluate all
    # cutoffs without changing any model weight or credit setting.
    groups = {}
    for (_, mode, arm), data in traces(OLD, range(6100, 6112)):
        values = [margin((*state, 5, 0, 100), model) for state, *_ in data]
        hit = [int(event and timely) for _, event, timely, _ in data]
        total = sum(event for _, event, _, _ in data)
        groups.setdefault(f"{mode}/{arm}", []).append((values, hit, total))
    fitted = {}
    for key, runs in groups.items():
        check(len(runs) == 12, "missing calibration run")
        pool = sorted(m for values, _, _ in runs for m in values)
        candidates = {pool[(len(pool) - 1) * k // 100] for k in range(101)} | {0.0}

        def quality(c):
            recalls = []
            for values, hits, total in runs:
                b = caught = 0
                for i, value in enumerate(values, 1):
                    alert, b = spend(i, len(values), b, 10, value >= c)
                    if alert:
                        caught += hits[i - 1]
                recalls.append(caught / total)
            return st.mean(recalls), -abs(c), -c

        fitted[key] = max(candidates, key=quality)
    return fitted


def evaluate(key, data, model, tuned, original):
    n = len(data)
    total = sum(event for _, event, _, _ in data)
    check(total > 0, "undefined recall")
    credit, used, caught = (dict.fromkeys(NAMES, 0) for _ in range(3))
    for i, (state, event, timely, previous) in enumerate(data, 1):
        clock = (i % 10, min(n - i, 100))
        fixed = margin((*state, 5, 0, 100), model)
        high = {"fixed": fixed >= 0, "fixed_tuned": fixed >= tuned,
                "no_balance": margin((*state, 5, *clock), model) >= 0}
        for name in ("pace", "no_clock"):
            b = credit[name] + int(i % 10 == 0)
            t = clock if name == "pace" else (0, 100)
            high[name] = b > 0 and margin((*state, b, *t), model) >= 0
        for name in NAMES:
            flag, credit[name] = spend(i, n, credit[name], 10, high[name])
            used[name] += flag
            caught[name] += int(flag and event and timely)
            check(used[name] + credit[name] == i // 10 and 0 <= credit[name] <= 10,
                  f"{key} {name} invalid quota")
            if name == "pace" and original:
                check(flag == previous, f"{key} mismatched decision {i}")
    check(all(v == n // 10 for v in used.values()), f"{key} volume mismatch")
    return {"seed": key[0], "mode": key[1], "arm": key[2], "events": total,
            "alerts_per_method": n // 10, "caught": caught,
            "recall": {k: 100 * v / total for k, v in caught.items()}}


def study(model, calibration=False):
    source, seeds = (OLD, range(6100, 6112)) if calibration else (HERE / "tables", SEEDS)
    fixed = json.loads(CUTOFFS.read_text())
    runs = [evaluate(key, data, model, fixed[f"{key[1]}/{key[2]}"], not calibration)
            for key, data in traces(source, seeds)]
    means = {k: st.mean(r["recall"][k] for r in runs) for k in NAMES}
    delta = {k: contrast({s: st.mean(r["recall"]["pace"] - r["recall"][k]
                                     for r in runs if r["seed"] == s)
                          for s in seeds}) for k in NAMES[1:]}
    return {"calibration": calibration, "mean_recall": means,
            "pace_minus_control": delta, "runs": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--calibrate", action="store_true", help="Verify cutoffs using old runs")
    modes.add_argument("--fit", action="store_true", help="Regenerate static.json only from old runs")
    modes.add_argument("--historical", action="store_true", help="Replay only the old runs")
    options = parser.parse_args()
    model = json.loads(FILE.read_bytes())["pace"]
    if options.calibrate or options.fit:
        cutoffs = calibrate(model)
        if options.fit:
            CUTOFFS.write_text(json.dumps(cutoffs, indent=2, sort_keys=True) + "\n")
        check(cutoffs == json.loads(CUTOFFS.read_text()), "mismatched controls")
        print("Static cutoffs verified on 48 previous runs")
    else:
        print(json.dumps(study(model, options.historical), indent=2, sort_keys=True))
