"""Two validator VMs plus one client/observer host on an isolated bridge."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic as now, sleep

import requests

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "transfer-test"
sys.path.insert(0, str(BASE))
from run_one import TestNet
from network import Net, parallel
import schedule

schedule.SEEDS = tuple(range(6100, 6112))
VMROOT = Path(os.environ['VMROOT'])
SHARES = [VMROOT / str(k) for k in (1, 2)]


def address(i):
    return f"10.42.0.{2+i%2}" if i < 4 else "127.0.0.1"


def until(f, timeout=24):
    limit = now() + timeout
    while now() < limit:
        if f():
            return
        sleep(.05)
    raise RuntimeError("Deadline expired during " + f.__name__)


def boots():
    ids = [hashlib.sha256(path.read_bytes().strip()).hexdigest()
           for path in (Path("/proc/sys/kernel/random/boot_id"), *(g / "BOOT" for g in SHARES))]
    assert len(set(ids)) == 3
    return ids


class Network(TestNet):
    """Validator RPC is reachable only inside the isolated network namespace."""

    def run(self, i, action):
        cfg = self.dir / str(i) / 'core.cfg'
        if action == 'new-db':
            allowed = ([j for j in range(4) if j != i] + {0:[4,6],1:[5]}.get(i, [])) if i < 4 else [{4:0,5:1,6:0}[i]]
            peers = [f"{address(j)}:{self.peer+j}" for j in range(i)] if i < 4 else [
                f"127.0.0.1:{self.peer+10+i}" if i in (4,5) else f"{address(0)}:{self.peer}"]
            mapping = dict(PREFERRED_PEERS=peers, PUBLIC_HTTP_PORT=i < 4,
                           PREFERRED_PEER_KEYS=[self.keys[j].public_key for j in allowed])
            lines = cfg.read_text().splitlines()
            for k,v in enumerate(lines):
                key = v.partition('=')[0]
                if key in mapping:
                    lines[k] = key + "=" + json.dumps(mapping[key])
            cfg.write_text("\n".join(lines)+"\n")
            if i < 4:
                root = SHARES[i%2] / str(i)
                root.mkdir(exist_ok=True)
                tmp = root / 'work.tmp'
                tmp.write_text(cfg.read_text())
                tmp.replace(root / 'core.cfg')
                return subprocess.CompletedProcess([], 0)
        assert i >= 4
        return Net.run(self, i, action)

    def get(self, i, cmd, **params):
        if cmd == 'upgrades':
            params["maxtxsetsize"] = self.cap
        r = requests.get(f'http://{address(i)}:{self.http+i}/{cmd}',params=params,timeout=4)
        r.raise_for_status()
        return r.text

    def start(self):
        import threading
        parallel(self.setup,range(7))
        threading.Thread(target=self.reader,daemon=True).start()
        for i in (4,5,6):
            self.ps.append(self.run(i, 'run'))
        def validators_ready():
            try:
                return all('ledger' in self.info(i) for i in range(4))
            except (requests.RequestException, KeyError, json.JSONDecodeError):
                # Core may expose the /info endpoint before the database is ready.
                return False
        until(validators_ready, 30)
        print("Validator RPCs on two VMs ready",flush=True)
        until(lambda: self.ledgers, 40)
        for i in range(4):
            self.get(i,'upgrades',mode='set',upgradetime='2024-01-01T00:00:00Z',protocolversion=30)
        until(lambda: self.ledgers[-1]["protocol"] == 30 and self.ledgers[-1]["max_ops"] == self.cap, 45)
        print("Synced at protocol 30",flush=True)

    def proof(self):
        self.routes()
        remote = []
        for i in range(4):
            peers = json.loads(self.get(i, "peers", fullkeys="true"))["authenticated_peers"]
            for item in (peers["outbound"] or []) + (peers["inbound"] or []):
                matched = [k for k,key in enumerate(self.keys) if key.public_key.startswith(item["id"])]
                assert len(matched) == 1
                j = matched[0]
                if j < 4 and j%2 != i%2:
                    remote.append([i,j])
        assert len(remote) >= 2
        def agreement():
            info = parallel(self.info,range(7))
            led = self.ledgers[-1]
            if all(q["ledger"]["num"] == led["seq"] and q["state"] == "Synced!" and
                   q["ledger"]["hash"] == led["ledger_hash"] for q in info):
                self.matched = dict(seq=led["seq"], hash=led["ledger_hash"],
                                    nodes=len(info), remote=remote)
                return True
            return False
        until(agreement, 10)
        return self.matched

    def finish(self):
        self.close()
        for g in SHARES:
            (g/"STOP").touch()
        until(lambda: all((v/'DONE').exists() for v in SHARES))
        counts = []
        for g in SHARES:
            start, end = ([int(x) for x in (g/k).read_text().split()] for k in ("BEFORE","AFTER"))
            delta = [b-a for a,b in zip(start[:2],end[:2])]
            assert min(delta) > 0
            counts.append(delta)
        for i in range(4):
            (SHARES[i%2]/str(i)/"core.cfg").unlink()
        for g in SHARES:
            (g/"STOP").unlink()
        until(lambda: all((v/'READY').exists() and not (v/'DONE').exists() for v in SHARES))
        return counts


def smoke(base):
    n = Network(f"trials/check-{base}",base,4500,True)
    from live_bridge import Bridge
    n.cap = 900
    bridge = Bridge(n)
    n.start()
    print("Quorum check",n.proof(),flush=True)
    print("Guest byte counts",n.finish(),flush=True)


if __name__ == "__main__":
    assert __debug__ and len(boots()) == 3
    for base in (25100,25200):
        smoke(base)
