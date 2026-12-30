# Ledger Payment Bench · Irregular delays and send order

This follow-up to the [periodic pilot](../pilot/README.md) varies burst timing and send order. [Explore the paired data](https://tuanminhpham.github.io/ledger-payment-bench/#order), [read the findings](FINDINGS.md) or [download the attempt records](tables/attempts.csv.zip). All transfers used synthetic assets on private, disposable networks.

## Recompute the results

Use Python 3.12 from the `crossover/` directory. No installation, node or network access is needed for this check.

```sh
python3 verify_tables.py
```

The script checks archive integrity, reconciles each run with its independent execution audit, recomputes the paired statistics, and checks the delay histograms, monotonic timing and send-order reversal. For a full summary, see [the results file](tables/results.json). The original high-load counts are included in `baseline_pairs.csv`. The original attempt records are available in [the pinned baseline](https://github.com/tuanminhpham/ledger-payment-bench/tree/c5aa6dc0dbd716559c351c66fe7810eefeb6868b/pilot).

## Design and units

Four schedules (1300–1303) each cross two target intervals (5,000 and 4,500 ms) with the original send order and its exact reverse within every consecutive pair. Thus there are 16 runs. We ran one schedule at a time, with four fresh networks on a single host. Networks within each schedule ran concurrently. Each network had seven Stellar Core processes, consisting of four validators, two submission nodes and one observer. The submission nodes peered through separate bidirectional FIFO relays with the same validator. All peers were local. We used Protocol 30 and the local timing override with a fixed 1,000 classic operation limit.

Each run scheduled 8,550 pre-signed, equal-fee, single-operation payments at 190/s for 45 seconds from 8,550 distinct sources. An account was used only once within the measured run. The two paths carried 4,275 sends each. The planned times and initial ledger phase match the original schedule. Node assignment alternates with schedule parity. `reversed=1` swaps which path and account receives each send slot within the pair. `first` identifies the path sent first, regardless of the original order. In the original schedules, the bursty path was second in 1300, 1301 and 1302, and first in 1303.

Both paths assign 20 ms to 360 bins and 120 ms to 90 bins, each bin lasting 100 ms. Five irregularly spaced bursts replace the regular nine-second cycle. Burst lengths and gaps are generated for each schedule subject to these fixed counts. The shuffled path keeps the original schedule's shuffled bins for the 45-second sending window. We applied a further 10 seconds of matched, nonrepeating delays while the queues drained. Assigned delays do not guarantee equal realized delay distributions. TCP preserves order and other work on the host may delay dispatch, forwarding or observation. Each schedule was also checked directly against the earlier schedules before export.

## Primary contrast

Pair indices 0 and 1, 2 and 3, and so on, within each run. Each pair scores +1 if the bursty payment is in a later ledger, −1 if it is in an earlier ledger, and 0 for the same ledger. All attempts succeeded. Divide the sum by **all pairs**, including ties, and multiply by 100. The result is the percentage-point difference between the two later-inclusion rates. Positive means the bursty payment was more often in the later ledger.

For each schedule and order, subtract the 5,000 ms value from the 4,500 ms value. Average across the two orders first and then the four schedules. The descriptive 95% t interval uses those four schedule means (three degrees of freedom). It assumes independent, approximately normal schedule contrasts and does not capture shared-host effects. The four schedules deliberately reuse the earlier planned arrivals. The schedule averages, send-order strata, alternative pairing shifted by one index, and leave-one-schedule-out means are in [the results file](tables/results.json). The earlier +1.65 pp estimate is a comparator. Inclusion in an interval does not establish replication. See `design.txt` for the rule fixed before execution.

## Secondary outcome

We also report the share of payments successfully observed within 5 seconds, using actual client dispatch and receipt of a complete observer ledger frame on the same monotonic clock. Verification then matches the transaction hash to a successful result. Timing excludes wallet notifications. The planned-dispatch calculation is a sensitivity check. `deadline_gain` and `deadline_path_gap` describe this timed outcome and should be distinguished from the primary score, which uses only ledger positions.

## Evidence and limits

- `tables/attempts.csv.zip` contains one CSV with transaction hashes, schedule identifiers, order, paths, times in monotonic seconds, inclusion ledgers and outcomes.
- `tables/runs.csv` contains node timing and relay diagnostics. `tables/traces.json` gives both delay sequences, initial phases, burst lengths and gaps.
- `tables/verified.jsonl` summarizes an independent re-read of each observer's raw XDR using `verify_xdr.py`. The audit checks observed transactions, payment operation results, source accounts, sequence numbers, fee bids, payment amounts and ledger links. Logs, private configuration, node keys, peer details and raw XDR are excluded. Rechecking raw frames requires access to the original environment or a fresh run.
- `tables/pairs.csv` and `tables/results.json` contain the statistics for the follow-up. `frozen.txt` preserves the pre-run file hashes. `SHA256SUMS` covers the exported files.
- These data support a controlled local sensitivity test. They do not estimate the effect of a public network configuration change or separate all changes between the previous and current batches.

## Optional fresh experiment

Use an isolated Linux environment and Stellar Core 30.0.0, revision `0e49751aa9ddf892302cca02cea7f3f5d97df9f1`. The original Ubuntu noble amd64 package had SHA-256 `2c1eb74aa1dcf1c4799feeb91cfaf3eb50667232308910165e6b7f8ddff19c30`. The CLI printed a non-release build warning. Keep local run directories private. They contain ephemeral credentials. From this folder, with the binary on PATH, use a clean directory for new data.

```sh
mkdir live
cp *.py *.sh requirements.txt live/
cd live
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
bash launch.sh
python3 extract.py
python3 score.py
python3 verify_xdr.py trials/*_????_? > tables/verified.jsonl
python3 verify_tables.py
```

Fresh timings, account keys and hashes will vary. The portable environment file omits machine-specific paths and uses the binary on PATH and the active virtual environment.
