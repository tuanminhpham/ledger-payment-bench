"""Offline fixtures. Never start a Core process, access SSH or read host identifiers."""
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from site_plan import cell, SEEDS, placement, window, worker, provenance, workload
from regional_summary import results, METHODS, by_group


def digest(name):
    return hashlib.sha256(name.encode()).hexdigest()


class Plan(unittest.TestCase):
    def test_rotation(self):
        for controller in range(3):
            days = [s for s in SEEDS if placement(s)[0] == controller]
            self.assertEqual(len(days), 4)
            self.assertEqual({window(s, "2030-01-01")[0].hour for s in days}, {0, 8, 16})
            for k in range(4):
                self.assertEqual(len({cell(s, k) for s in days}), 4)
            for other in set(range(3)) - {controller}:
                self.assertEqual(sum(placement(s)[1] == other for s in days), 2)
                self.assertEqual(sum(placement(s)[1+s % 2] == other for s in days), 2)

    def test_four_fresh_runs(self):
        n = 0
        for seed in SEEDS:
            self.assertEqual({cell(seed, i) for i in range(4)},
                             {(m, a) for m in ("flash", "train") for a in "AC"})
            for mode in ("flash", "train"):
                *_, slots, sends, phase = workload.schedule(seed, mode)
                self.assertEqual(len(slots), len(sends))
                self.assertEqual(len(sends), 30 * workload.RATES[mode])
                self.assertEqual(sum(x < 10 for x in sends), 10 * workload.RATES[mode])
                n += 2 * len(sends)
        self.assertEqual(n, 252000)

    def test_unknown(self):
        for s, pos in [(9100, 2), (8108, 1), (9200, 4), (9212, 0)]:
            with self.assertRaises(ValueError):
                cell(s, pos)


class RegionalAudit(unittest.TestCase):
    def setUp(self):
        items = [
            dict(region=f"site-{i}", address=f"10.0.4.{i+2}", ssh_user="bench",
                 machine=digest("m"+str(i)), evidence=digest("e"+str(i))) for i in range(3)]
        self.inventory = dict(hosts=items, isolation_verified=True, assets_verified=True,
                              day0_utc="2030-01-01")
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        self.root = Path(fixture.name)
        records = [
            dict(row, boot=digest(str(i)), core=worker.CORE, virtualized=False, ntp=True,
                 worker=hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest())
            for i, row in enumerate(items)]
        for seed in SEEDS:
            order = [records[j] for j in placement(seed)]
            start, _ = window(seed, self.inventory["day0_utc"])
            peers = [[j for j in range(4) if j != i] for i in range(4)]
            for position in range(4):
                mode, arm = cell(seed, position)
                path = self.root / "q4" / "trials" / f"{seed}_{mode}_{arm}"
                path.mkdir(parents=True)
                begin = start + timedelta(minutes=position * 3)
                net = dict(seed=seed, position=position, mode=mode, arm=arm, inventory=order,
                           roles=[r["region"] for r in order], sources=provenance(),
                           quorum=4, clocks=[dict(offset_ns=0, rtt_ns=1)] * 2,
                           local_bytes=[1, 1], remote_bytes=[[1, 1], [1, 1]],
                           pre=dict(seq=1, quorum=4, peers=peers, nodes=7),
                           post=dict(seq=2, quorum=4, peers=peers, nodes=7),
                           launched_utc=begin.isoformat(),
                           ended_utc=(begin + timedelta(minutes=2)).isoformat())
                (path / "site-private.json").write_text(json.dumps(net))
                n = workload.RATES[mode]*10
                metrics = {}
                for name in METHODS:
                    tp = 1 + (seed%3 if name == "burst" else 0)
                    metrics[name] = dict(alerts=n//10, tp=tp, fp=n//10-tp, fn=4-tp,
                                         before_receipt=n//10, tp_before=tp, forced=0,
                                         forced_drain=0, forced_expiry=0, forced_tp=0,
                                         early_recall_pct=25*tp, recall_pct=25*tp,
                                         tp_250ms=1, recall_250ms_pct=25,
                                         precision_pct=100*tp/(n//10))
                run = dict(seed=seed, mode=mode, arm=arm, events=4, attempts=3*n,
                           scored=n, methods=metrics)
                audit = dict(position=position, quorum=4, outcomes=run,
                             observer=dict(successful=3*n, sent=3*n),
                             quotas=dict(decisions=n, **dict.fromkeys(METHODS, n//10)))
                (path / "audited.json").write_text(json.dumps(audit))
        self.last = path

    def test_summary(self):
        data = results(self.root, self.inventory, 4)
        self.assertTrue(data["descriptive_only"])
        self.assertEqual(data["scores"]["scored"], 84000)
        self.assertEqual(len(data["strata"]["controller_2"]["valid_seeds"]), 4)
        self.assertEqual(data["scores"]["comparisons"]["pulse"]["mean"], 25)
        self.assertNotIn("10.0.4.", json.dumps(data, allow_nan=False))

    def test_fail_closed(self):
        p = self.last / "site-private.json"
        body = p.read_text()
        for change in (dict(quorum=3), dict(position=0), dict(sources={}), dict(clocks=[]),
                       dict(remote_bytes=[]), dict(local_bytes=[0, 0]), dict(roles=[])):
            p.write_text(json.dumps({**json.loads(body), **change}))
            with self.assertRaises(ValueError):
                results(self.root, self.inventory, 4)
        p.write_text(body)
        q = self.last / "audited.json"
        audit = json.loads(q.read_text())
        audit["outcomes"]["methods"]["pulse"]["alerts"] += 1
        q.write_text(json.dumps(audit))
        with self.assertRaises(ValueError):
            results(self.root, self.inventory, 4)
        q.unlink()
        with self.assertRaises(FileNotFoundError):
            results(self.root, self.inventory, 4)


class PolicyExchange(unittest.TestCase):
    def test_unplanned_dispatch(self):
        import run_burst as runner
        runner.configure()
        seed = SEEDS[-1]
        mode, arm = cell(seed, 0)
        a, b, slots, times, phase = workload.schedule(seed, mode)
        target, cap = workload.CELLS[arm]
        cfg = dict(seed=seed, mode=mode, arm=arm, target=target, cap=cap,
                   duration=30, rate=workload.RATES[mode], phase=phase, burst=seed % 2,
                   traces={str(seed % 2): a, str(1-seed % 2): b})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/"settings.json").write_text(json.dumps(cfg))
            stream = root/"sent.jsonl"
            stream.write_text("".join(json.dumps(dict(node=4+n, scheduled=t)) + "\n"
                                      for n,t in zip(slots, times, strict=True)))
            runner.verify_plan(root, seed, mode, arm)
            cfg["burst"] = 1-cfg["burst"]
            (root/"settings.json").write_text(json.dumps(cfg))
            with self.assertRaises(ValueError):
                runner.verify_plan(root, seed, mode, arm)

    def test_refuse_before_network(self):
        import run_burst as runner
        args = ["run_burst.py", str(runner.ROOT/"inventory"), str(runner.ROOT/"results"),
                str(SEEDS[0]), "0"]
        with patch("sys.argv", args), patch("hosts.ssh") as network:
            with self.assertRaisesRegex(ValueError, "keep private"):
                runner.main()
            network.assert_not_called()

    def test_policy_and_replay(self):
        # Requires the controller Python dependencies but no Core binary.
        import run_burst as runner
        runner.configure()
        driver = runner.driver
        self.assertEqual(set(driver.replay.METHODS), set(METHODS))
        self.assertIs(driver.analyze.by_group, by_group)
        seed = SEEDS[0]
        for k in range(4):
            mode, arm = cell(seed, k)
            rate, cap = driver.RATES[mode], driver.CELLS[arm][1]
            policy = driver.Policy(cap, rate)
            _, _, _, times, _ = driver.schedule(seed, mode)
            stamps = [100+t for t in times]
            attempts, frames, decisions = [], [], []
            with patch("online.monotonic", new=lambda: sent+.0001):
                for j, sent in enumerate(stamps):
                    if j and j % 600 == 0:
                        frames.append((sent-.001, sent-.0005, 600))
                    attempts.append(dict(index=j, sent=sent, observed=0.))
                    d = policy.observe(sent, [{"t": t, "ready": ready, "txs": range(n)}
                                              for t, ready, n in frames])
                    if d is not None:
                        decisions.append(d)
            frames.append((sent+1., sent+1.1, len(stamps)-len(frames)*600))
            for j, r in enumerate(attempts):
                r["observed"] = frames[j//600][0]
            tally = driver.replay.replay((seed, mode, arm), attempts, decisions, frames)
            self.assertEqual({tally[name] for name in METHODS}, {rate})


if __name__ == "__main__":
    unittest.main()
