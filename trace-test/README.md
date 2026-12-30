# Can a free worker capture early evidence of a deadline disagreement?

[Interactive results](https://tuanminhpham.github.io/ledger-payment-bench/trace/) · [Locked design](https://github.com/tuanminhpham/ledger-payment-bench/blob/c89b365fc2d1d31e92b9dbf6a93ebd96353c3a47/trace-test/design.md) · [Model and tuning](fit.md) · [Records and schema](format.md) · [Physical protocol](../trace-sites/)

A positive pair has exactly one successful receipt within five seconds of its own dispatch. A hit requires selecting that pair and taking the queue snapshot strictly before the earlier receipt. All positive pairs after warm-up enter the denominator. Early recall measures opportunity to inspect a path. The counters cannot prove that a particular payment was blocked there.

The adaptive score did not outperform the tuned clock in the primary test. The best reason to change the service policy comes from a descriptive replay. At five slots/s, serving the older queued alerts in arrival order caught 1.64%. Selecting a pair when service was available caught about 9.2% with either method. The algorithms and eligibility rules also differ.

## What ran?

The [campaign](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52692330510) ran four fresh private Stellar Core 30 networks in each of 32 jobs. Each job hosted two KVM guests with two validators apiece. Three votes were required. Two gateways and one observer shared the parent VM. This tests cross-guest execution, without physical isolation across sites. All 32 jobs completed in the original run. The independent XDR check accounted for all 672,000 payments. No replacement schedules were used.

[Earlier data](../burst-test/) supplied 176,400 pairs for fitting 45 boosted trees and selecting the best of 71 fixed offsets at each ledger target. The tuned rule uses 680 ms with 1,000 operations every 5 s and 760 ms with 900 every 4.5 s. The adaptive score combines its clock with a fitted disagreement probability. It discounts projected expiry and reduces the clock weight at two opportunities/s. At eight the weight is capped at the value for five. The trees stay frozen.

Spike shuffles 320, 220, 160, 120 and 80 payments/s within each five-second block. Wave rotates 60, 140, 290, 240 and 120. We tested each at five opportunities/s and separately with service alternating between two and eight in nominal five-second periods. The first third of each stream warms the system. This leaves 224,000 pairs and 12,800 shared readings. All nine policies made their 115,200 decisions before reading the current queues. Each method can select an eligible pair only once. No choice affects traffic.

## Primary endpoint

| Service and workload | Discordant pairs | Adaptive | Tuned clock | Difference in pp [95% CI] |
|---|---:|---:|---:|---:|
| 5/s · Spike | 5,753 | 8.30% | 8.27% | +0.037 [−0.166, +0.239] |
| 5/s · Wave | 5,454 | 10.11% | 10.13% | −0.021 [−0.382, +0.340] |
| 5/s · Both | 11,207 | 9.21% | 9.20% | +0.008 [−0.183, +0.198] |
| 2 or 8/s · Spike | 5,504 | 8.93% | 8.65% | +0.282 [+0.096, +0.469] |
| 2 or 8/s · Wave | 5,507 | 8.97% | 8.88% | +0.093 [−0.276, +0.462] |
| 2 or 8/s · Both | 11,011 | 8.95% | 8.76% | +0.188 [−0.011, +0.387] |

Average the two profile recalls within each job. Weight all jobs equally. Counts are pooled and need not give the same percentages. At five starts/s the paired two-sided t test gives p = 0.9327. Wins, losses and ties were 13, 12 and 7. The exact two-sided sign p-value is 1.0000. Omitting one job at a time gives mean differences from -0.025 to +0.050 pp. The primary rule required a lower bound above zero and a positive estimate in both profiles. A nonsignificant result does not establish equivalence.

## Matched comparisons

Each row subtracts the specified comparison from the adaptive score. Intervals are pointwise. Holm adjustment covers all five secondary tests. Only the first table contains the primary test.

| Service | Comparison | Difference in pp [95% CI] | Raw p | Holm p |
|---|---|---:|---:|---:|
| 5/s | Tuned clock + expiry | +0.010 [−0.179, +0.199] | 0.9153 | 1.0000 |
| 5/s | Static score | −0.015 [−0.066, +0.036] | 0.5419 | 1.0000 |
| 2 or 8/s | Tuned clock | +0.188 [−0.011, +0.387] | 0.0638 | 0.2553 |
| 2 or 8/s | Tuned clock + expiry | +0.209 [+0.001, +0.416] | 0.0493 | 0.2466 |
| 2 or 8/s | Rate held at five | +0.011 [−0.026, +0.048] | 0.5648 | 1.0000 |

None of the five secondary comparisons passed Holm correction. The pointwise interval versus expiry-aware timing at switching rates barely excludes zero (lower bound +0.001 pp). The adjusted p-value is 0.2466. See [the choice audit](overlap.py). At 5/s the model and tuned clock selected different pairs in 595 of 6,400 slots. Only the model hit in 53, only the clock in 51. Under changing service the adaptive and constant-rate versions diverged in 38 slots, with three exclusive hits each. Both made 921 hits in aggregate. Their small mean difference reflects weighting by schedule. This overlap check was added after inspecting the results.

## Choices made in the live runs

| Method | 5/s recall | Hits | Stale | Idle | 2 or 8/s recall | Hits | Stale | Idle |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Adaptive score | 9.21% | 951 | 347 | 0 | 8.95% | 921 | 315 | 0 |
| Tuned clock | 9.20% | 949 | 341 | 0 | 8.76% | 901 | 316 | 0 |
| Tuned clock + expiry | 9.20% | 949 | 341 | 0 | 8.74% | 898 | 316 | 0 |
| Static score | 9.22% | 954 | 340 | 0 | 8.97% | 924 | 308 | 0 |
| Rate held at five | 9.21% | 951 | 347 | 0 | 8.94% | 921 | 315 | 0 |
| 730 ms clock | 9.48% | 985 | 350 | 0 | 9.00% | 922 | 314 | 0 |
| Most recent pair | 5.10% | 549 | 0 | 0 | 5.33% | 563 | 0 | 0 |
| Planned adaptive | 9.05% | 933 | 343 | 0 | 8.39% | 879 | 315 | 0 |
| Planned clock | 8.97% | 927 | 339 | 0 | 8.31% | 866 | 314 | 0 |

The worker waits at least the reciprocal of the current rate from the last reading. Each policy can select one unused pair from the preceding second. A stale selection consumes a slot. Idle means no eligible pair was available. The two planning rules fit a set of pairs into successive slots assuming the current rate persists and serve the first to expire. The actual choice is recomputed at each tick.

## When is any early sample possible?

[Descriptive ceiling](https://github.com/tuanminhpham/ledger-payment-bench/blob/7811ef15eab1c92c5a030d57b8f58df6e7871634/trace-test/opportunity.md) computed by two independent matching algorithms. Every positive pair belongs to one of the first three categories in aggregate. Only the last column is an online policy.

| Slots/s | No usable tick | Competition for slots | Matched with hindsight | Adaptive recall |
|---|---:|---:|---:|---:|
| 5 | 0.00% | 76.54% | 23.46% | 9.21% |
| 2 or 8 | 0.00% | 76.44% | 23.56% | 8.95% |

The offline assignment can see both receipts. It bounds performance given these exact sampling times and the one-second eligibility rule. A different window or worker changes the bound.

## Two descriptive replays

[Replay protocol](https://github.com/tuanminhpham/ledger-payment-bench/blob/7559fc46623006183fadf0ea2e74b577e49567cc/trace-test/controls.md). The prior replaces the fitted risk by 13,107/176,400, leaving the timing rule, expiry discount and rate response intact. FIFO queues the earlier burst policy's 10% alerts, retaining stale work. Replays have no effect on the live service times. All three difference columns are percentage points with pointwise paired intervals.

| Slots/s | Prior recall | Adaptive − prior | FIFO recall | Adaptive − FIFO | Clock − FIFO |
|---|---:|---:|---:|---:|---:|
| 5 | 9.21% | +0.002 [−0.189, +0.192] | 1.64% | +7.564 [+6.663, +8.464] | +7.556 [+6.581, +8.530] |
| 2 or 8 | 8.76% | +0.188 [−0.011, +0.387] | 1.54% | +7.410 [+6.481, +8.340] | +7.222 [+6.348, +8.097] |

Both service-time policies exceeded the FIFO replay on all 32 schedules at 5/s. The comparison changes more than one aspect of the policy. A less complex fixed rule remains a credible choice on these workloads. Replacing only the learned probability by a constant under the same timing function changed the 5/s estimate by less than 0.002 pp.

## Timing and queue diagnostics

Recall columns show adaptive / tuned clock. Peak uses seconds planned at 240 or more payments/s. Other columns require at least 250 ms of advance warning or a hit with at least one nonempty upstream queue. The nonempty count covers all 6,400 readings per regime. Elapsed time runs from the end of warm-up through the final sample. Selection time includes joint policy selection and the queue read.

| Slots/s | Peak recall | 250 ms recall | Nonempty hit recall | Nonempty | Mean elapsed (s) | Selection p95 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| 5 | 4.68% / 4.83% | 7.65% / 7.68% | 7.10% / 7.13% | 4,988 | 20.065 | 1.059 |
| 2 or 8 | 4.90% / 4.76% | 7.40% / 7.36% | 7.19% / 7.00% | 5,008 | 20.067 | 1.083 |

## Reproduce the analysis

From this directory, use Python 3.12 with NumPy, SciPy and scikit-learn. See [the fit instructions](fit.md) for exact training versions. No network access or Core installation is needed for replay.

```sh
sha256sum -c frozen.txt
sha256sum -c SHA256SUMS
python3 -m unittest discover -v
python3 fit_rank.py
python3 analyze.py
python3 independent.py --deep
python3 replay_controls.py
python3 overlap.py
```

The [measurement workflow](../.github/workflows/trace.yml) uses a private network namespace with pinned runtime packages. Trigger it manually in a compatible checkout for new measurements. It does not replace archived observations. For verifying the original tables, [sources.json](tables/sources.json) binds run IDs, artifact digests and file hashes. See [all computed results](tables/results.json) and [the additional replays](tables/controls.json).

The analysis uses the recorded service ticks. It cannot predict the throughput of a complete production tracer. There are no customer payments or measurements from independent regions.
