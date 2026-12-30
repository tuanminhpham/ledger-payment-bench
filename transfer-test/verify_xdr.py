"""Audit raw Stellar Core observer metadata independently of the live reader.

Run: python3 verify_xdr.py trials/*_*_?
Only numerics and the supplied run name are emitted. Missing transactions are
counted (not inferred from successful submissions), as are genuine failures.
Any mismatch between the XDR stream and recorded ledger results is an error.
"""

import json
import struct
import sys
from collections import Counter
from pathlib import Path

from stellar_sdk import TransactionEnvelope, xdr


def require(condition, message):
    if not condition:
        raise ValueError(message)


def frames(path):
    with path.open("rb") as stream:
        while prefix := stream.read(4):
            require(len(prefix) == 4, "truncated XDR prefix")
            (marker,) = struct.unpack(">I", prefix)
            size = marker & 0x7FFFFFFF
            require(marker >> 31 == 1 and size % 4 == 0 and size > 0, "bad XDR frame")
            body = stream.read(size)
            require(len(body) == size, "truncated XDR payload")
            record = xdr.LedgerCloseMeta.from_xdr_bytes(body)
            yield getattr(record, f"v{record.v}")


def envelopes(meta):
    if hasattr(meta.tx_set, "txs"):
        yield from meta.tx_set.txs
        return
    for phase in meta.tx_set.v1_tx_set.phases:
        if phase.v == 0:
            for component in phase.v0_components:
                yield from component.txs_maybe_discounted_fee.txs
        else:
            require(
                not phase.parallel_txs_component.execution_stages,
                "unexpected nonempty parallel execution phase",
            )


def read_jsonl(path):
    with path.open() as fp:
        return [json.loads(line) for line in fp]


def check(directory):
    root = Path(directory)
    cfg = json.loads((root / "settings.json").read_text())
    require((root / "end.json").is_file(), "incomplete run")
    net = f"Private local ANET measurement {cfg['base']} ; disposable assets"
    submitted = read_jsonl(root / "sent.jsonl")
    sent = {row["hash"]: row for row in submitted}
    require(len(sent) == len(submitted), "repeated sent hash")
    require(len(sent) == cfg["duration"] * cfg["rate"], "wrong sent count")
    for i, row in enumerate(submitted):
        require(
            row["index"] == i and row["account"] % 2 == row["node"] - 4,
            "source/node index mismatch",
        )
        require(
            row["path"] == ("burst" if row["node"] - 4 == cfg["burst"] else "shuffle"),
            "path mismatch",
        )

    logs = read_jsonl(root / "ledgers.jsonl")
    seen, all_sources, source_list, parents = set(), set(), [], []
    occurrence = Counter()
    batches = {}
    genesis = prev_hash = prev_seq = prev_t = None
    numerics = Counter()
    seen_pairs = set()
    applied = {}
    for i, meta in enumerate(frames(root / "6/meta.xdr")):
        require(i < len(logs), "unlogged XDR frame")
        log = logs[i]
        header = meta.ledger_header.header
        seq = header.ledger_seq.uint32
        digest = meta.ledger_header.hash.hash
        sv = header.scp_value
        msval = sv.ext.signed_ms_value or sv.ext.proposed_ms_value
        close_ms = msval.close_time_ms.time_point_ms.uint64 if msval else None
        require(
            (
                seq,
                digest.hex(),
                header.ledger_version.uint32,
                header.max_tx_set_size.uint32,
                sv.close_time.time_point.uint64,
                close_ms,
            )
            == tuple(
                log[key]
                for key in (
                    "seq",
                    "ledger_hash",
                    "protocol",
                    "max_ops",
                    "close_time",
                    "close_ms",
                )
            ),
            "ledger header disagrees with live log",
        )
        if prev_hash is not None:
            require(
                seq == prev_seq + 1 and header.previous_ledger_hash.hash == prev_hash,
                "discontinuous ledger chain",
            )
            require(log["t"] > prev_t, "timestamps out of order")
        prev_hash, prev_seq, prev_t = digest, seq, log["t"]
        results = {
            r.result.transaction_hash.hash.hex(): r.result.result
            for r in meta.tx_processing
        }
        require(len(results) == len(meta.tx_processing), "repeated ledger result hash")
        require(not seen.intersection(results), "duplicate hash across ledgers")
        seen.update(results)
        require(
            {h: int(r.result.code) for h, r in results.items()} == log["txs"],
            "ledger transaction result mismatch",
        )
        raw = {}
        for e in envelopes(meta):
            require(
                e.type == xdr.EnvelopeType.ENVELOPE_TYPE_TX,
                "expected simple v1 envelope",
            )
            txid = TransactionEnvelope.from_xdr_object(e, net).hash_hex()
            require(txid not in raw, "duplicate embedded envelope")
            raw[txid] = e.v1.tx
        require(raw.keys() == results.keys(), "envelope/result hash mismatch")
        for h, tx in raw.items():
            src = tx.source_account.ed25519.uint256
            outcome = results[h]
            ops = tx.operations
            if h not in sent:
                require(
                    ops
                    and all(
                        op.body.type == xdr.OperationType.CREATE_ACCOUNT for op in ops
                    ),
                    "unexpected non-setup transaction",
                )
                require(int(outcome.result.code) == 0 and not applied, "invalid setup")
                if genesis is None:
                    genesis = src
                targets = [
                    (
                        op.body.create_account_op.destination.account_id.ed25519.uint256,
                        seq,
                    )
                    for op in ops
                ]
                if cfg["rate"] >= 100 and src == genesis:
                    require(not parents, "duplicated master account setup")
                    parents = [addr for addr, _ in targets]
                else:
                    require(
                        src in parents or (not parents and src == genesis),
                        "unrecognized source for account creation",
                    )
                    rank = parents.index(src) if parents else 0
                    # The harness numbers accounts by setup round, then issuer, then
                    # operation index. A round can span several ledgers under delay.
                    batch_key = (tx.seq_num.sequence_number.int64, rank)
                    require(
                        batch_key not in batches, "repeated account creation sequence"
                    )
                    batches[batch_key] = targets
                numerics["setup_txs"] += 1
                continue

            if not source_list:
                for _, entries in sorted(batches.items()):
                    for addr, funded in entries:
                        require(
                            addr not in all_sources, "repeated source account setup"
                        )
                        all_sources.add(addr)
                        source_list.append((addr, funded))
            rec = sent[h]
            require(
                header.ledger_version.uint32 == 30
                and header.max_tx_set_size.uint32 == cfg["cap"],
                "unexpected ledger settings",
            )
            require(
                len(ops) == 1
                and ops[0].body.type == xdr.OperationType.PAYMENT
                and ops[0].source_account is None,
                "expected one payment from transaction source",
            )
            payment = ops[0].body.payment_op
            require(
                payment.asset.type == xdr.AssetType.ASSET_TYPE_NATIVE
                and payment.amount.int64 == 10_000,
                "asset or amount mismatch",
            )
            require(
                payment.destination.ed25519.uint256 == genesis,
                "payment destination mismatch",
            )
            require(
                tx.fee.uint32 == 100 and outcome.fee_charged.int64 == 100,
                "fee mismatch",
            )
            account = rec["account"]
            expected_index = (
                rec["node"] - 4 + 2 * ((rec["index"] // 2) % (len(source_list) // 2))
            )
            require(account == expected_index, "unexpected account index")
            require(
                0 <= account < len(source_list) and source_list[account][0] == src,
                "wrong funded source",
            )
            nonce = tx.seq_num.sequence_number.int64
            require((src, nonce) not in seen_pairs, "duplicate source sequence")
            seen_pairs.add((src, nonce))
            occurrence[src] += 1
            require(
                nonce == (source_list[account][1] << 32) + occurrence[src],
                "source sequence mismatch",
            )
            lag = log["t"] - rec["sent"]
            require(lag >= 0, "ledger predates submission")
            if int(outcome.result.code) == 0:
                opresults = outcome.result.results
                require(
                    len(opresults) == 1
                    and int(opresults[0].tr.payment_result.code) == 0,
                    "non-success payment operation",
                )
                numerics["successful"] += 1
                numerics[f"{rec['path']}_successful"] += 1
                if lag <= 5:
                    numerics[f"{rec['path']}_within_5"] += 1
            applied[h] = seq
        numerics["ledgers"] += 1
    require(numerics["ledgers"] == len(logs) > 0, "ledger count mismatch")
    require(
        prev_t >= max(r["sent"] for r in submitted) + 5,
        "insufficient observation window",
    )
    require(len(applied) > 0, "no auditable payment envelopes")
    if cfg["rate"] >= 100:
        require(len(occurrence) == len(applied), "high-load source reused")
    return dict(
        ledgers=numerics["ledgers"],
        setup_txs=numerics["setup_txs"],
        sent=len(sent),
        included=len(applied),
        successful=numerics["successful"],
        missing=len(sent) - len(applied),
        failed=len(applied) - numerics["successful"],
        duplicates=0,
        unique_sources=len(occurrence),
        fee_stroops=100,
        payment_stroops=10000,
        burst_attempted=sum(r["path"] == "burst" for r in submitted),
        burst_successful=numerics["burst_successful"],
        burst_within_5=numerics["burst_within_5"],
        shuffle_attempted=sum(r["path"] == "shuffle" for r in submitted),
        shuffle_successful=numerics["shuffle_successful"],
        shuffle_within_5=numerics["shuffle_within_5"],
    )


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: verify_xdr.py RUN_DIRECTORY ...")
    failed = 0
    for root in sys.argv[1:]:
        try:
            print(json.dumps({"run": root, **check(root)}), flush=True)
        except (
            ValueError,
            FileNotFoundError,
            AttributeError,
            IndexError,
            KeyError,
        ) as error:
            print(f"{root}: {error}", file=sys.stderr, flush=True)
            failed += 1
    raise SystemExit(int(failed > 0))
