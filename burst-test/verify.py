"""Verify the two guest machines, transaction records, seeds and provenance."""
import csv
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from analyze_results import TABLES, SEEDS, RATES, cells, read_groups
from burst_schedule import schedule, burst_entry, plan


def lines(path):
    return [json.loads(s) for s in path.read_text().splitlines()]


def verify():
    bundles = json.loads((TABLES/"sources.json").read_text())
    assert [e["seed"] for e in bundles] == list(SEEDS)
    known = set()
    old = set()
    accel, total, unique, across = Counter(), 0, 0, []
    fabric = set()
    clocks = []
    for rec in bundles:
        seed = rec["seed"]
        directory = TABLES / str(seed)
        assert re.fullmatch(r"sha256:[a-f0-9]{64}",rec["digest"])
        assert set(rec["files"]) == {"verified.jsonl","attempts.csv.zip","network.jsonl",
                                    "runs.csv","decisions.jsonl.zip"}
        for name,value in rec["files"].items():
            assert hashlib.sha256((directory/name).read_bytes()).hexdigest() == value
        data = read_groups(directory, "attempts.csv")
        checks = {v["run"]:v for v in lines(directory / "verified.jsonl")}
        evidence = {(v["mode"],v["arm"]):v for v in lines(directory / "network.jsonl")}
        with (directory / "runs.csv").open() as src:
            diag = {(v["mode"],v["arm"]):v for v in csv.DictReader(src)}
        assert list(evidence) == list(diag) == plan(seed)
        assert set(evidence) == set(cells(seed))
        machines = {tuple(v["boots"]) for v in evidence.values()}
        assert len(machines)==1 and len(checks)==3
        ids = next(iter(machines))
        assert len(set(ids))==3 and all(re.fullmatch(r"[a-f0-9]{64}",v) for v in ids)
        assert not (set(ids) & old)
        old.update(ids)
        for mode,arm in cells(seed):
            v, r = evidence[mode,arm], diag[mode,arm]
            assert v["seed"]==seed==int(r["seed"])
            assert v["acceleration"] in ("tcg","kvm")
            accel[v["acceleration"]] += 1
            assert len(v["kernel"])==len(v["clock"])==len(v["traffic"])==2
            assert all(offset_bound < 500000000 for offset_bound in
                       (abs(a)+b/2 for a,b in v["clock"]))
            clocks.extend(abs(a)+b/2 for a,b in v["clock"])
            assert min(k for pair in v["traffic"] for k in pair) > 0
            assert v["pre"]["seq"] < v["post"]["seq"]
            for agreement in (v["pre"],v["post"]):
                assert agreement["nodes"]==7
                assert re.fullmatch(r"[a-f0-9]{64}",agreement["hash"])
                edges = set()
                for i,j in agreement["remote"]:
                    assert 0 <= i < 4 and 0 <= j < 4 and i%2!=j%2
                    edges.add(tuple(sorted((i,j))))
                assert edges
                across.append(len(edges))
                fabric.update(edges)
            attempts = data[seed,mode,arm]
            q = checks["trials/"+str(seed)+"_"+mode+"_"+arm]
            n = len(attempts)
            assert n==30*RATES[mode]==int(r["attempts"])==int(r["success"])
            assert q["sent"]==q["successful"]==q["unique_sources"]==q["included"]==n
            assert not q["missing"] and not q["failed"] and not q["duplicates"]
            assert q["fee_stroops"]==100 and q["payment_stroops"]==10000
            _, _, slots, times, phase = schedule(seed, mode)
            assert float(r["phase"])==phase
            t0 = float(attempts[0]["planned"]) - times[0]
            for attempt,slot,t in zip(attempts,slots,times,strict=True):
                assert abs(float(attempt["planned"])-t0-t) < 1e-7
                assert int(attempt["node"]) == 4+slot
                assert attempt["path"] == ("burst" if slot==burst_entry(seed) else "shuffle")
                assert v["pre"]["seq"] < int(attempt["ledger"]) <= v["post"]["seq"]
                assert attempt["txhash"] not in known
                known.add(attempt["txhash"])
            for path in ("burst","shuffle"):
                assert sum(int(a["hit"]) for a in attempts if a["path"]==path)==q[path+"_within_5"]
            total += n
            unique += q["unique_sources"]
    assert 529200 == total == unique == len(known) and len(old)==108
    print(f"{len(old)} OS boots across 36 jobs. {total:,} successful attempts reconciled.")
    print("Runs by CPU mode",dict(accel))
    print("Remote validator pairs per agreement check",dict(Counter(across)))
    print("Maximum estimated initial offset plus half round-trip (ms)", max(clocks)/1e6)


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled")
    verify()
