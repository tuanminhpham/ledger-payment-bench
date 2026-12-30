"""Aggregate only complete, audited schedules. No private addresses in output."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

from hosts import SEEDS, placement, cell, check_ids, window, validate
from worker import require

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pacing-test"))
from analyze import by_group

CONTROLS = ("boost", "rule", "slope", "phase", "grid")


def results(root, inventory, quorum):
    sites = validate(inventory)
    rows = []
    sources = None
    for seed in SEEDS:
        hosts = [sites[i] for i in placement(seed)]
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
            require(net["roles"] == [h["region"] for h in hosts], "site mismatch")
            check_ids(hosts, net["inventory"])
            current = [r["boot"] for r in net["inventory"]]
            if boots is None:
                boots = current
            require(boots == current, "machine restarted during block")
            if sources is None:
                sources = net["sources"]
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
            expected = 1000 if mode == "steady" else 1800
            require(run["scored"] == expected and run["attempts"] == expected * 3 and
                    all(x["alerts"] == expected // 10 for x in run["methods"].values()),
                    "wrong volume, decision count or alert quota")
            rows.append(run)
    overall = by_group(rows)
    slices = {}
    for name in ("steady", "surge", "A", "C"):
        slices[name] = by_group([r for r in rows if name in (r["mode"], r["arm"])])
    for i in range(3):
        slices[f"controller_{i}"] = by_group([r for r in rows if placement(r["seed"])[0] == i])
    passed = (len(overall["valid_seeds"]) == 12 and
              all(overall["comparisons"][k]["ci"][0] > 0 and
                  all(group["comparisons"][k]["mean"] > 0 for group in slices.values())
                  for k in CONTROLS))
    return dict(quorum=quorum, primary=quorum == 4, directional_screen=passed,
                scores=overall, strata=slices, sources=sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("--quorum", type=int, choices=(3, 4), default=4)
    args = parser.parse_args()
    outcome = results(args.private_output, json.loads(args.inventory.read_text()), args.quorum)
    print(json.dumps(outcome, indent=2, allow_nan=False))
