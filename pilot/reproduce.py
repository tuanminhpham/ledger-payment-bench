"""Rebuild the measured rate and paired tables offline from the public CSVs."""
import argparse
from collections import defaultdict
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import zipfile

from analyze import pct, save, stats


ROOT = Path(__file__).resolve().parent
PREFIXES = ("", "diagnostic_")
FILES = ("metrics.csv", "paired.csv", "runs.csv", "payments.csv.zip")
COLUMNS = "rate seed ms path node index txhash planned sent status ledger observed result latency hit".split()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_files():
    allowed = {prefix + name for prefix in PREFIXES for name in FILES} | {"verified.jsonl"}
    entries = (ROOT / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    checksums = {name: digest for digest, name in (line.split("  ", 1) for line in entries)}
    check(len(entries) == len(allowed) and checksums.keys() == allowed, "Unexpected checksum manifest")
    for name, digest in checksums.items():
        check(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"Checksum mismatch in {name}")


def load_payments(prefix, seen):
    """Read a single known CSV member in memory. No archive paths are extracted."""
    name = prefix + "payments.csv"
    groups = defaultdict(list)
    with zipfile.ZipFile(ROOT / (name + ".zip")) as z:
        check(z.namelist() == [name], f"Expected only {name}")
        check(z.getinfo(name).file_size < 16_000_000, "Oversized input")
        with z.open(name) as stream:
            reader = csv.DictReader(io.TextIOWrapper(stream, encoding="ascii", newline=""))
            check(reader.fieldnames == COLUMNS, "Unexpected columns")
            for r in reader:
                token = r["txhash"]
                check(token not in seen, "Repeated transaction hash")
                seen.add(token)
                key = tuple(int(r[k]) for k in ("rate", "seed", "ms"))
                check(int(r["index"]) == len(groups[key]), f"Sequence mismatch in {key}")
                check(r["path"] in ("burst", "shuffle"), "Unexpected path")
                for k in ("planned", "sent", "observed"):
                    r[k] = float(r[k])
                r["result"] = int(r["result"])
                elapsed = r["observed"] - r["sent"]
                check(elapsed >= 0 and elapsed == float(r["latency"]), f"Timing mismatch in {key}")
                hit = int(r["result"] == 0 and elapsed <= 5.0)
                check(hit == int(r["hit"]), f"Deadline flag mismatch in {key}")
                r.update(latency=elapsed, hit=hit)
                groups[key].append(r)
    return groups


def validate_runs(prefix, groups, audits):
    with (ROOT / (prefix + "runs.csv")).open(newline="") as f:
        records = list(csv.DictReader(f))
    run_keys = set()
    for summary in records:
        key = tuple(int(summary[k]) for k in ("rate", "seed", "ms"))
        rate, seed, ms = key
        group = "isolated" if prefix else ("runs" if rate == 10 else "heavy")
        audit = audits.pop(f"{group}/{seed}_{ms}")
        rows = groups[key]
        run_keys.add(key)
        check(len(rows) == 45 * rate == int(summary["attempts"]) == audit["sent"], f"Attempt count {key}")
        pending = sum(r["status"] == "PENDING" for r in rows)
        check(pending == int(summary["pending"]), f"Pending count {key}")
        successful = sum(r["result"] == 0 for r in rows)
        check(successful == int(summary["success"]) == audit["successful"], f"Success count {key}")
        check(len(rows) == int(summary["included"]) == audit["included"], f"Inclusion count {key}")
        delays = [r["sent"] - r["planned"] for r in rows]
        check(1000 * pct(delays, .99) == float(summary["p99_dispatch_lag_ms"]), f"Dispatch p99 {key}")
        check(1000 * max(delays) == float(summary["max_dispatch_lag_ms"]), f"Max dispatch lag {key}")
        for path in ("burst", "shuffle"):
            sub = [r for r in rows if r["path"] == path]
            check(len(sub) == audit[path + "_attempted"], f"Path count {key}")
            check(sum(r["result"] == 0 for r in sub) == audit[path + "_successful"], f"Path success {key}")
            check(sum(r["hit"] for r in sub) == audit[path + "_within_5"], f"Path hits {key}")
    check(run_keys == groups.keys() and len(run_keys) == len(records), "Run list mismatch")


def tables(groups):
    scores, pairs = [], []
    for rate in sorted({k[0] for k in groups}):
        for seed in ["all", *sorted({k[1] for k in groups if k[0] == rate})]:
            gains = {}
            for path in ("both", "burst", "shuffle"):
                outcomes = {}
                for ms in (5000, 4500):
                    subset = [
                        r for (load, s, t), rows in groups.items()
                        if load == rate and t == ms and seed in ("all", s)
                        for r in rows if path in ("both", r["path"])
                    ]
                    result = stats(subset)
                    outcomes[ms] = result["percent"]
                    scores.append(dict(rate=rate, seed=seed, path=path, ms=ms, **result))
                gains[path] = outcomes[4500] - outcomes[5000]
            pairs.append(dict(rate=rate, seed=seed, **gains, gap=gains["burst"] - gains["shuffle"]))
    return scores, pairs


def rebuild(root):
    audits = {r["run"]: r for r in map(json.loads, (ROOT / "verified.jsonl").read_text().splitlines())}
    check(len(audits) == 20, "Unexpected audit count")
    seen = set()
    for prefix in PREFIXES:
        groups = load_payments(prefix, seen)
        validate_runs(prefix, groups, audits)
        scores, pairs = tables(groups)
        for name, rows in (("metrics.csv", scores), ("paired.csv", pairs)):
            table = prefix + name
            save(root / table, rows)
            check((root / table).read_bytes() == (ROOT / table).read_bytes(), f"Mismatch in {table}")
            print(f"Matched {table} byte for byte")
    check(len(seen) == 106200 and not audits, "Missing runs or payments")
    print(f"Matched {len(seen):,} unique payment hashes across 20 runs and two archives.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keep", type=Path, metavar="NEW_DIR", help="keep the four rebuilt tables")
    args = parser.parse_args()
    verify_files()
    if args.keep is not None:
        args.keep.mkdir(exist_ok=False)
        rebuild(args.keep)
    else:
        with tempfile.TemporaryDirectory(prefix="ledger-replay-") as tmp:
            rebuild(Path(tmp))


if __name__ == "__main__":
    main()
