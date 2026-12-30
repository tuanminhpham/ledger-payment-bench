"""Ship only synthetic attempts, live decisions and quorum diagnostics."""
import csv
from pathlib import Path
import io
import json
import sys
import zipfile

from distributed import VMROOT
from burst_schedule import CELLS, RATES, DURATION, SEEDS, plan, schedule, burst_entry
from collect import audit, save


def archive(destination, name, content):
    with zipfile.ZipFile(destination / (name + ".zip"), "w") as z:
        z.writestr(zipfile.ZipInfo(name), content, compress_type=zipfile.ZIP_DEFLATED,
                   compresslevel=6)


def export(seed):
    assert __debug__ and seed in SEEDS
    base = Path(__file__).resolve().parent
    destination = base / "export"
    attempts, reports, roots, hashes = [], [], set(), set()
    buf = io.BytesIO()
    entry = burst_entry(seed)
    with (destination/"network.jsonl").open("w") as out:
        for position, (mode, arm) in enumerate(plan(seed)):
            p = base / "trials" / f"{seed}_{mode}_{arm}"
            ms, cap = CELLS[arm]
            count = DURATION * RATES[mode]
            burst, shuffled, slots, times, phase = schedule(seed, mode)
            cfg = json.loads((p/"settings.json").read_text())
            assert cfg["base"] == 16000 + 400*(seed-SEEDS[0]) + 100*position
            assert (cfg["seed"], cfg["arm"], cfg["mode"]) == (seed, arm, mode)
            assert (cfg["rate"], cfg["duration"], cfg["phase"]) == (RATES[mode], DURATION, phase)
            assert cfg["cap"] == cap and cfg["target"] == ms
            assert cfg["entry_validators"] == [0, 1] and cfg["authenticated"] == [True, True]
            assert cfg["burst"] == entry and cfg["traces"][str(entry)] == burst
            assert cfg["traces"][str(1 - entry)] == shuffled
            rows, summary = audit(p)
            assert len(rows) == count
            for row, node, planned in zip(rows, slots, times, strict=True):
                assert row["node"] == node + 4 and row["planned"] == cfg["start"] + planned
                assert row["path"] == ("burst" if node == entry else "shuffle")
                assert row["txhash"] not in hashes
                hashes.add(row["txhash"])
                row.update(arm=arm, cap=cap, mode=mode)
                attempts.append(row)
            summary.update(arm=arm, cap=cap, mode=mode, phase=phase)
            reports.append(summary)
            r = json.loads((p/"network.json").read_text())
            r["acceleration"] = (VMROOT/"ACCEL").read_text().strip()
            assert r["acceleration"] in {"kvm", "tcg"}
            assert (r["seed"], r["arm"], r["mode"]) == (seed, arm, mode)
            assert r["pre"]["seq"] < r["post"]["seq"] and len(set(r["boots"])) == 3
            roots.add(tuple(r["boots"]))
            assert all(r[t]["nodes"] == 7 and len(r[t]["remote"]) >= 2 for t in ("pre", "post"))
            assert all(min(x) > 0 for x in r["traffic"])
            assert all(abs(x) + y/2 < 500000000 for x,y in r["clock"])
            print(json.dumps(r), file=out)
            raw = (p/"decisions.jsonl").read_bytes()
            assert raw.count(b"\n") == RATES[mode] * 10
            buf.write(raw)
    assert len(roots) == 1 and len(reports) == 3
    save(destination/"runs.csv", reports)
    data = io.StringIO(newline="")
    writer = csv.DictWriter(data, fieldnames=attempts[0].keys())
    writer.writeheader()
    writer.writerows(attempts)
    archive(destination, "attempts.csv", data.getvalue())
    archive(destination, "decisions.jsonl", buf.getvalue())
    print(len(attempts), "attempts in", len(reports), "runs")


if __name__ == "__main__":
    export(int(sys.argv[1]))
