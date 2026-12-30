"""Replay the chronological decisions with the live frame readiness constraint."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

import csv
import io
import zipfile
from collections import defaultdict
from burst_schedule import SEEDS, CELLS as ARMS, RATES, plan
from online import METHODS, LIMITS, Policy, GUARD


TABLES = Path(__file__).resolve().parent / "tables"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def read_groups(folder, name):
    result = defaultdict(list)
    with zipfile.ZipFile(folder / (name + ".zip")) as z:
        check(z.namelist() == [name], f"Unexpected archive members in {folder}/{name}")
        with z.open(name) as stream, io.TextIOWrapper(stream, encoding="utf8", newline="") as file:
            source = csv.DictReader(file) if name.endswith(".csv") else map(json.loads, file)
            for row in source:
                key = int(row["seed"]), row["mode"], row["arm"]
                result[key].append(row)
    return result


def replay(key, attempts, decisions, frames):
    _, mode, arm = key
    rate = RATES[mode]
    rows = sorted(attempts, key=lambda r: int(r["index"]))
    check(len(rows) == 30 * rate, f"{key} incomplete send stream")
    check(len(decisions) == 10 * rate, f"{key} incomplete decision stream")
    counts = Counter(float(r["observed"]) for r in rows if r["observed"])
    check([(t, n) for t, _, n in frames] == sorted(counts.items()),
          f"{key} frame counts or time order disagree with payments")
    check(all(math.isfinite(ready) and ready >= t for t, ready, _ in frames),
          f"{key} invalid decode timestamps")
    check(all(a[1] <= b[1] for a, b in zip(frames, frames[1:])),
          f"{key} non-monotone decoded frames")
    policy = Policy(ARMS[arm][1], rate)
    eligible_frames = []
    seen, withheld = 0, 0
    measured = Counter()
    for index, r in enumerate(rows):
        check(int(r["index"]) == index, f"{key} missing or repeated dispatch")
        sent = float(r["sent"])
        while len(eligible_frames) < len(frames):
            t, ready, count = frames[len(eligible_frames)]
            if ready > sent:
                break
            eligible_frames.append({"t": t, "txs": range(count), "ready": ready})
        d = policy.observe(sent, eligible_frames)
        if index < 10 * rate or index % 2 == 0:
            check(d is None, f"{key} unexpected decision")
            continue
        original = decisions[seen]
        seen += 1
        where = f"{key} decision {seen}"
        check(d is not None and original["sent"] <= original["begin"] <= original["end"],
              f"{where} bad observation clock")
        # Separate computation using both readiness and the stale-frame guard.
        usable = [(t, n) for t, ready, n in frames if ready <= sent and t < sent - GUARD]
        check(d["visible"] == (usable[-1][0] if usable else 0.) and
              d["completed"] == sum(n for _, n in usable), f"{where} wrong visibility")
        withheld += any(t < sent - GUARD and ready > sent for t, ready, _ in frames)
        for field in ("index", "sent", "frame_t", "visible", "completed", "alerts", "credits"):
            check(d[field] == original[field], f"{where} different {field}")
        check(set(original["scores"]) == set(METHODS), f"{where} incorrect models")
        for method in METHODS:
            # The exported linear model can differ in the last digit across libm versions.
            check(abs(d["scores"][method] - original["scores"][method]) <= 1.e-11,
                  f"{where} altered probability for {method}")
            if d["alerts"][method]:
                measured[method] += 1
                if d["scores"][method] < policy.thresholds[method]:
                    measured[method + "_quota_only"] += 1
            check(measured[method] + d["credits"][method] == seen // 10 and
                  0 <= d["credits"][method] <= LIMITS[method],
                  f"{where} {method} exceeded the live quota")
    check(all(measured[k] == seen // 10 for k in METHODS), f"{key} final quota mismatch")
    measured["decisions"] += seen
    measured["older_but_unavailable"] += withheld
    measured["slow_frames"] += sum(ready - t > GUARD for t, ready, _ in frames)
    measured["frames"] += len(frames)
    return measured


def replay_folder(folder, seed=None):
    attempts = read_groups(folder, "attempts.csv")
    decisions = read_groups(folder, "decisions.jsonl")
    network = {}
    for line in (folder / "network.jsonl").read_text().splitlines():
        r = json.loads(line)
        key = int(r["seed"]), r["mode"], r["arm"]
        check(key not in network, f"Repeated network record {key}")
        network[key] = r["frames"]
    if seed is None:
        seed = next(iter(attempts))[0]
    check(set(attempts) == set(decisions) == set(network) == {(seed, *cell) for cell in plan(seed)},
          f"Missing or extra trial in {folder}")
    out = Counter()
    for key in sorted(network):
        out.update(replay(key, attempts[key], decisions[key], network[key]))
    print(f"{seed} verified {out['decisions']} live decisions across three runs")
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choose = parser.add_mutually_exclusive_group()
    choose.add_argument("--smoke", type=Path, help="Directory holding a single completed schedule")
    choose.add_argument("--seed", type=int, choices=SEEDS)
    args = parser.parse_args()
    if args.smoke:
        total = replay_folder(args.smoke)
    else:
        total = Counter()
        for seed in ([args.seed] if args.seed else SEEDS):
            total.update(replay_folder(TABLES / str(seed), seed))
    print(json.dumps(total, sort_keys=True))
