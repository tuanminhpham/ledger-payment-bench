"""Offline tests. No network, Core installation, account or machine record needed."""
import hashlib
import json
import tempfile
from datetime import timedelta
from pathlib import Path
import unittest
from unittest.mock import patch

import worker
from hosts import SEEDS, Node, placement, cell, check_ids, validate, ssh, window, preflight


def digest(label):
    return hashlib.sha256(label.encode()).hexdigest()


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.items = [
            dict(region=f"site-{i}", address=f"10.0.4.{i+2}", ssh_user="bench",
                 machine=digest("m"+str(i)), evidence=digest("e"+str(i)))
            for i in range(3)]
        self.data = dict(hosts=self.items, isolation_verified=True, assets_verified=True)
        self.records = [
            dict(row, boot=digest(str(i)), core=worker.CORE, virtualized=False, ntp=True,
                 worker=hashlib.sha256(Path(worker.__file__).read_bytes()).hexdigest())
            for i, row in enumerate(self.items)]

    def test_valid(self):
        self.assertEqual(self.items, validate(self.data))
        check_ids(self.items, self.records)

    def test_private_network(self):
        for value in ("localhost", "127.0.0.1", "192.0.2.1", "169.254.1.1", "0.0.0.0", "::1"):
            self.items[0]["address"] = value
            with self.assertRaises(ValueError):
                validate(self.data)

    def test_reviews(self):
        for field in ("isolation_verified", "assets_verified"):
            with self.assertRaises(ValueError):
                validate({**self.data, field: False})

    def test_duplicate(self):
        for field in ("address", "region", "machine", "evidence"):
            self.setUp()
            self.items[0][field] = self.items[1][field]
            with self.assertRaises(ValueError):
                validate(self.data)

    def test_computer_checks(self):
        for field, value in (("machine", digest("other")), ("boot", self.records[0]["boot"]),
                             ("evidence", digest("file")), ("ntp", False), ("core", "wrong"),
                             ("virtualized", True), ("address", "10.0.4.100"), ("worker", "old")):
            self.setUp()
            self.records[1][field] = value
            with self.assertRaises(ValueError):
                check_ids(self.items, self.records)

    def test_bad_schedule(self):
        with self.assertRaises(ValueError):
            placement(8099)
        with self.assertRaises(ValueError):
            cell(8112, 1)
        with self.assertRaises(ValueError):
            cell(8100, 4)

    def test_balance(self):
        for i in range(3):
            seeds = [s for s in SEEDS if placement(s)[0] == i]
            self.assertEqual(len(seeds), 4)
            for pos in range(4):
                self.assertEqual(len({cell(s, pos) for s in seeds}), 4)
            for j in set(range(3)) - {i}:
                self.assertEqual(sum(placement(s)[1] == j for s in seeds), 2)
                self.assertEqual(sum(placement(s)[1 + s % 2] == j for s in seeds), 2)

    def test_preflight(self):
        with (patch("hosts.worker.identity", return_value=self.records[0]),
              patch("hosts.worker.interface"), patch("hosts.Node") as factory):
            factory.return_value.request.side_effect = self.records[1:]
            preflight(self.data, 0)
            self.assertEqual(factory.return_value.clock.call_count, 2)
            self.assertEqual(factory.return_value.stop.call_count, 2)

    def test_days(self):
        starts = [window(seed, "2030-01-01")[0] for seed in SEEDS]
        self.assertEqual(len({start.date() for start in starts}), 12)
        for i in range(3):
            self.assertEqual({x.hour for x in starts[i::3]}, {0, 8, 16})

    def test_ssh_settings(self):
        with patch("hosts.subprocess.Popen") as command:
            ssh(self.items[1])
            args = command.call_args.args[0]
            self.assertIn("-oStrictHostKeyChecking=yes", args)
            self.assertIn("-oClearAllForwardings=yes", args)
            self.assertIn("-oForwardAgent=no", args)
            self.assertIn("-oBatchMode=yes", args)

    def test_clock(self):
        with patch("hosts.ssh"):
            target = Node(self.items[1])
            with patch("hosts.time.time_ns", side_effect=[10, 30] * 5):
                with patch.object(target, "request", return_value=22):
                    self.assertEqual(target.clock()["offset_ns"], 2)
            with patch("hosts.time.time_ns", side_effect=[10, 30] * 5):
                with patch.object(target, "request", return_value=600000000):
                    with self.assertRaises(ValueError):
                        target.clock()

    def test_summary_with_synthetic_logs(self):
        from summarize import results
        from analyze import METHODS
        self.data["day0_utc"] = "2030-01-01"
        with tempfile.TemporaryDirectory() as root:
            for seed in SEEDS:
                indexes = placement(seed)
                order = [self.records[j] for j in indexes]
                start, _ = window(seed, self.data["day0_utc"])
                peers = [[j for j in range(4) if i != j] for i in range(4)]
                for position in range(4):
                    mode, arm = cell(seed, position)
                    path = Path(root) / "q4" / "trials" / f"{seed}_{mode}_{arm}"
                    path.mkdir(parents=True)
                    begin = start + timedelta(minutes=position * 3)
                    net = dict(seed=seed, position=position, mode=mode, arm=arm, inventory=order,
                               roles=[r["region"] for r in order], sources={"test": "fixture"},
                               quorum=4, clocks=[dict(offset_ns=0, rtt_ns=1)] * 2,
                               local_bytes=[1, 1], remote_bytes=[[1, 1], [1, 1]],
                               pre=dict(seq=1, quorum=4, peers=peers, nodes=7),
                               post=dict(seq=2, quorum=4, peers=peers, nodes=7),
                               launched_utc=begin.isoformat(),
                               ended_utc=(begin + timedelta(minutes=2)).isoformat())
                    (path / "site-private.json").write_text(json.dumps(net))
                    n = 1000 if mode == "steady" else 1800
                    metrics = {}
                    for name in METHODS:
                        tp = 2 if name == "pace" else 1
                        metrics[name] = dict(alerts=n//10, tp=tp, fp=n//10-tp, fn=4-tp,
                                             before_receipt=n//10, tp_before=tp, forced=0,
                                             forced_drain=0, forced_expiry=0, forced_tp=0,
                                             early_recall_pct=25*tp, recall_pct=25*tp,
                                             precision_pct=100*tp/(n//10))
                    run = dict(seed=seed, mode=mode, arm=arm, events=4, attempts=3*n,
                               scored=n, methods=metrics)
                    audit = dict(position=position, quorum=4, outcomes=run,
                                 observer=dict(successful=3*n, sent=3*n), quotas=dict(decisions=n))
                    (path / "audited.json").write_text(json.dumps(audit))
            result = results(Path(root), self.data, 4)
            self.assertTrue(result["directional_screen"])
            self.assertEqual(len(result["scores"]["valid_seeds"]), 12)
            self.assertEqual(len(result["strata"]["controller_2"]["valid_seeds"]), 4)
            audit["outcomes"]["events"] = 0
            (path / "audited.json").write_text(json.dumps(audit))
            self.assertFalse(results(Path(root), self.data, 4)["directional_screen"])
            audit["outcomes"]["methods"]["pace"]["alerts"] += 1
            (path / "audited.json").write_text(json.dumps(audit))
            with self.assertRaises(ValueError):
                results(Path(root), self.data, 4)
            (path / "audited.json").unlink()
            with self.assertRaises(FileNotFoundError):
                results(Path(root), self.data, 4)

    def test_admin_routes(self):
        with self.assertRaises(ValueError):
            worker.api(28000, "unknown", {})
        with self.assertRaises(ValueError):
            with worker.validator(Path("unused"), 1, "PUBLIC_HTTP_PORT=true\n"):
                self.fail("unsafe configuration accepted")


if __name__ == "__main__":
    unittest.main()
