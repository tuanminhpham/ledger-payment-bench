"""Ship synthetic attempts, live decisions and quorum diagnostics only."""
from pathlib import Path
import io
import json
import sys
import zipfile

from distributed import VMROOT, schedule
import collect


def export(seed):
    assert seed in schedule.SEEDS
    base = Path(__file__).resolve().parent
    destination = base / "export"
    collect.ROOT = base
    collect.SEEDS = (seed,)
    collect.collect()
    for name in ("attempts.csv.zip", "runs.csv"):
        (base / "tables" / name).replace(destination / name)
    buf = io.BytesIO()
    roots = set()
    with (destination/"network.jsonl").open("w") as out:
        for p in sorted((base / "trials").iterdir()):
            if not p.is_dir():
                continue
            r = json.loads((p/"network.json").read_text())
            r["acceleration"] = (VMROOT/"ACCEL").read_text().strip()
            assert r["acceleration"] in {"kvm", "tcg"}
            assert r["seed"]==seed and r["pre"]["seq"] < r["post"]["seq"]
            assert len(set(r['boots'])) == 3
            roots.add(tuple(r['boots']))
            assert all(r[t]["nodes"] == 7 and len(r[t]["remote"]) >= 2 for t in ('pre', 'post'))
            assert all(min(x)>0 for x in r["traffic"])
            assert all(abs(x) + y/2 < 500000000 for x,y in r["clock"])
            print(json.dumps(r),file=out)
            buf.write((p/"decisions.jsonl").read_bytes())
    assert len(roots) == 1 and buf.getvalue().count(b"\n")==5600
    with zipfile.ZipFile(destination/"decisions.jsonl.zip","w") as z:
        z.writestr(zipfile.ZipInfo("decisions.jsonl"),buf.getvalue(),
                   compress_type=zipfile.ZIP_DEFLATED,compresslevel=6)


if __name__ == "__main__":
    export(int(sys.argv[1]))
