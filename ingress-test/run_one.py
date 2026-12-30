"""One loopback-only experiment with an out-of-process observer."""

from pathlib import Path
import sys, json, subprocess
from time import monotonic as now, sleep

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "crossover"))
from network import Net
from load import send, wait, fund_distinct, make_payment
from entry_bridge import Bridge
from readmeta import read_ledgers

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rate-test"))
from schedule import CELLS, RATE, DURATION, schedule


def monitor(root):
    with (root / "ledgers.jsonl").open("w") as out:
        for z in read_ledgers(root / "6/meta.xdr"):
            print(json.dumps(z), file=out, flush=True)


class TestNet(Net):
    def run(self, i, action):
        # Route the second submitter to validator 1. The other path stays on 0.
        if action == "new-db" and i in (0, 1, 5):
            cfg = self.dir / str(i) / "core.cfg"
            lines = cfg.read_text().splitlines()
            for k, v in enumerate(lines):
                if not v.startswith("PREFERRED_PEER_KEYS="):
                    continue
                keys = json.loads(v.split("=", 1)[1])
                if i == 0:
                    keys.remove(self.keys[5].public_key)
                if i == 1:
                    keys.append(self.keys[5].public_key)
                if i == 5:
                    keys = [self.keys[1].public_key]
                lines[k] = "PREFERRED_PEER_KEYS=" + json.dumps(keys)
            cfg.write_text("\n".join(lines) + "\n")
        return super().run(i, action)

    def routes(self):
        for target in (0, 1):
            peers = json.loads(self.get(4 + target, "peers", fullkeys="true"))[
                "authenticated_peers"
            ]
            both = (peers["inbound"] or []) + (peers["outbound"] or [])
            assert len(both) == 1
            identity = both[0]["id"]
            assert len(identity) >= 5 and self.keys[target].public_key.startswith(
                identity
            )
            assert sum(k.public_key.startswith(identity) for k in self.keys) == 1

    def get(self, i, cmd, **params):
        if cmd == "upgrades":
            params["maxtxsetsize"] = self.cap
        return super().get(i, cmd, **params)

    def reader(self):
        self.monitor = subprocess.Popen(
            [sys.executable, __file__, "monitor", str(self.dir)]
        )
        p = self.dir / "ledgers.jsonl"
        while not p.exists():
            sleep(0.005)
        with p.open() as fp:
            while self.monitor.poll() is None:
                pos = fp.tell()
                line = fp.readline()
                if not line.endswith("\n"):
                    fp.seek(pos)
                    sleep(0.002)
                    continue
                self.ledgers.append(json.loads(line))

    def close(self):
        if hasattr(self, "monitor"):
            self.monitor.terminate()
            self.monitor.wait()
        super().close()


def run(path, base, seed, arm, mode="contrast"):
    target, cap = CELLS[arm]
    n = TestNet(str(path), base, target, True)
    n.cap = cap
    b = Bridge(n)
    try:
        n.start()
        count = RATE * DURATION
        accounts = fund_distinct(n, count)
        burst = seed % 2
        original, shuffled, slots, times, phase = schedule(seed)
        assert mode in ("contrast", "identical")
        b.traces = {
            burst: original,
            1 - burst: shuffled if mode == "contrast" else original,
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
        n.routes()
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
            rate=RATE,
            duration=DURATION,
            phase=phase,
            ref=ref,
            burst=burst,
            traces=b.traces,
            start=t0,
        )
        (path / "settings.json").write_text(json.dumps(config))
        with (path / "sent.jsonl").open("w") as f:
            for tx, r in todo:
                delay = t0 + r["scheduled"] - now()
                if delay > 0:
                    sleep(delay)
                r["sent"] = now()
                r["status"] = send(n, r["node"], tx)
                r["ack"] = now()
                print(json.dumps(r), file=f, flush=True)
        wait(n, lambda: n.ledgers[-1]["t"] > t0 + DURATION + 15, timeout=45)
        state = n.state()
        n.routes()
        b.log.flush()
        (path / "end.json").write_text(
            json.dumps(dict(state=state, opened=b.opened, closed=b.closed))
        )
        print("DONE", seed, arm, mode, count, flush=True)
    finally:
        n.close()


if __name__ == "__main__":
    if sys.argv[1] == "monitor":
        monitor(Path(sys.argv[2]))
    else:
        run(
            Path(sys.argv[1]),
            int(sys.argv[2]),
            int(sys.argv[3]),
            sys.argv[4],
            *sys.argv[5:],
        )
