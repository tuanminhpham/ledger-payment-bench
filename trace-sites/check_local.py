"""Exercise the three-site driver on a single isolated host. No physical-site evidence."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

from run_trace import controller, driver, worker, workload, hosts, records, require
from physical import LEADS, METHODS, score_trial
from check_loopback import pipe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variable", action="store_true")
    args = parser.parse_args()
    require(__debug__, "enable Python assertions")
    os.umask(0o077)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    seed, arm, mode = (9491, "C", "wavevar") if args.variable else (9490, "A", "spike")
    leads = {"1000": .56, "900": .64}   # fixtures to exercise external lead overrides
    trial = controller()
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="local-trace-")))
        stack.enter_context(patch("hosts.ssh", pipe))
        stack.enter_context(patch.object(workload, "SITES", (seed,)))
        local = [{"address": "127.0.0.1"} for _ in range(3)]
        nodes = []
        for host in local[1:]:
            node = hosts.Node(host)
            stack.callback(node.stop)
            nodes.append(node)
            node.request("identify", address=host["address"])
            node.clock()
        path = folder / "one-host"
        n = driver.SiteNetwork(path, arm, local, nodes, 4)
        result = trial.run(path, worker.BASE, seed, arm, mode, network=n, leads=leads)
        observer = driver.verify_xdr.check(path)
        require(observer["successful"] == observer["sent"] == observer["unique_sources"]
                == workload.RATES[mode]*30, "incomplete test")
        r = records.record(path, result, leads=leads)
        report = score_trial(r, not args.variable, dict(leads=leads))
        if not args.variable:
            require(report["hits"]["fixed"] == report["grid"][LEADS.index(leads["1000"])],
                    "calibration and live selections disagree")
        print("LOCAL TEST", json.dumps(dict(scope="Single host with local pipes and mock identity",
              seed=seed, arm=arm, mode=mode, observer=observer, before=result["pre"],
              after=result["post"], snapshots=len(r["slots"]),
              replayed_choices=len(r["slots"])*len(METHODS))), flush=True)


if __name__ == "__main__":
    main()
