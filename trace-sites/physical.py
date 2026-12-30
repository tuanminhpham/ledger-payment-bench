"""Lock site-calibrated fixed leads and compare paired trial days on unseen dates."""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
from statistics import mean, stdev

from site_plan import (CALIBRATION, EVALUATION, ROOT, cell, digest, hosts, placement,
                       provenance, require, window, workload)

from records import verify_pairs
from service import METHODS, choose
from rank import Rank

LEADS = tuple(ms / 1000 for ms in range(100, 1501, 20))
TRAINING_RATE = 13107 / 176400


def derive(records, inventory):
    """Each cap has 12 days × two profiles. Break exact ties in favor of the shorter lead."""
    require(len(records) == 48, "incomplete calibration")
    selected = {}
    for arm, (_, cap) in workload.CELLS.items():
        subset = [r for r in records if r["arm"] == arm]
        require(len(subset) == 24, "incorrect calibration size")
        scores = [mean(r["grid"][i] / r["events"] for r in subset) for i in range(len(LEADS))]
        selected[str(cap)] = LEADS[scores.index(max(scores))]
    return dict(leads=selected, input_digest=digest(records),
                sources=provenance(),
                inventory_digest=digest(inventory))


def check_lock(record, inventory):
    require(record["sources"] == provenance() and record["inventory_digest"] == digest(inventory),
            "software or inventory changed since calibration")
    cut = window(EVALUATION[0], inventory["day0_utc"])[0]
    require(window(CALIBRATION[-1], inventory["day0_utc"])[0] <
            datetime.fromisoformat(record["locked_utc"]) < cut, "invalid lock time")
    require(set(record["leads"]) == {"900", "1000"} and
            all(x in LEADS for x in record["leads"].values()), "invalid lead settings")
    return record


def read_lock(root, inventory):
    return check_lock(json.loads((root / "lead-lock.json").read_text()), inventory)


def load(root, inventory, lock=None, variable=False):
    """Refuse mixed hosts, protocol drift, gaps, mismatched phases or reordered runs."""
    sites = hosts.validate(inventory)
    keys = CALIBRATION if lock is None else EVALUATION
    require(not (variable and lock is None), "variable-rate check follows calibration")
    sources = provenance()
    expected_lock = digest(lock) if lock is not None else None
    records = []
    for seed in keys:
        ordered = [sites[i] for i in placement(seed)]
        begin, end = window(seed, inventory["day0_utc"])
        previous = begin
        boots = None
        for pos in range(4):
            mode, arm = cell(seed, pos, variable)
            path = root / "trials" / f"{seed}_{mode}_{arm}"
            net = json.loads((path / "site-private.json").read_text())
            report = json.loads((path / "audited.json").read_text())
            require(all((x["seed"], x["mode"], x["arm"], x["position"]) ==
                        (seed, mode, arm, pos) for x in (net, report)), "condition mismatch")
            require(net["roles"] == [h["region"] for h in ordered], "site mismatch")
            require(net["sources"] == sources and net["lock"] == expected_lock,
                    "incorrect source or lock")
            require(report["network_digest"] == digest(net), "mismatched network record")
            hosts.check_ids(ordered, net["inventory"])
            ids = [r["boot"] for r in net["inventory"]]
            if boots is None:
                boots = ids
            require(boots == ids, "host reboot within a day")
            launched, ended = (datetime.fromisoformat(net[k]) for k in ("launched_utc", "ended_utc"))
            require(previous <= launched < ended <= end, "out of window or incorrect trial order")
            if pos == 0 and variable:
                m, a = cell(seed, 3)
                flat = root / "trials" / f"{seed}_{m}_{a}" / "site-private.json"
                final = json.loads(flat.read_text())
                require(datetime.fromisoformat(final["ended_utc"]) <= launched,
                        "finish the primary block before the variable block")
            previous = ended
            require(len(net["clocks"]) == 2 and all(
                c["rtt_ns"] >= 0 and abs(c["offset_ns"]) + c["rtt_ns"]/2 < 500_000_000
                for c in net["clocks"]), "unreliable clock record")
            require(len(net["traffic"]) == 2 and
                    all(len(b) == 2 and min(b) > 0 for b in [net["local_bytes"], *net["traffic"]]),
                    "missing traffic")
            require(net["quorum"] == 4 and net["pre"]["seq"] < net["post"]["seq"]
                    and all(net[k]["nodes"] == 7 and net[k]["quorum"] == 4 and
                            net[k]["peers"] == [[j for j in range(4) if j != i] for i in range(4)]
                            for k in ("pre", "post")), "incomplete network evidence")
            expected = workload.RATES[mode] * 10
            audit = report["observer"]
            require(audit["sent"] == audit["successful"] == audit["unique_sources"] == 3 * expected,
                    "incomplete XDR audit")
            require(report["scored"] == expected and 0 < report["events"] <= expected,
                    "undefined recall or incomplete workload")
            check_scores(report, lock is None)
            records.append(report)
    return records, previous


def freeze(root, inventory, now):
    records, last = load(root, inventory)
    require(now >= last, "calibration has not finished")
    lock = check_lock(dict(derive(records, inventory), locked_utc=now.isoformat()), inventory)
    with (root / "lead-lock.json").open("x") as file:
        json.dump(lock, file, sort_keys=True, indent=2, allow_nan=False)
    return lock


def contrast(values):
    """Paired differences in percentage points, by day or group of three dates."""
    n = len(values)
    crit = {24: 2.0686576104, 8: 2.3646242516}[n]
    delta = crit * stdev(values) / math.sqrt(n)
    w, l = sum(x > 0 for x in values), sum(x < 0 for x in values)
    p = min(1., 2*sum(math.comb(w+l, j) for j in range(min(w, l)+1)) / 2**(w+l))
    return dict(n=n, mean_pp=mean(values), ci95_pp=[mean(values)-delta, mean(values)+delta],
                wins=w, losses=l, sign_p_two_sided=p, differences_pp=values)


def paired(records, name, control):
    values = []
    for day in EVALUATION:
        rows = [r for r in records if r["seed"] == day]
        require(len(rows) == 4, "incorrect day size")
        values.append(mean(100*(r["hits"][name]-r["hits"][control])/r["events"] for r in rows))
    groups = [contrast([v for day, v in zip(EVALUATION, values, strict=True)
                        if placement(day)[0] == i]) for i in range(3)]
    triples = contrast([mean(values[i:i+3]) for i in range(0, 24, 3)])
    return dict(days=contrast(values), controllers=groups, consecutive_triples=triples,
                all_controller_bounds_positive=all(g["ci95_pp"][0] > 0 for g in groups))


def check_scores(report, calibration):
    expected = set(METHODS) if calibration else set(METHODS) | {"flat_risk"}
    metrics = ("used", "hits", "before", "lead250", "occupied")
    require(all(set(report[k]) == expected for k in metrics), "missing methods")
    for m in expected:
        starts, h, before, lead, occupied = [report[k][m] for k in metrics]
        require(all(type(report[k][m]) == int for k in metrics)
                and 0 <= lead <= h <= before <= starts <= 100 and 0 <= occupied <= h
                and h <= report["events"], "invalid trace counts")
    if not report["mode"].endswith("var"):
        require(all(report[k]["learned"] == report[k]["constant"] for k in metrics),
                "constant and learned must agree at five starts per second")
    if calibration:
        require(len(report["grid"]) == len(LEADS) and all(
            type(h) == int and 0 <= h <= min(100, report["events"]) for h in report["grid"]),
            "invalid calibration")
    else:
        require("grid" not in report, "do not tune on evaluation days")


def grid_hits(r, success):
    """Tune only on flat calibration data, at the actual recorded service instants."""
    from rank import History
    history = History(workload.CELLS[r["arm"]][1])
    warm = workload.RATES[r["mode"]] * 5
    rows = []
    for a, _, b, _ in r["pairs"]:
        x = history.add(a, b, [f for f in r["frames"] if f[0] < b-.100 and f[1] <= b])
        rows.append((b, None if x is None else x[0]))
    used = [set() for _ in LEADS]
    hits = [0] * len(LEADS)
    low = warm
    for hz, tick, last, stamp, *_ in r["slots"]:
        require(hz == 5, "calibration uses five starts per second")
        while low <= last and rows[low][0] <= tick-1:
            low += 1
        pool = [(j, rows[j][1]) for j in range(low, last+1)]
        for i, lead in enumerate(LEADS):
            _, choice = max(((-abs(x-lead) if x is not None else -999., j)
                             for j, x in pool if j not in used[i]), default=(None, -1))
            if choice >= 0:
                used[i].add(choice)
                hits[i] += int(success.get(choice, 0) > stamp)
    return hits


def flat_risk_choices(r, lock):
    """Replay with each tree output replaced by the pooled historical training prevalence."""
    cap = workload.CELLS[r["arm"]][1]
    rank = Rank(cap, lock["leads"])
    baseline = TRAINING_RATE
    require(rank.model["events"]/rank.model["pairs"] == baseline, "training prevalence changed")
    warm = workload.RATES[r["mode"]] * 5
    pending = []
    seen = 0
    used = set()
    for hz, tick, last, *_ in r["slots"]:
        while seen <= last:
            a, _, b, _ = r["pairs"][seen]
            score = rank.add(a, b, [f for f in r["frames"] if f[0] < b-.100 and f[1] <= b])
            score["learned"] = baseline
            if seen >= warm:
                pending.append((seen, b, score))
            seen += 1
        pending = [row for row in pending if row[1] > tick-1 and row[0] not in used]
        pool = [(rank.at(score, tick-b, hz)["learned"], i, b) for i,b,score in pending]
        choice = choose(pool, hz, tick, False)
        if choice >= 0:
            used.add(choice)
        yield choice


def score_trial(r, calibration, lock=None):
    """Count interceptions at measurement, before the first payment receipt."""
    times = verify_pairs(r)
    warm = workload.RATES[r["mode"]] * 5
    success = {i: min(times[j], times[k]) for i, (a, j, b, k) in enumerate(r["pairs"])
               if i >= warm and ((times[j]-a <= 5) != (times[k]-b <= 5))}
    first = [min(times[j], times[k]) for _, j, _, k in r["pairs"]]
    names = METHODS if calibration else METHODS + ("flat_risk",)
    hits = dict.fromkeys(names, 0)
    used = dict.fromkeys(names, 0)
    before = dict.fromkeys(names, 0)
    lead250 = dict.fromkeys(names, 0)
    occupied = dict.fromkeys(names, 0)
    extra = flat_risk_choices(r, lock) if not calibration else None
    for slot in r["slots"]:
        choices = list(slot[8:])
        if extra is not None:
            choices.append(next(extra))
        for m, choice in zip(names, choices, strict=True):
            if choice >= 0:
                used[m] += 1
                before[m] += int(slot[3] < first[choice])
                if success.get(choice, 0) > slot[3]:
                    hits[m] += 1
                    lead250[m] += int(first[choice]-slot[3] >= .25)
                    occupied[m] += int(bool(slot[4] or slot[5]))
    report = dict(seed=r["seed"], mode=r["mode"], arm=r["arm"], scored=len(r["pairs"])-warm,
                  hits=hits, used=used, before=before, lead250=lead250, occupied=occupied,
                  events=len(success))
    if calibration:
        report["grid"] = grid_hits(r, success)
    check_scores(report, calibration)
    return report


def scores(root, inventory, variable=False):
    lock = read_lock(root, inventory)
    calibration, last = load(root, inventory)
    require(last <= datetime.fromisoformat(lock["locked_utc"]) and
            {k: v for k, v in lock.items() if k != "locked_utc"} == derive(calibration, inventory),
            "lead lock disagrees with calibration")
    primary, _ = load(root, inventory, lock)
    records = load(root, inventory, lock, True)[0] if variable else primary
    methods = METHODS + ("flat_risk",)
    deltas = {m: paired(records, "learned", m) for m in methods if m != "learned"}
    passes = all(deltas[m]["all_controller_bounds_positive"] for m in ("fixed", "expiry"))
    adaptation = None
    if variable:
        # Closed sequence: confirm the primary comparison first. All origins
        # and all matched contrasts must then pass under changing capacity.
        primary_pass = all(paired(primary, "learned", m)["all_controller_bounds_positive"]
                           for m in ("fixed", "expiry"))
        adaptation = primary_pass and all(deltas[m]["all_controller_bounds_positive"]
                                          for m in ("fixed", "expiry", "constant", "flat_risk"))
    return dict(service="variable" if variable else "flat", descriptive_only=variable,
                replay_only=["flat_risk"], flat_risk_probability=TRAINING_RATE,
                calibration_leads_seconds=lock["leads"], days=len(EVALUATION), trials=len(records),
                trace_slots=100*len(records), payments=sum(r["observer"]["successful"] for r in records),
                scored=sum(r["scored"] for r in records), events=sum(r["events"] for r in records),
                assigned={m: sum(r["used"][m] for r in records) for m in methods},
                hits={m: sum(r["hits"][m] for r in records) for m in methods},
                stale={m: sum(r["used"][m]-r["before"][m] for r in records) for m in methods},
                hits_250ms={m: sum(r["lead250"][m] for r in records) for m in methods},
                hits_with_occupancy={m: sum(r["occupied"][m] for r in records) for m in methods},
                mean_recall_pct={m: mean(100*r["hits"][m]/r["events"] for r in records)
                                 for m in methods},
                learned_minus=deltas, joint_adaptation_gate=adaptation,
                joint_transfer_gate=None if variable else passes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("lock", "summary", "variable"))
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    root = args.private_output.resolve()
    require(not root.is_relative_to(ROOT) and not args.inventory.resolve().is_relative_to(ROOT),
            "keep private records outside the checkout")
    inventory = json.loads(args.inventory.read_text())
    if args.action == "lock":
        record = freeze(root, inventory, datetime.now(timezone.utc))
        print("Locked leads in seconds", record["leads"])
    else:
        result = scores(root, inventory, variable=args.action == "variable")
        print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
