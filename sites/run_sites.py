"""One regional trial. Run each condition in a fresh controller process."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from time import monotonic as now, sleep

import worker
from worker import require
from hosts import SEEDS, Node, cell, check_ids, placement, validate, window

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# distributed.py defines its VM-specific constants during import. SiteNetwork
# overrides setup, RPC, validation and teardown. No shared VM files are used.
os.environ.setdefault("VMROOT", str(HERE))
sys.path.insert(0, str(ROOT / "pacing-test"))
from measure import Live, Bridge, Policy
from distributed import until
from network import Net, parallel
from load import send, wait, fund_distinct, make_payment
import schedule as workload
from schedule import CELLS, RATES, DURATION, schedule
sys.path.insert(0, str(ROOT / "transfer-test"))
import verify_xdr
import collect
sys.path.insert(0, str(ROOT / "pacing-test"))
import analyze
import replay

workload.SEEDS = SEEDS


class SiteNetwork(Live):
    def __init__(self, path, arm, hosts, workers, quorum):
        target, cap = CELLS[arm]
        super().__init__(str(path), worker.BASE, target, True)
        require(quorum in (3, 4), "unknown quorum")
        self.cap = cap
        self.quorum = quorum
        self.servers = workers
        self.ingress = [h["address"] for h in hosts[1:]]
        self.before = [None, None]

    def run(self, i, action):
        if action == "new-db":
            cfg = self.dir / str(i) / "core.cfg"
            allowed = ([j for j in range(4) if i != j] + {0: [4, 6], 1: [5]}.get(i, [])
                       if i < 4 else [{4: 0, 5: 1, 6: 0}[i]])
            ips = self.ingress + ["127.0.0.1"] * 2
            if i < 4:
                peers = [f"{ips[j]}:{self.peer+j}" for j in range(i)]
            elif i == 6:
                peers = [f"{ips[0]}:{self.peer}"]
            else:
                peers = [f"127.0.0.1:{self.peer+10+i}"]
            overrides = dict(PREFERRED_PEERS=peers, PUBLIC_HTTP_PORT=False,
                             THRESHOLD_PERCENT=100 if self.quorum == 4 else 67,
                             PREFERRED_PEER_KEYS=[self.keys[j].public_key for j in allowed])
            lines = cfg.read_text().splitlines()
            for k, line in enumerate(lines):
                key = line.partition("=")[0]
                if key in overrides:
                    lines[k] = key + "=" + json.dumps(overrides.pop(key))
            require(not overrides, "missing config setting")
            cfg.write_text("\n".join(lines)+"\n")
            if i < 2:
                self.before[i] = self.servers[i].request("start", index=i, config=cfg.read_text())
                return subprocess.CompletedProcess([], 0)
        require(i >= 2, "remote process must be managed by a worker")
        return Net.run(self, i, action)

    def get(self, i, cmd, **params):
        if cmd == "upgrades":
            params["maxtxsetsize"] = self.cap
        if i >= 2:
            return Net.get(self, i, cmd, **params)
        result = self.servers[i].request("get", route=cmd, params=params)
        if result is None:
            raise ConnectionError("worker's loopback API not yet ready")
        return result

    def start(self):
        parallel(self.setup, range(7))
        threading.Thread(target=self.reader, daemon=True).start()
        for i in range(2, 7):
            self.ps.append(self.run(i, "run"))

        def ready():
            try:
                return all("ledger" in info for info in parallel(self.info, range(7)))
            except (OSError, KeyError, json.JSONDecodeError):
                return False

        until(ready, 45)
        until(lambda: self.ledgers, 60)
        parallel(lambda i: self.get(i, "upgrades", mode="set", protocolversion=30,
                                    upgradetime="2024-01-01T00:00:00Z"), range(4))
        until(lambda: self.ledgers[-1]["protocol"] == 30 and
              self.ledgers[-1]["max_ops"] == self.cap, 60)

    def proof(self):
        self.routes()

        def links(i):
            peers = json.loads(self.get(i, "peers", fullkeys="true"))["authenticated_peers"]
            values = (peers["outbound"] or []) + (peers["inbound"] or [])
            targets = []
            for item in values:
                matches = [j for j, key in enumerate(self.keys)
                           if key.public_key.startswith(item["id"])]
                require(len(matches) == 1, "unknown remote key")
                if matches[0] < 4:
                    targets.append(matches[0])
            require(set(targets) == set(range(4)) - {i}, "validator mesh incomplete")
            return sorted(targets)

        mesh = parallel(links, range(4))

        def agreed():
            info = parallel(self.info, range(7))
            latest = self.ledgers[-1]
            if all(s["state"] == "Synced!" and s["ledger"]["num"] == latest["seq"]
                   and s["ledger"]["hash"] == latest["ledger_hash"] for s in info):
                self.match = dict(seq=latest["seq"], hash=latest["ledger_hash"],
                                  nodes=7, peers=mesh, quorum=self.quorum)
                return True
            return False

        until(agreed, 25)
        return self.match

    def finish(self):
        self.close()
        totals = parallel(lambda x: x.request("stop"), self.servers)
        changes = [[b-a for a, b in zip(before, after, strict=True)]
                   for before, after in zip(self.before, totals, strict=True)]
        require(all(min(x) > 0 for x in changes), "empty remote interface counters")
        return changes


def measure(path, seed, arm, mode, n):
    """Same routing, schedule, observation and policy API as the local trial."""
    base, target, cap = n.http, n.ms, n.cap
    b = Bridge(n)
    policy = Policy(cap, RATES[mode])
    try:
        n.start()
        rate = RATES[mode]
        count = rate * DURATION
        accounts = fund_distinct(n, count)
        burst = seed % 2
        original, shuffled, slots, times, phase = schedule(seed, mode)
        b.traces = {
            burst: original,
            1 - burst: shuffled,
        }
        todo = []
        for index, node in enumerate(slots):
            a = 2 * (index // 2) + node
            tx = make_payment(n, accounts[a])
            todo.append(
                (
                    tx,
                    dict(
                        index=index,
                        node=node + 4,
                        path="burst" if node == burst else "shuffle",
                        scheduled=times[index],
                        hash=tx.hash_hex(),
                        account=a,
                    ),
                )
            )
        assert all(x[3] == "Synced!" for x in n.state())
        pre = n.proof()
        before = n.ledgers[-1]["seq"]
        wait(n, lambda: n.ledgers[-1]["seq"] > before)
        ref = n.ledgers[-1]
        assert ref["protocol"] == 30 and ref["max_ops"] == cap
        t0 = ref["t"] + phase
        b.end = t0 + DURATION + 10
        b.start = t0
        config = dict(
            base=base,
            target=target,
            arm=arm,
            cap=cap,
            seed=seed,
            mode=mode,
            entry_validators=[0, 1],
            authenticated=[True, True],
            rate=rate,
            duration=DURATION,
            phase=phase,
            ref=ref,
            burst=burst,
            traces=b.traces,
            start=t0,
        )
        (path / "settings.json").write_text(json.dumps(config))
        with (path / "sent.jsonl").open("w") as f, (path / "decisions.jsonl").open("w") as out:
            for tx, r in todo:
                delay = t0 + r["scheduled"] - now()
                if delay > 0:
                    sleep(delay)
                with n.lock:
                    prefix = n.ledgers.copy()
                    r["sent"] = now()
                r["status"] = send(n, r["node"], tx)
                r["ack"] = now()
                decision = policy.observe(r["sent"], prefix)
                if decision is not None:
                    assert r['index'] == decision['index']
                    record = dict(seed=seed, mode=mode, arm=arm, **decision)
                    print(json.dumps(record, separators=(',',':')), file=out, flush=True)
                print(json.dumps(r), file=f, flush=True)
        wait(n, lambda: n.ledgers[-1]["t"] > t0 + DURATION + 15, timeout=45)
        state = n.state()
        post = n.proof()
        b.log.flush()
        (path / "end.json").write_text(
            json.dumps(dict(state=state, opened=b.opened, closed=b.closed))
        )
        frames = [[z["t"], z["ready"], len(z["txs"])] for z in n.ledgers
                  if z["t"] >= t0 and z["txs"]]
        assert post["seq"] > pre["seq"]
    except BaseException:
        n.close()
        raise
    traffic = n.finish()
    return dict(seed=seed, mode=mode, arm=arm, pre=pre, post=post, remote_bytes=traffic,
                frames=frames, quorum=n.quorum)


def audit_trial(path, network):
    """Re-decode XDR and replay all credit decisions from timestamped records."""
    observer = verify_xdr.check(path)
    key = network["seed"], network["mode"], network["arm"]
    rows, diagnostic = collect.audit(path)
    decisions = collect.lines(path / "decisions.jsonl")
    require(all((d["seed"], d["mode"], d["arm"]) == key for d in decisions),
            "decision log does not match this trial")
    quotas = replay.replay(key, rows, decisions, network["frames"])
    record = dict(observer=observer, timing=diagnostic, quorum=network["quorum"], quotas=quotas)
    if observer["successful"] != observer["sent"]:
        record["status"] = "incomplete, inspect before analysis"
        (path / "incomplete.json").write_text(json.dumps(record))
        raise ValueError("incomplete payments, see the observer report")
    converted = [dict({k: str(v) for k, v in row.items()}, mode=key[1], arm=key[2],
                      cap=str(CELLS[key[2]][1])) for row in rows]
    report, _, _ = analyze.assess(key, converted, decisions, set())
    return dict(record, outcomes=report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("position", type=int, choices=range(4))
    parser.add_argument("--quorum", type=int, choices=(3, 4), default=4)
    args = parser.parse_args()
    require(__debug__, "disable -O for the audit checks")
    os.umask(0o077)
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    require(not args.private_output.resolve().is_relative_to(ROOT)
            and not args.inventory.resolve().is_relative_to(ROOT),
            "keep private files outside the repository")
    inventory = json.loads(args.inventory.read_text())
    sites = validate(inventory)
    start, end = window(args.seed, inventory["day0_utc"])
    launched = datetime.now(timezone.utc)
    require(start <= launched < end, "run outside its reserved site-day window")
    subprocess.run(["sha256sum", "--quiet", "--check", "frozen.txt"],
                   cwd=ROOT / "pacing-test", check=True)
    sources = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
               for p in [HERE / "run_sites.py", HERE / "worker.py", HERE / "hosts.py",
                         ROOT / "pacing-test/frozen.txt"]}
    hosts = [sites[i] for i in placement(args.seed)]
    mode, arm = cell(args.seed, args.position)
    directory = args.private_output.resolve() / f"q{args.quorum}" / "trials"
    path = directory / f"{args.seed}_{mode}_{arm}"
    require(not path.exists(), "choose a fresh trial directory")
    local = worker.identity(hosts[0]["address"])
    dev = worker.interface(hosts[0]["address"])
    workers = []
    try:
        for host in hosts[1:]:
            workers.append(Node(host))
        measured = [local] + [node.request("identify", address=host["address"])
                              for node, host in zip(workers, hosts[1:], strict=True)]
        check_ids(hosts, measured)
        clocks = parallel(lambda node: node.clock(), workers)
        n = SiteNetwork(path, arm, hosts, workers, args.quorum)
        before = worker.counters(dev)
        network = measure(path, args.seed, arm, mode, n)
        traffic = [b-a for a, b in zip(before, worker.counters(dev), strict=True)]
        require(min(traffic) > 0, "empty controller traffic")
    finally:
        for node in workers:
            node.stop()
    network.update(clocks=clocks, local_bytes=traffic, position=args.position,
                   launched_utc=launched.isoformat(), ended_utc=datetime.now(timezone.utc).isoformat(),
                   sources=sources,
                   roles=[host["region"] for host in hosts], inventory=measured)
    (path / "site-private.json").write_text(json.dumps(network))
    report = audit_trial(path, network)
    report["position"] = args.position
    (path / "audited.json").write_text(json.dumps(report))
    print(json.dumps(report["observer"]), flush=True)


if __name__ == "__main__":
    main()
