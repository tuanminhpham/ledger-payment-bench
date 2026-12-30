"""Generate the matched-capacity panel and cross-check counts against raw ledgers."""

from pathlib import Path
import json
import csv
import io
import zipfile
from collections import defaultdict
from itertools import groupby

ROOT = Path(__file__).resolve().parents[1]


def pair_counts(archive):
    with zipfile.ZipFile(archive) as z:
        with z.open(z.namelist()[0]) as inp, io.TextIOWrapper(inp, newline="") as f:
            runs = defaultdict(list)
            for x in csv.DictReader(f):
                if int(x["rate"]) != 190:
                    continue
                runs[
                    (
                        int(x["seed"]),
                        int(x["ms"]),
                        x.get("arm", ""),
                        x.get("reversed", "0"),
                    )
                ].append(x)
    counts = []
    for (seed, ms, arm, rev), data in sorted(runs.items()):
        data.sort(key=lambda x: int(x["index"]))
        assert all(x["result"] == "0" for x in data)
        assert len(data) % 2 == 0
        record = dict(
            seed=seed,
            ms=ms,
            arm=arm,
            reverse=int(rev),
            pairs=len(data) // 2,
            split=0,
            one_on_time=0,
            one_on_time_split=0,
            one_on_time_same=0,
        )
        for a, b in zip(data[::2], data[1::2]):
            assert a["path"] != b["path"]
            split = a["ledger"] != b["ledger"]
            one = a["hit"] != b["hit"]
            record["split"] += int(split)
            record["one_on_time"] += int(one)
            record["one_on_time_split" if split else "one_on_time_same"] += int(one)
        counts.append(record)
    return counts


def build():
    if not __debug__:
        raise SystemExit("Run without -O to check all inputs.")
    tab = ROOT / "rate-test" / "tables"
    data = json.loads((tab / "results.json").read_text())
    counts = pair_counts(tab / "attempts.csv.zip")
    earlier = pair_counts(ROOT / "crossover" / "tables" / "attempts.csv.zip")
    assert len(earlier) == 16 and len(counts) == 12
    old = {(r["seed"], r["arm"]): r for r in counts}
    rows = []
    for r in data["runs"]:
        pair = old[int(r["seed"]), r["arm"]]
        assert pair["split"] == r["split"] == r["burst_later"] + r["shuffle_later"]
        assert (
            not r["incomplete"]
            and r["attempts"] == r["success"] == 2 * pair["pairs"] == 5700
        )
        rows.append(
            dict(
                seed=r["seed"],
                arm=r["arm"],
                n=r["attempts"],
                split=r["split"],
                hit=r["on_time"],
                planned_hit=r["planned_hits"],
                burst_later=r["burst_later"],
                shuffle_later=r["shuffle_later"],
            )
        )
    with (tab / "deadlines.csv").open("w", newline="") as f:
        out = csv.DictWriter(
            f, fieldnames=["series"] + list(counts[0]), lineterminator="\n"
        )
        out.writeheader()
        for series, records in (("crossover", earlier), ("rate-test", counts)):
            for r in records:
                out.writerow(dict(series=series, **r))
    (ROOT / "docs" / "capacity-data.js").write_text(
        "window.RATE_TEST = " + json.dumps(rows, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    print("Verified 28 runs across two studies and built 12 capacity records.")


if __name__ == "__main__":
    build()
