"""Check a fixed sample of public ledger summaries against their XDR headers.

Use --fetch to request six pinned pages from Horizon. No account data or
transaction submissions are needed. The default reads only the archived CSV.
"""
import csv
import io
import argparse
import json
import statistics as st
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "tables" / "context.csv"
# Six systematic snapshots at 3,200-ledger steps, 200 consecutive ledgers each.
LAST = 66261767
WINDOWS = [LAST - offset * 3200 for offset in range(6)]
PAGE = "https://horizon.stellar.org/ledgers?cursor={}&limit=200&order=desc"


def fetch():
    from stellar_sdk import xdr
    import hashlib
    rows = []
    for j, last in enumerate(WINDOWS):
        url = PAGE.format((last + 1) << 32)
        with urlopen(url, timeout=45) as response:
            page = json.load(response)["_embedded"]["records"]
        assert [r["sequence"] for r in page] == list(range(last, last-200, -1))
        previous = None
        for r in reversed(page):
            h = xdr.LedgerHeader.from_xdr(r["header_xdr"])
            assert hashlib.sha256(h.to_xdr_bytes()).hexdigest() == r["hash"]
            assert previous is None or previous == r["prev_hash"]
            previous = r["hash"]
            assert h.previous_ledger_hash.hash.hex() == r["prev_hash"]
            assert h.ledger_seq.uint32 == r["sequence"]
            assert h.ledger_version.uint32 == r["protocol_version"]
            assert h.max_tx_set_size.uint32 == r["max_tx_set_size"]
            ext = h.scp_value.ext
            close = (ext.signed_ms_value or ext.proposed_ms_value).close_time_ms.time_point_ms.uint64
            assert close//1000 == int(datetime.fromisoformat(r["closed_at"]).timestamp())
            rows.append(dict(window=j, sequence=r["sequence"], ledger_hash=r["hash"],
                             previous_hash=r["prev_hash"], protocol=r["protocol_version"],
                             cap=r["max_tx_set_size"], closed_ms=close,
                             tx_set_operations=r["tx_set_operation_count"]))
        print("Verified", last-199, "through", last, flush=True)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    ARCHIVE.parent.mkdir(exist_ok=True)
    if ARCHIVE.exists():
        assert stream.getvalue() == ARCHIVE.read_text()
    else:
        ARCHIVE.write_text(stream.getvalue())


def describe():
    rows = list(csv.DictReader(ARCHIVE.open()))
    assert len(rows) == 1200
    delays = []
    for j, last in enumerate(WINDOWS):
        subset = [r for r in rows if r["window"] == str(j)]
        assert [int(r["sequence"]) for r in subset] == list(range(last-199, last+1))
        for a, b in zip(subset, subset[1:]):
            assert a["ledger_hash"] == b["previous_hash"]
            dt = int(b["closed_ms"]) - int(a["closed_ms"])
            assert dt > 0
            delays.append(dt)
    operations = [int(r["tx_set_operations"]) for r in rows]
    dates = [datetime.fromtimestamp(int(r["closed_ms"])/1000, timezone.utc) for r in rows]
    print(min(dates), "through", max(dates))
    print("Protocol", sorted({r["protocol"] for r in rows}), "cap", sorted({r["cap"] for r in rows}))
    for title, nums in (("Interval in ms", delays), ("Transaction-set operations", operations)):
        print(title, "count", len(nums), "median", st.median(nums), "p95", sorted(nums)[(95*len(nums)-1)//100])
    return rows, delays


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    if parser.parse_args().fetch:
        fetch()
    describe()
