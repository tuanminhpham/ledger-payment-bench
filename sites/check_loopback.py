"""Integration test only. This runs seven Core processes on ONE Linux machine."""
import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from run_sites import SiteNetwork, measure, audit_trial, Bridge, workload
from hosts import Node
from worker import require


def pipe(_):
    # Keep the line protocol and worker lifecycle. Replace the site checks,
    # SSH transport and interface counters. No deployment records are used.
    code = ("import worker; worker.interface=lambda address: 'lo'; "
            "worker.identity=lambda address: {}; from unittest.mock import Mock; "
            "worker.counters=Mock(side_effect=[[0,0],[1,1]]); worker.serve()")
    return subprocess.Popen([sys.executable, "-u", "-c", code], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, cwd=Path(__file__).resolve().parent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--payments", action="store_true")
    parser.add_argument("--quorum", type=int, choices=(3, 4), default=4)
    args = parser.parse_args()
    require(__debug__, "checks need assertions")
    os.umask(0o077)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    with ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="one-host-")))
        stack.enter_context(patch("hosts.ssh", pipe))
        hosts = [{"address": "127.0.0.1"} for _ in range(3)]
        nodes = []
        for host in hosts[1:]:
            node = Node(host)
            stack.callback(node.stop)
            nodes.append(node)
            node.request("identify", address=host["address"])
            node.clock()
        path = folder / "local"
        n = SiteNetwork(path, "A", hosts, nodes, args.quorum)
        if args.payments:
            workload.SEEDS = (8098,)
            proof = measure(path, 8098, "A", "steady", n)
            report = audit_trial(path, proof)
            require(report["observer"]["sent"] == 3000, "wrong payment count")
            require(report["quotas"]["decisions"] == 1000, "wrong decision count")
            print("ONE-HOST TEST", report["observer"], report["quotas"]["decisions"],
                  "decisions replayed", proof["pre"], proof["post"])
        else:
            bridge = Bridge(n)
            try:
                n.start()
                print("ONE-HOST TEST", n.proof())
            finally:
                n.close()
            n.finish()


if __name__ == "__main__":
    main()
