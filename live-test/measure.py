"""Run live alerts on the dispatching host without feedback to Core."""
import json
import sys
import threading
from time import monotonic as now, sleep
from pathlib import Path

from distributed import Network, SHARES, boots
from live_bridge import Bridge
from load import send, wait, fund_distinct, make_payment
from schedule import CELLS, RATES, DURATION, schedule
from online import Policy


class Live(Network):
    lock = threading.Lock()

    def reader(self):
        import subprocess
        from distributed import BASE
        self.monitor = subprocess.Popen(
            [sys.executable, str(BASE/"run_one.py"), "monitor", str(self.dir)])
        p = self.dir / "ledgers.jsonl"
        while not p.exists():
            sleep(.005)
        with p.open() as fp:
            while self.monitor.poll() is None:
                pos = fp.tell()
                line = fp.readline()
                if not line.endswith("\n"):
                    fp.seek(pos)
                    sleep(.002)
                    continue
                ledger = json.loads(line)
                with self.lock:
                    ledger["ready"] = now()
                    self.ledgers.append(ledger)


def run(path, base, seed, arm, mode):
    target, cap = CELLS[arm]
    n = Live(str(path), base, target, True)
    n.cap = cap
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
    finally:
        traffic = n.finish()
    summary = dict(seed=seed, mode=mode, arm=arm, boots=boots(), pre=pre, post=post,
                   traffic=traffic, frames=frames,
                   clock=[list(map(int,(g/"CLOCK").read_text().split())) for g in SHARES],
                   kernel=[(g/"KERNEL").read_text().strip() for g in SHARES])
    (path/"network.json").write_text(json.dumps(summary))
    print("Verified both validator groups",seed,arm,mode,count,flush=True)



if __name__ == "__main__":
    seed, k = map(int,sys.argv[1:])
    assert __debug__ and 6100 <= seed <= 6111 and 0 <= k < 4
    # Balanced Latin square: each condition appears once in each position
    # per four blocks and each ordered carryover occurs equally often.
    mode, arm = (("steady","A"),("steady","C"),("surge","A"),("surge","C"))[
        ((0,1,3,2)[k] + seed) % 4]
    run(Path("trials")/f"{seed}_{mode}_{arm}", 16000+500*(seed-6100)+100*k, seed, arm, mode)
