"""Start one verified four-vote trial. Always use a new process per condition."""
import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess

from site_plan import (CALIBRATION, EVALUATION, ROOT, SEEDS, SITE, TRACE, cell, digest,
                       hosts, placement, provenance, require, window, worker, workload)
from physical import read_lock, score_trial

# Bind the shared network driver to the same bridge implementation as this trial.
# The network base reads VMROOT on import but this driver never uses VM paths.
os.environ.setdefault("VMROOT", str(TRACE))
import live_bridge
import distributed
import run_sites as driver
import records


def controller():
    spec = importlib.util.spec_from_file_location("trace_measure", TRACE / "measure.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for ref in (live_bridge, distributed, workload, module, records):
        require(Path(ref.__file__).resolve().parent == TRACE, "wrong experiment module")
    require(module.Bridge is live_bridge.Bridge and hasattr(module.Bridge, "snapshot"),
            "wrong trace bridge")
    require(Path(driver.__file__).resolve().parent == SITE and driver.CELLS == workload.CELLS,
            "incorrect regional driver or ledger settings")
    return module


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("position", type=int, choices=range(4))
    parser.add_argument("--variable", action="store_true")
    args = parser.parse_args()
    require(__debug__, "enable Python assertions")
    os.umask(0o077)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    root = args.private_output.resolve()
    require(not root.is_relative_to(ROOT) and not args.inventory.resolve().is_relative_to(ROOT),
            "keep private records outside the checkout")
    inventory = json.loads(args.inventory.read_text())
    sites = hosts.validate(inventory)
    require(not (args.variable and args.seed in CALIBRATION), "calibration uses flat service")
    start, end = window(args.seed, inventory["day0_utc"])
    launched = datetime.now(timezone.utc)
    require(start <= launched < end, "outside the assigned window")
    lock = read_lock(root, inventory) if args.seed in EVALUATION else None
    if lock is None:
        require(not (root / "lead-lock.json").exists(), "calibration already locked")
    leads = lock["leads"] if lock else None
    mode, arm = cell(args.seed, args.position, args.variable)
    path = root / "trials" / f"{args.seed}_{mode}_{arm}"
    require(path.resolve().is_relative_to(root) and not path.exists(), "select a fresh private path")
    if args.position or args.variable:
        m, a = cell(args.seed, (args.position-1) % 4, args.variable and args.position > 0)
        prior = root / "trials" / f"{args.seed}_{m}_{a}" / "audited.json"
        require(prior.is_file(), "complete the preceding trial first")
    subprocess.run(["sha256sum", "--quiet", "--check", "frozen.txt"], cwd=TRACE, check=True)
    sources = provenance()
    trial = controller()
    ordered = [sites[i] for i in placement(args.seed)]
    local = worker.identity(ordered[0]["address"])
    dev = worker.interface(ordered[0]["address"])
    workers = []
    try:
        for host in ordered[1:]:
            workers.append(hosts.Node(host))
        measured = [local] + [n.request("identify", address=h["address"])
                              for n, h in zip(workers, ordered[1:], strict=True)]
        hosts.check_ids(ordered, measured)
        clocks = driver.parallel(lambda node: node.clock(), workers)
        n = driver.SiteNetwork(path, arm, ordered, workers, 4)
        before = worker.counters(dev)
        result = trial.run(path, worker.BASE, args.seed, arm, mode, network=n, leads=leads)
        traffic = [b-a for a, b in zip(before, worker.counters(dev), strict=True)]
        require(min(traffic) > 0, "empty controller traffic")
    finally:
        for node in workers:
            node.stop()
    result.update(clocks=clocks, local_bytes=traffic, position=args.position,
                  launched_utc=launched.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
                  sources=sources, roles=[host["region"] for host in ordered], inventory=measured,
                  lock=digest(lock) if lock else None, quorum=4)
    (path / "site-private.json").write_text(json.dumps(result, allow_nan=False))
    observer = driver.verify_xdr.check(path)
    require(observer["successful"] == observer["sent"] == observer["unique_sources"],
            "incomplete observer audit")
    rec = records.record(path, result, leads=leads)
    require((rec["seed"], rec["mode"], rec["arm"]) == (args.seed, mode, arm), "wrong trial")
    report = score_trial(rec, args.seed in CALIBRATION, lock)
    report.update(position=args.position, network_digest=digest(result), observer=observer)
    (path / "audited.json").write_text(json.dumps(report, allow_nan=False))
    print(json.dumps(observer), flush=True)


if __name__ == "__main__":
    main()
