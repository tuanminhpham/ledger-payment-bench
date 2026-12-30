"""Placement checks and a small line-oriented control channel over SSH."""
import hashlib
import ipaddress
import json
import re
import select
import subprocess
import time
from pathlib import Path

import worker
from worker import require

PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
SEEDS = tuple(range(8100, 8112))


def validate(data):
    require(data.get("isolation_verified") is True and data.get("assets_verified") is True,
            "verify private routing, firewall and physical records before running")
    items = data["hosts"]
    require(len(items) == 3, "exactly three sites")
    for host in items:
        address = ipaddress.IPv4Address(host["address"])
        require(any(address in block for block in PRIVATE), "private IPv4 address required")
        require(re.fullmatch("[a-z][a-z0-9-]{1,35}", host["region"]), "invalid region label")
        require(re.fullmatch("[a-z][a-z0-9_-]{0,30}", host["ssh_user"])
                and host["ssh_user"] != "root", "invalid service account")
        for key in ("machine", "evidence"):
            require(re.fullmatch("[a-f0-9]{64}", host[key]) and len(set(host[key])) > 1,
                    "supply the inventory digests")
    for key in ("region", "address", "machine", "evidence"):
        require(len({item[key] for item in items}) == 3, f"repeated {key}")
    return items


def placement(seed):
    require(seed in SEEDS, "unknown regional seed")
    i = seed - SEEDS[0]
    controller = i % 3
    # Balance remote ordering independently of which path receives the burst.
    remotes = [(controller + 1) % 3, (controller + 2) % 3]
    if i // 3 >= 2:
        remotes.reverse()
    return [controller] + remotes


def cell(seed, position):
    require(seed in SEEDS and position in range(4), "unknown run")
    index = ((0, 1, 3, 2)[position] + seed) % 4
    return (("steady", "A"), ("steady", "C"), ("surge", "A"), ("surge", "C"))[index]


def check_ids(items, records):
    source = hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest()
    for item, measured in zip(items, records, strict=True):
        require(all(item[k] == measured[k] for k in ("machine", "evidence", "address")),
                "host identity does not match inventory")
        require(measured["core"] == worker.CORE and measured["worker"] == source,
                "controller and workers must run the same pinned code")
        require(measured["virtualized"] is False and measured["ntp"] is True,
                "hardware or clock check failed")
    require(len({r["boot"] for r in records}) == 3, "repeated OS boot")


def ssh(host):
    args = ["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
            "-oClearAllForwardings=yes", "-oForwardAgent=no", "-oForwardX11=no",
            "-oConnectTimeout=10", "-oServerAliveInterval=15", "-oServerAliveCountMax=2",
            "-l", host["ssh_user"], host["address"],
            "python3 -u ledger-payment-bench/sites/worker.py"]
    return subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


class Node:
    def __init__(self, host):
        self.proc = ssh(host)

    def request(self, op, **fields):
        print(json.dumps(dict(op=op, **fields)), file=self.proc.stdin, flush=True)
        if not select.select([self.proc.stdout], [], [], 40)[0]:
            raise TimeoutError("worker response timed out")
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("worker closed unexpectedly")
        return json.loads(line)

    def clock(self):
        samples = []
        for _ in range(5):
            t1 = time.time_ns()
            other = self.request("clock")
            t2 = time.time_ns()
            require(t2 >= t1, "clock stepped backwards")
            samples.append((t2 - t1, other - (t1 + t2) // 2))
        rtt, offset = min(samples)
        require(abs(offset) + rtt / 2 < 500_000_000, "clock uncertainty too large")
        return dict(offset_ns=offset, rtt_ns=rtt, samples=samples)

    def stop(self):
        try:
            self.proc.stdin.close()  # EOF also instructs the worker to stop.
        except BrokenPipeError:
            pass
        try:
            self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc.stdout.close()


def window(seed, day_zero):
    """Return the two-hour UTC session reserved for this single seed."""
    from datetime import date, datetime, timedelta, timezone
    controller = placement(seed)[0]
    day = seed - SEEDS[0]
    hour = ((controller + day // 3) % 3) * 8
    start = datetime.combine(date.fromisoformat(day_zero), datetime.min.time(),
                             tzinfo=timezone.utc) + timedelta(days=day, hours=hour)
    return start, start + timedelta(hours=2)


def preflight(inventory, index):
    """Check identities and clock bounds without starting Core or sending payments."""
    sites = validate(inventory)
    hosts = [sites[i] for i in placement(SEEDS[index])]
    records = [worker.identity(hosts[0]["address"])]
    worker.interface(hosts[0]["address"])
    for host in hosts[1:]:
        node = Node(host)
        try:
            records.append(node.request("identify", address=host["address"]))
            node.clock()
        finally:
            node.stop()
    check_ids(hosts, records)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first_day", nargs="?", help="YYYY-MM-DD for the UTC plan")
    parser.add_argument("--preflight", type=Path, help="private JSON inventory")
    parser.add_argument("--controller", type=int, choices=range(3))
    args = parser.parse_args()
    if args.preflight is not None and args.controller is not None and not args.first_day:
        preflight(json.loads(args.preflight.read_text()), args.controller)
        print("Identity and clock checks passed. No payment traffic sent.")
    elif args.first_day and args.preflight is None and args.controller is None:
        for seed in SEEDS:
            begin, end = window(seed, args.first_day)
            print(seed, begin.isoformat(), "to", end.isoformat(), "controller V0 V1",
                  *placement(seed), "order", *(cell(seed, k) for k in range(4)))
    else:
        parser.error("provide a first day or --preflight INVENTORY --controller INDEX")
