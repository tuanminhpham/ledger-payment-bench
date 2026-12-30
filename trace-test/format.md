# Record format and validation

Each numeric directory is one independent schedule for paired policy inference. Its four streams are stored in run order. [sources.json](tables/sources.json) lists the producing workflow run and artifact ID, the digest of the downloaded archive and the SHA-256 of both published files. The run used **private** synthetic ledgers. No key, transaction hash, wallet address or host address is needed for replay.

## Measurement file

In each `measurements.json` entry, `start` is the stream origin on the gateway clock. All timestamps are absolute monotonic seconds on that same host. Do not compare absolute times across jobs.

* `pairs` contains two dispatch times and two observed inclusion ledger numbers per row, in the order [dispatch 1, ledger 1, dispatch 2, ledger 2]. Number pairs from zero, including the warm-up. Exclude the first third when scoring. The offered rates always average to the same value in the first ten and final twenty seconds of a stream.
* `frames` contains nonempty measurement frames in increasing ledger order. Each triple gives first receipt, completion of decoding and the number of measured payments. Link each triple to the corresponding sorted distinct included ledger. The code checks frame totals against both sides of every pair. Receipt and decode time are separate. Only decoded frames more than 100 ms old can inform the dispatch score.
* `slots` contains 100 actual sampling records. The columns below have zero-based positions. All policies select before the single common queue reading.
* `diag` summarizes payment attempts, dispatch lag, ledger intervals, path activity and successful inclusion. The remaining fields identify the profile and ledger setting, acceleration method, cross-guest links, quorum agreement ledgers, traffic counters and guest clock checks. The two guest clocks do not enter the endpoint.

| Position | Meaning |
|---|---|
| 0 | Permitted starts per second |
| 1 | Tick at which the eligible set is fixed |
| 2 | Last pair fully processed by that tick, inclusive |
| 3 | Actual time of the queue sample |
| 4–5 | Outstanding upstream blocks, one count per path |
| 6–7 | Corresponding byte totals |
| 8–16 | Pair index for learned, fixed, pack, rule, pulse, newest, static, expiry, constant, respectively. −1 denotes a lost opportunity. |

For a discordant pair let E be the earlier of its two receipt times. A choice earns a hit exactly when the snapshot timestamp is less than E. Dispatch time controls the one-second eligibility window. Choosing before E is insufficient if the actual sample is late. A live snapshot is a point reading of the two relay queues. It does not identify the payment inside an encrypted block and cannot by itself establish why a payment was delayed.

## Verification boundaries

The runner decodes original observer XDR and checks inclusion, results, sources and the ledger chain before upload. `verified.jsonl` records per-run totals from that check. The two public files let a reader recompute event labels and choices, plus timing statistics and the matching ceiling. Rechecking the underlying envelopes requires repeating the instrumented run. A replay cannot independently validate a physical location, the provenance of every byte in a relay or an unrecorded transaction.

`results.json` contains unweighted means, raw counts, pointwise paired intervals and two-sided tests. `flat` uses 5 opportunities/s. `switch` alternates 2 and 8. The peak diagnostic pools the two profiles within each job before forming the job mean. Queue and timing quantiles are minimum, median, 95th, 99th and maximum. `controls.json` contains additional replays. The independent implementation checks the recorded decisions, service limits, nine sets of counts and inferential comparisons without importing the original policies.
