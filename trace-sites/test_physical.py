"""Synthetic fixtures only. No SSH, machine inspection, Core processes or network calls."""
from datetime import date, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from site_plan import (CALIBRATION, EVALUATION, SEEDS, cell, digest, placement, provenance,
                       window, worker, workload)
from physical import LEADS, METHODS, TRAINING_RATE, check_lock, flat_risk_choices, freeze, score_trial, scores
from records import replay
from service import Buffer

DAY = "2030-01-01"


def inventory():
    hosts = [dict(region=f"site-{i}", address=f"10.0.4.{2+i}", ssh_user="bench",
                  machine=digest(["m", i]), evidence=digest(["e", i])) for i in range(3)]
    return dict(hosts=hosts, assets_verified=True, isolation_verified=True, day0_utc=DAY)


class Schedule(unittest.TestCase):
    def test_rotation(self):
        self.assertEqual(SEEDS, workload.SITES)
        for i, day in enumerate(SEEDS):
            start, end = window(day, DAY)
            self.assertEqual(start.date(), date.fromisoformat(DAY) + timedelta(days=i))
            self.assertEqual(end-start, timedelta(hours=2))
            self.assertEqual({cell(day, k) for k in range(4)},
                             {(m, a) for m in ("spike", "wave") for a in "AC"})
        for group in (CALIBRATION, EVALUATION):
            for controller in range(3):
                days = [s for s in group if placement(s)[0] == controller]
                self.assertEqual(len(days), len(group)//3)
                self.assertEqual({window(s, DAY)[0].hour for s in days}, {0, 8, 16})
                for k in range(4):
                    self.assertEqual(len({cell(s, k) for s in days}), 4)
                for other in set(range(3)) - {controller}:
                    self.assertEqual(sum(placement(s)[1] == other for s in days), len(days)//2)
                    self.assertEqual(sum(placement(s)[1 + workload.burst_entry(s)] == other
                                         for s in days), len(days)//2)

    def test_timing(self):
        for seed in SEEDS:
            for mode in ("spike", "wave"):
                _, _, _, times, _ = workload.schedule(seed, mode)
                self.assertEqual(len(times), 30*workload.RATES[mode])
                self.assertEqual(sum(t < 10 for t in times), len(times)//3)
                self.assertEqual(workload.schedule(seed, mode), workload.schedule(seed, mode+"var"))
                self.assertEqual(workload.service(seed, mode), [5]*100)
                self.assertEqual(set(workload.service(seed, mode+"var")), {2, 8})

    def test_unplanned_day(self):
        for s in (9399, 9436, 9300):
            with self.assertRaises(ValueError):
                window(s, DAY)


def stream(mode, arm, lead):
    """Use invented receipts, shuffled delays and one deliberate split every fifth pair."""
    seed = EVALUATION[0]
    cap = workload.CELLS[arm][1]
    times = [100 + t for t in workload.schedule(seed, mode)[3]]
    counts, pairs = {}, []
    for j, (a, b) in enumerate(zip(times[::2], times[1::2], strict=True)):
        k = int((b-100)//4)
        t = k + int(j % 5 == 0)
        counts[k] = counts.get(k, 0)+1
        counts[t] = counts.get(t, 0)+1
        pairs.append([a, k, b, t])
    frames = [(104+4*k, 104.1+4*k, counts[k]) for k in sorted(counts)]
    ticks = []
    previous = 110.
    leads = {"900": lead, "1000": lead}
    buf = Buffer(cap, workload.RATES[mode] * 5, leads)
    for hz in workload.service(seed, mode):
        tick = previous + 1/hz + .00001
        while buf.last+1 < len(pairs) and pairs[buf.last+1][2] <= tick:
            a, _, b, _ = pairs[buf.last+1]
            visible = [f for f in frames if f[0] < b-.1 and f[1] <= b]
            buf.add(buf.last+1, a, b, visible)
        picked = buf.take(tick, hz)
        previous = tick+.0001
        ticks.append([hz, tick, buf.last, previous, 0, 0, 0, 0, *picked.values()])
    r = dict(seed=seed, mode=mode, arm=arm, slots=ticks, pairs=pairs, frames=frames, start=100.)
    replay(r, leads)
    return r


class Trial(unittest.TestCase):
    def test_replay_and_grid(self):
        for index, arm in [(0, "A"), (25, "C"), (70, "C")]:
            r = stream("spike", arm, LEADS[index])
            trial = score_trial(r, True)
            self.assertEqual(trial["hits"]["fixed"], trial["grid"][index])
            self.assertEqual(trial["scored"], 1800)
            self.assertGreater(trial["events"], 0)
        r = stream("wavevar", "C", .70)
        lock = dict(leads={"900": .70, "1000": .70})
        final = score_trial(r, False, lock)
        self.assertNotIn("grid", final)
        self.assertIn("flat_risk", final["hits"])
        with self.assertRaises(ValueError):
            score_trial(r, True)
        r["slots"][-1][8] = -99
        with self.assertRaises(AssertionError):
            replay(r, {"900": .70, "1000": .70})

    def test_matched_risk_control(self):
        lock = dict(leads={"900": .76})
        with patch("rank.probability", return_value=TRAINING_RATE):
            r = stream("wavevar", "C", .76)
        self.assertEqual(list(flat_risk_choices(r, lock)),
                         [slot[8 + METHODS.index("learned")] for slot in r["slots"]])

    def test_private_paths(self):
        import run_trace
        self.assertIs(run_trace.controller().Bridge, run_trace.live_bridge.Bridge)
        args = ["run_trace.py", str(run_trace.ROOT/"inventory"), str(run_trace.ROOT/"results"),
                str(SEEDS[0]), "0"]
        with patch("sys.argv", args), patch("hosts.ssh") as ssh, patch("worker.identity") as identity:
            with self.assertRaisesRegex(ValueError, "keep private"):
                run_trace.main()
            ssh.assert_not_called()
            identity.assert_not_called()


class Campaign(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inv = inventory()
        self.nodes = [dict(row, boot=digest(["boot", i]), virtualized=False, ntp=True,
                           core=worker.CORE, worker=provenance()["sites/worker.py"])
                      for i, row in enumerate(self.inv["hosts"])]
        self.now = window(CALIBRATION[-1], DAY)[1]
        self.last = self.stage(CALIBRATION)

    def stage(self, keys, lock=None, variable=False):
        for day in keys:
            start, _ = window(day, DAY)
            order = [self.nodes[i] for i in placement(day)]
            peers = [[j for j in range(4) if j != i] for i in range(4)]
            for pos in range(4):
                mode, arm = cell(day, pos, variable)
                p = self.root / "trials" / f"{day}_{mode}_{arm}"
                p.mkdir(parents=True)
                begin = start+timedelta(minutes=5*pos+30*variable)
                net = dict(seed=day, mode=mode, arm=arm, inventory=order, position=pos,
                           roles=[r["region"] for r in order], sources=provenance(),
                           lock=digest(lock) if lock else None, quorum=4,
                           clocks=[dict(offset_ns=0, rtt_ns=1)]*2,
                           local_bytes=[1, 1], traffic=[[1, 1], [1, 1]],
                           pre=dict(seq=1, quorum=4, peers=peers, nodes=7),
                           post=dict(seq=2, quorum=4, peers=peers, nodes=7),
                           launched_utc=begin.isoformat(),
                           ended_utc=(begin+timedelta(minutes=2)).isoformat())
                (p / "site-private.json").write_text(json.dumps(net))
                n = workload.RATES[mode]*10
                obs = dict(successful=3*n, sent=3*n, unique_sources=3*n)
                names = METHODS + ("flat_risk",) if lock else METHODS
                hits = dict.fromkeys(names, 1)
                hits["learned"] = hits["constant"] = 2
                report = dict(seed=day, mode=mode, arm=arm, position=pos, network_digest=digest(net),
                              scored=n, events=4, hits=hits, used=dict.fromkeys(names, 100),
                              before=dict.fromkeys(names, 90), lead250=dict.fromkeys(names, 1),
                              occupied=dict.fromkeys(names, 0), observer=obs)
                if lock is None:
                    idx = 10 if arm == "A" else 19
                    report["grid"] = [int(i in (idx, idx+1)) for i in range(len(LEADS))]
                (p / "audited.json").write_text(json.dumps(report))
        return p

    def test_controller_handshake(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import Mock
        import run_trace
        source = self.root / "inventory.json"
        source.write_text(json.dumps(self.inv))
        out = self.root / "run"
        args = ["run_trace.py", str(source), str(out), "9400", "0"]
        net = Mock()
        fake = Mock()
        fake.run.return_value = dict(seed=9400, mode="spike", arm="A", traffic=[[1, 1], [1, 1]])
        r = stream("spike", "A", .56)
        r["seed"] = 9400
        obs = dict(successful=5400, sent=5400, unique_sources=5400)
        remotes = [Mock(), Mock()]
        for node, desc in zip(remotes, self.nodes[1:], strict=True):
            node.request.return_value = desc
            node.clock.return_value = dict(rtt_ns=1, offset_ns=0)

        def setup(path, *params):
            path.mkdir(parents=True)
            return net

        with (patch("sys.argv", args), patch("hosts.ssh") as ssh,
              patch("run_trace.datetime") as clock, patch("run_trace.controller", return_value=fake),
              patch("worker.identity", return_value=self.nodes[0]), patch("worker.interface"),
              patch("worker.counters", side_effect=[[1, 1], [2, 2]]),
              patch("hosts.Node", side_effect=remotes),
              patch.object(run_trace.driver, "SiteNetwork", side_effect=setup) as create,
              patch.object(run_trace.driver.verify_xdr, "check", return_value=obs),
              patch("records.record", return_value=r), redirect_stdout(StringIO())):
            start = window(9400, DAY)[0]
            clock.now.side_effect = [start, start+timedelta(minutes=1)]
            run_trace.main()
            self.assertEqual(create.call_args.args[-1], 4)
            self.assertIs(fake.run.call_args.kwargs["network"], net)
            self.assertIsNone(fake.run.call_args.kwargs["leads"])
            for node in remotes:
                node.stop.assert_called_once()
            ssh.assert_not_called()
        record = out / "trials" / "9400_spike_A"
        observed = json.loads((record / "audited.json").read_text())
        self.assertEqual(observed["network_digest"], digest(json.loads(
            (record / "site-private.json").read_text())))
        self.assertEqual(observed["observer"], obs)

    def test_evaluation(self):
        lock = freeze(self.root, self.inv, self.now)
        self.assertEqual(lock["leads"], {"1000": .30, "900": .48})
        p = self.stage(EVALUATION, lock)
        data = scores(self.root, self.inv)
        self.assertEqual(data["payments"], 504000)
        self.assertEqual(data["scored"], 168000)
        self.assertEqual(data["trace_slots"], 9600)
        self.assertEqual(data["learned_minus"]["fixed"]["days"]["mean_pp"], 25)
        self.assertTrue(data["joint_transfer_gate"])
        self.assertEqual(data["replay_only"], ["flat_risk"])
        self.assertEqual(data["learned_minus"]["flat_risk"]["days"]["sign_p_two_sided"], 2**-23)
        self.assertNotIn("10.0.4.", json.dumps(data))
        self.stage(EVALUATION, lock, True)
        self.assertIsNone(scores(self.root, self.inv, True)["joint_transfer_gate"])
        self.assertFalse(scores(self.root, self.inv, True)["joint_adaptation_gate"])
        for day in EVALUATION:
            for pos in range(4):
                mode, arm = cell(day, pos, True)
                path = self.root / "trials" / f"{day}_{mode}_{arm}" / "audited.json"
                row = json.loads(path.read_text())
                row["hits"]["constant"] = 1
                path.write_text(json.dumps(row))
        self.assertTrue(scores(self.root, self.inv, True)["joint_adaptation_gate"])
        for day in EVALUATION[::3]:
            for pos in range(4):
                mode, arm = cell(day, pos)
                path = self.root / "trials" / f"{day}_{mode}_{arm}" / "audited.json"
                row = json.loads(path.read_text())
                row["hits"]["expiry"] = row["hits"]["learned"]
                path.write_text(json.dumps(row))
        self.assertFalse(scores(self.root, self.inv)["joint_transfer_gate"])
        self.assertFalse(scores(self.root, self.inv, True)["joint_adaptation_gate"])
        (p/"audited.json").unlink()
        with self.assertRaises(FileNotFoundError):
            scores(self.root, self.inv)

    def test_lock_time(self):
        for stamp in [self.now-timedelta(days=1), window(EVALUATION[0], DAY)[0]]:
            with self.assertRaises(ValueError):
                freeze(self.root, self.inv, stamp)
        lock = freeze(self.root, self.inv, self.now)
        with self.assertRaises(FileExistsError):
            freeze(self.root, self.inv, self.now)
        with self.assertRaises(ValueError):
            check_lock(lock, dict(self.inv, day0_utc="2029-12-31"))
        with self.assertRaises(ValueError):
            check_lock(dict(lock, leads={"1000": 0, "900": .1}), self.inv)
        (self.last/"audited.json").unlink()
        with self.assertRaises(FileNotFoundError):
            scores(self.root, self.inv)

    def test_inconsistent_host(self):
        p = self.last / "site-private.json"
        a = self.last / "audited.json"
        net, report = json.loads(p.read_text()), json.loads(a.read_text())
        for change in (dict(quorum=3), dict(position=0), dict(sources={}), dict(clocks=[]),
                       dict(traffic=[]), dict(local_bytes=[0, 0]), dict(roles=[]),
                       dict(inventory=[dict(n, virtualized=True) for n in net["inventory"]])):
            changed = {**net, **change}
            p.write_text(json.dumps(changed))
            a.write_text(json.dumps(dict(report, network_digest=digest(changed))))
            with self.assertRaises(ValueError):
                freeze(self.root, self.inv, self.now)


if __name__ == "__main__":
    unittest.main()
