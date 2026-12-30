"""Run one burst trial in a fresh, standalone controller process."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess

from site_plan import (SEEDS, ROOT, SITE, BURST, workload, window, placement, cell,
                       hosts, worker, require, provenance)

# Resolve the burst modules before the shared controller adds the older
# experiment's directory. Reject accidental cross-imports in reused processes.
os.environ.setdefault("VMROOT", str(BURST))
import analyze_results
import measure
import online
import replay
import run_sites as driver


def configure():
    for module in (workload, measure, online, replay, analyze_results):
        require(Path(module.__file__).resolve().parent == BURST, "wrong experiment module")
    require(Path(driver.__file__).resolve().parent == SITE, "wrong regional controller")
    require(driver.Policy is online.Policy and replay.Policy is online.Policy and
            set(online.METHODS) == set(analyze_results.METHODS) and
            set(online.LIMITS.values()) == {10}, "inconsistent alert policies")
    require(driver.CELLS == workload.CELLS and driver.DURATION == workload.DURATION,
            "regional and burst timing settings differ")
    # Keep the shared network lifecycle, observer audit and SSH checks intact.
    # The controller alternates the burst delay path by seed parity, as in sites.
    driver.RATES = workload.RATES
    driver.schedule = workload.schedule
    driver.analyze = analyze_results
    driver.replay = replay


def verify_plan(path, seed, mode, arm):
    """Check the recorded stream against the day, load and ingress plan."""
    cfg = json.loads((path / "settings.json").read_text())
    original, shuffled, slots, times, phase = workload.schedule(seed, mode)
    require((cfg["seed"], cfg["mode"], cfg["arm"]) == (seed, mode, arm), "run ID changed")
    require((cfg["target"], cfg["cap"]) == workload.CELLS[arm] and
            cfg["duration"] == workload.DURATION and cfg["rate"] == workload.RATES[mode] and
            cfg["phase"] == phase and cfg["burst"] == seed % 2, "wrong trial settings")
    require(cfg["traces"] == {str(seed % 2): original, str(1 - seed % 2): shuffled},
            "trace differs from plan")
    with (path / "sent.jsonl").open() as stream:
        for row, slot, t in zip(map(json.loads, stream), slots, times, strict=True):
            require(row["node"] == 4 + slot and row["scheduled"] == t,
                    "unplanned dispatch order or timing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("position", type=int, choices=range(4))
    parser.add_argument("--quorum", type=int, choices=(3, 4), default=4)
    args = parser.parse_args()
    configure()
    require(__debug__, "disable -O for the audit checks")
    os.umask(0o077)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    require(not args.private_output.resolve().is_relative_to(ROOT)
            and not args.inventory.resolve().is_relative_to(ROOT),
            "keep private files outside the repository")
    inventory = json.loads(args.inventory.read_text())
    sites = hosts.validate(inventory)
    start, end = window(args.seed, inventory["day0_utc"])
    launched = datetime.now(timezone.utc)
    require(start <= launched < end, "run outside its reserved site-day window")
    subprocess.run(["sha256sum", "--quiet", "--check", "frozen.txt"],
                   cwd=BURST, check=True)
    sources = provenance()
    ordered = [sites[i] for i in placement(args.seed)]
    mode, arm = cell(args.seed, args.position)
    directory = args.private_output.resolve() / f"q{args.quorum}" / "trials"
    path = directory / f"{args.seed}_{mode}_{arm}"
    require(path.resolve().is_relative_to(args.private_output.resolve()),
            "trial path leaves the private output directory")
    require(not path.exists(), "choose a fresh trial directory")
    local = worker.identity(ordered[0]["address"])
    dev = worker.interface(ordered[0]["address"])
    workers = []
    try:
        for host in ordered[1:]:
            workers.append(hosts.Node(host))
        measured = [local] + [node.request("identify", address=host["address"])
                              for node, host in zip(workers, ordered[1:], strict=True)]
        hosts.check_ids(ordered, measured)
        clocks = driver.parallel(lambda node: node.clock(), workers)
        n = driver.SiteNetwork(path, arm, ordered, workers, args.quorum)
        before = worker.counters(dev)
        network = driver.measure(path, args.seed, arm, mode, n)
        traffic = [b-a for a, b in zip(before, worker.counters(dev), strict=True)]
        require(min(traffic) > 0, "empty controller traffic")
    finally:
        for node in workers:
            node.stop()
    network.update(clocks=clocks, local_bytes=traffic, position=args.position,
                   launched_utc=launched.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
                   sources=sources,
                   roles=[host["region"] for host in ordered], inventory=measured)
    (path / "site-private.json").write_text(json.dumps(network))
    verify_plan(path, args.seed, mode, arm)
    report = driver.audit_trial(path, network)
    report["position"] = args.position
    (path / "audited.json").write_text(json.dumps(report))
    print(json.dumps(report["observer"]), flush=True)


if __name__ == "__main__":
    main()
