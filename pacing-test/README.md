# Spend an alert now or save it for later?

[Interactive comparison](https://tuanminhpham.github.io/ledger-payment-bench/pacing/) · [Design at launch](https://github.com/tuanminhpham/ledger-payment-bench/blob/2b845748721c85ad6de6be31548add54069e62e5/pacing-test/design.md) · [Live jobs](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52678480252) · [Reproduce the policy](pacing.md) · [Record hashes](tables/sources.json)

A client sends two independent payments through different entry validators. The event of interest is exactly one observed within five seconds of its own dispatch. A successful alert must finish before either payment's observer frame is received. The gateway logs alerts in shadow mode. No alert changes a route. The client uses one clock.

## Main test

Each of twelve hosted jobs launched two Linux guests. Each guest ran two validators with a three-vote threshold. The parent VM ran the submitters and observer. These are separate kernels on a common host. [The independent-site runner](../sites/) is a separate protocol. No physical-site or WAN results are reported here.

We verified 201,600 payments, with 4,523 positive pairs among 67,200 decisions after warm-up. All 12 methods made a decision on every eligible pair. 67,200 decisions finished before first receipt. The 95th percentile from second dispatch to the end of all decisions was 2.03 ms. Policy computation accounted for 0.259 ms at its own 95th percentile.

Each method earned one credit per ten eligible pairs, spent exactly 6,720, never borrowed, and could carry at most ten unless noted. The second recall column requires at least 250 ms of advance warning. Peak measures the busiest rolling second. Means give each of four conditions equal weight within each job and each job equal weight. Counts pool all runs.

| Online rule | Recall | ≥250 ms | Early hits | Peak/s | Learned trees minus row, pp [95% interval] |
| --- | ---: | ---: | ---: | ---: | ---: |
| Learned allocation with trees | 29.43% | 29.42% | 1,125 | 22 | Reference |
| Original tree cutoff | 25.51% | 25.51% | 1,032 | 22 | +3.93 [−1.41, +9.26] |
| Recalibrated cutoff | 27.16% | 27.16% | 1,077 | 22 | +2.28 [−2.56, +7.11] |
| Balance-dependent cutoff | 25.33% | 25.33% | 1,023 | 22 | +4.10 [−1.59, +9.79] |
| Ledger phase | 26.95% | 26.95% | 1,080 | 22 | +2.49 [−2.39, +7.37] |
| Phase and load | 26.63% | 26.63% | 1,059 | 22 | +2.81 [−1.73, +7.35] |
| Learned allocation with phase | 29.67% | 29.67% | 1,143 | 22 | −0.23 [−1.44, +0.97] |
| Learned allocation with table | 29.82% | 29.82% | 1,136 | 22 | −0.38 [−1.30, +0.53] |
| Every tenth pair | 10.18% | 10.17% | 464 | 14 | +19.25 [+15.69, +22.81] |
| Logistic model | 24.10% | 24.10% | 937 | 22 | +5.33 [+0.65, +10.01] |

The learned policy did not clear the five-control test. Its gain over the recalibrated cutoff remained uncertain. The first five controls after the reference define the joint test. The other rows are secondary. Two further legacy methods can bank 100 credits and are reported only in [the full table](tables/outcomes.csv). Inference is conditional on this training set, workload and placement. See [job-level differences and sign tests](tables/summary.json).

**What did the faster target change?** Comparing C (4.5 s and 900 operations) with A (5 s and 1,000 operations), both nominally 200/s, increased individual timeliness in 22 of 24 contrasts. In 13 contrasts fewer pairs were both late but more had one late payment. On-time rates changed by +6.11 pp at steady load and +6.77 pp during surges. Exactly-one-timely rates changed by −0.11 [−1.04, +0.82] and +0.92 [−0.79, +2.63] pp. The two arms also change batch size.

**Did the gain travel across workloads?** The learned rule versus the recalibrated cutoff reached 39.32% versus 34.18% under steady traffic, then 19.55% versus 20.14% during surges. Pooled across all 6,720 alerts per rule, it caught 1,125 cases versus 1,077. Pooled hit counts weight the two traffic patterns differently from the main estimate.

## Which part mattered?

The policy combines timing information with the opportunity cost of spending. The extra [state-masking analysis](https://github.com/tuanminhpham/ledger-payment-bench/blob/48703baa887ea2eb52cc347a01539f6e2765feb6/pacing-test/ablate.md) was specified while the experiment was running, before its records were inspected. Hiding balance and horizon, then calibrating a cutoff on old data, yielded 28.25%. The full policy changed recall by +1.18 [−0.60, +2.96] pp. The masked policy still saw ledger phase and load. This comparison measures sensitivity to its inputs and does not isolate the effects of retraining.

With a complete view of each run, unrestricted ranking reached 62.35% for tree scores. Enforcing the same ten-credit contract while still knowing future scores gave 31.57%. The outcome-aware ceiling was 63.80%. Only that last quantity bounds attainable recall. [Definitions and tie handling](oracle.md).

**Why order matters.** We held the number of positive pairs fixed in each run. The ten-credit hit ceiling with all labels known was 63.80%. After 500 permutations per run it was 80.54% when shuffling only within ledger-phase bins, and 97.59% when shuffling across the entire run. The within-phase change was +16.75 [+13.12, +20.37] pp. This exploratory [ordering check](clustering.py) ignores lead time, preserves the review contract and breaks other features of the traffic. The change in the within-phase gap for C minus A was −2.96 [−12.69, +6.78] pp under steady traffic and −7.60 [−15.68, +0.49] pp under surge traffic. These are paired schedule contrasts with synthetic network delays and do not identify a general effect of shortening cadence.

A separate exploratory [queue replay](queue_check.py) put every alert through an initially idle, first-in first-out worker with a fixed 200 ms service time. Starting a trace before receipt instead of merely issuing an alert gave 10.48% for the learned policy at five starts per second. Service time is illustrative. This is neither a live operator test nor an optimized time-based schedule.

## Data and provenance

- [Block records](tables/sources.json) identify job artifacts and SHA-256 digests. Each numbered directory contains all attempts, decisions, XDR reconciliation, network summaries and workload diagnostics. The archived decisions include all methods on the same pairs. Only synthetic test traffic was used.
- [Outcome table](tables/outcomes.csv) has one row per run and method. Payment totals repeat across methods. [Hindsight results](tables/oracle.csv), [state masking](tables/ablation.json) and [queue replay](tables/queue.json) are offline analyses.
- Eleven original jobs completed. Job 7108 was cancelled after three conditions following a long guest build. The [startup exception recorded before the retry](startup.md) selected the [complete replacement](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52679979562) on the original schedule. No partial conditions were mixed or included as new replications.

## Reproduce

Use Python 3.12 from the repository root. The first group requires only the standard library and checks the published records without starting Core.

```sh
(cd pacing-test && sha256sum -c frozen.txt && sha256sum -c SHA256SUMS)
python3 pacing-test/verify.py
python3 pacing-test/replay.py
python3 pacing-test/analyze.py
python3 pacing-test/oracle.py
python3 pacing-test/ablate.py --calibrate
python3 pacing-test/ablate.py > /tmp/pacing-ablation.json
cmp /tmp/pacing-ablation.json pacing-test/tables/ablation.json
python3 pacing-test/queue_check.py
python3 pacing-test/clustering.py
python3 tools/build_pacing.py --check
```

To verify the fit, install the [offline dependencies](../transfer-test/requirements.txt) in a virtual environment and run the following.

```sh
python3 pacing-test/fit_pacing.py
python3 pacing-test/test_pacing.py
python3 pacing-test/test_online.py
python3 pacing-test/audit.py
```

For a fresh measurement run the [workflow](../.github/workflows/pacing.yml) manually. Use disposable virtual machines and a private network. A repeat will have different timings, transaction identifiers and outcomes. Do not combine a second realization with the published test set.
