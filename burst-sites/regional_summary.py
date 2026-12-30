"""Aggregate only complete, audited schedules. No private addresses in output."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from site_plan import SEEDS, placement, cell, hosts, window, require, provenance, workload
from analyze_results import by_group, METHODS, pct


def results(root, inventory, quorum):
    require(quorum in (3, 4), "invalid quorum")
    sites = hosts.validate(inventory)
    rows = []
    sources = provenance()
    for seed in SEEDS:
        ordered = [sites[i] for i in placement(seed)]
        start, end = window(seed, inventory["day0_utc"])
        last = start
        boots = None
        for pos in range(4):
            mode, arm = cell(seed, pos)
            path = root / f"q{quorum}" / "trials" / f"{seed}_{mode}_{arm}"
            net = json.loads((path / "site-private.json").read_text())
            report = json.loads((path / "audited.json").read_text())
            run = report["outcomes"]
            require(all((s["seed"], s["mode"], s["arm"]) == (seed, mode, arm)
                        for s in (run, net)), "mismatched trial")
            require(net["position"] == report["position"] == pos and
                    net["quorum"] == report["quorum"] == quorum, "condition mismatch")
            require(net["roles"] == [h["region"] for h in ordered], "site mismatch")
            hosts.check_ids(ordered, net["inventory"])
            current = [r["boot"] for r in net["inventory"]]
            if boots is None:
                boots = current
            require(boots == current, "machine restarted during block")
            require(sources == net["sources"], "software changed")
            begin, finish = (datetime.fromisoformat(net[k]) for k in ("launched_utc", "ended_utc"))
            require(last <= begin < finish <= end, "timing or trial order mismatch")
            last = finish
            require(len(net["clocks"]) == 2 and all(
                0 <= c["rtt_ns"] and abs(c["offset_ns"]) + c["rtt_ns"]/2 < 500000000
                for c in net["clocks"]), "clock evidence is missing or unreliable")
            require(len(net["remote_bytes"]) == 2 and
                    all(len(b) == 2 and min(b) > 0 for b in [net["local_bytes"], *net["remote_bytes"]]),
                    "traffic evidence is missing")
            require(net["pre"]["seq"] < net["post"]["seq"] and
                    all(net[k]["nodes"] == 7 and net[k]["quorum"] == quorum
                        and net[k]["peers"] == [[j for j in range(4) if j != i] for i in range(4)]
                        for k in ("pre", "post")), "incomplete network evidence")
            require(report["observer"]["successful"] == report["observer"]["sent"]
                    == run["attempts"] and report["quotas"]["decisions"] == run["scored"],
                    "incomplete audit")
            expected = 10 * workload.RATES[mode]
            require(run["scored"] == expected and run["attempts"] == 3*expected
                    and 0 <= run["events"] <= expected and set(run["methods"]) == set(METHODS),
                    "invalid schedule size or method list")
            for policy, stats in run["methods"].items():
                require(stats["alerts"] == report["quotas"][policy] == expected // 10,
                        "budget or replay mismatch")
                require(0 <= stats["tp_250ms"] <= stats["tp_before"] <= stats["tp"]
                        <= min(stats["alerts"], run["events"]), "inconsistent hit counts")
                for count, metric in (("tp", "recall_pct"), ("tp_before", "early_recall_pct"),
                                      ("tp_250ms", "recall_250ms_pct")):
                    require(stats[metric] == pct(stats[count], run["events"]),
                            "inconsistent recall")
            rows.append(run)
    slices = {name: by_group([r for r in rows if name in (r["mode"], r["arm"])])
              for name in ("flash", "train", "A", "C")}
    for i in range(3):
        slices[f"controller_{i}"] = by_group([r for r in rows if placement(r["seed"])[0] == i])
    empty = [(r["seed"], r["mode"], r["arm"]) for r in rows if not r["events"]]
    return dict(quorum=quorum, descriptive_only=True, missing_event_cells=empty,
                scores=by_group(rows), strata=slices, sources=sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("--quorum", type=int, choices=(3, 4), default=4)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("use Python with assertions enabled")
    outcome = results(args.private_output, json.loads(args.inventory.read_text()), args.quorum)
    print(json.dumps(outcome, indent=2, allow_nan=False))
