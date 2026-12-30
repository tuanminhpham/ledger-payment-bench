"""Live or offline Stellar Core LedgerCloseMeta reader (stellar-sdk 17.1.0).

Pass a plain METADATA_OUTPUT_STREAM file or <BUCKET_DIR_PATH>/meta-debug
directory. Live t timestamps mark completion of the frame read, before XDR
decoding, in the client host's monotonic clock domain. Run the consumer before
starting measured submissions. Offline decoding cannot recover arrival times.
"""
import gzip
from pathlib import Path
import struct
import time

from stellar_sdk import xdr


def decode_ledger(payload, observed=None):
    record = xdr.LedgerCloseMeta.from_xdr_bytes(payload)
    meta = getattr(record, f"v{record.v}")
    h = meta.ledger_header.header
    sv = h.scp_value
    extension = sv.ext.signed_ms_value or sv.ext.proposed_ms_value
    ms = extension.close_time_ms.time_point_ms.uint64 if extension else None
    results = {}
    for item in meta.tx_processing:
        pair = item.result
        txid = pair.transaction_hash.hash.hex()
        if txid in results:
            raise ValueError(f"duplicate transaction {txid}")
        results[txid] = int(pair.result.result.code)
    return dict(seq=h.ledger_seq.uint32, t=observed,
                close_time=sv.close_time.time_point.uint64, close_ms=ms,
                protocol=h.ledger_version.uint32, max_ops=h.max_tx_set_size.uint32,
                ledger_hash=meta.ledger_header.hash.hash.hex(), txs=results)


def _segments(path):
    return sorted(p for p in path.glob("meta-debug-*.xdr*")
                  if p.name.endswith((".xdr", ".xdr.gz")))


def read_ledgers(path, follow=True, poll=0.001):
    """Yield one dict per ledger record. Use a fresh data directory per run.

    In follow mode, tail newly written bytes, including partially written frames.
    In offline mode, fail on truncated frames and return t=None.
    """
    path = Path(path)
    directory = path.name == "meta-debug" or path.is_dir()
    last = ""
    while True:
        files = _segments(path) if directory else [path]
        candidates = [p for p in files if p.exists() and p.name.removesuffix(".gz") > last]
        if not candidates:
            if follow:
                time.sleep(poll)
                continue
            if not last:
                raise FileNotFoundError(path)
            return
        fn = candidates[0]
        name = fn.name.removesuffix(".gz")
        op = gzip.open if fn.suffix == ".gz" else open
        with op(fn, "rb") as stream:
            pending = bytearray()
            size = 4
            prefix = True
            while True:
                chunk = stream.read(size - len(pending))
                if not chunk:
                    if not follow:
                        if pending or not prefix:
                            raise EOFError(f"partial ledger record in {fn}")
                        break
                    if directory and prefix and not pending and any(
                        p.name.removesuffix(".gz") > name for p in _segments(path)
                    ):
                        break
                    time.sleep(poll)
                    continue
                pending.extend(chunk)
                if len(pending) < size:
                    continue
                if prefix:
                    marker, = struct.unpack(">I", pending)
                    size = marker & 0x7fffffff
                    if not marker & 0x80000000 or not size or size % 4:
                        raise ValueError(f"invalid Core XDR record header {marker:#x} in {fn}")
                    prefix = False
                else:
                    observed = time.monotonic() if follow else None
                    yield decode_ledger(bytes(pending), observed)
                    size = 4
                    prefix = True
                pending.clear()
        last = name
