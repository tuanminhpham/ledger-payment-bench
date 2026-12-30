"""Use the same four-cell accounting for the eight reserved alert schedules."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
src = ROOT.parent / "transfer-test"
sys.path.insert(0, str(src))
import schedule
import reproduce

sys.path.pop(0)


def main():
    if not __debug__ or sys.argv[1:] not in ([], ["--write"]):
        raise SystemExit("Usage: python3 alert-test/verify.py [--write]")
    write = "--write" in sys.argv
    for filename in ("frozen.txt", "model.sha256"):
        reproduce.verify_manifest(src / filename)
    if not write:
        reproduce.verify_manifest(ROOT / "SHA256SUMS")
    # Isolated CLI invocation, identical scheduling algorithm with a different seed set.
    schedule.SEEDS = reproduce.SEEDS = tuple(range(5200, 5208))
    reproduce.TABLES = ROOT / "tables"
    report = reproduce.analyze({"alerts": schedule.SEEDS})
    reproduce.export(report, write)


if __name__ == "__main__":
    main()
