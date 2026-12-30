# Payment alerts under two new burst patterns

[Interactive results](https://tuanminhpham.github.io/ledger-payment-bench/burst/) · [Frozen protocol](https://github.com/tuanminhpham/ledger-payment-bench/blob/21ff0ab17c36e46e5b4d092ae3971fb8bdf33d1b/burst-test/design.md) · [Live jobs](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52686966450) · [Peak model](burst.md) · [Job records](tables/) · [Long CSV](tables/outcomes.csv)

A payment is timely when this observer receives its successful ledger frame within five seconds of dispatch. The target is a pair of independent payments with exactly one timely member. At the second dispatch, a policy can issue an alert. It gets credit only for decisions completed strictly before the first receipt. The alert does not prevent a delay or change the transaction.

## What changed?

Earlier learning used steady 100 payments/s and a shuffle of 120 and 240/s. We trained a local quadratic logistic model using only earlier records. The test changes the traffic schedule and uses new private networks. Flash retains the old surge mean but pairs 80 with 280/s. Train changes both the mean and the persistence of high load with cyclic shifts of 260, 260, 110, 110 and 110/s. Level holds 140/s. Traffic generators are known in advance. No new run was used for training.

The model projects recent ledger receipts to a common clock, estimates a correction to the risk peak and opens a review window as a function of remaining credits and recent arrivals. Each method starts empty, earns one review per ten pairs, can carry ten, spends before overflow and drains by the known end. All 14 policies see the same stream and finish with the same volume. The 30-second streams exclude a ten-second warm-up from alerting. All payments count in verification.

| Evaluation | Target pairs | Fitted peak | Earlier allocator | Difference, pp [95% CI] |
|---|---:|---:|---:|---:|
| Both bursts, primary | 10,311 | 23.57% | 19.72% | +3.85 [+2.58, +5.12] |
| Flash | 5,314 | 22.95% | 19.90% | +3.05 [+1.51, +4.59] |
| Train | 4,997 | 24.18% | 19.53% | +4.65 [+2.93, +6.37] |
| Level | 2,796 | 39.37% | 26.85% | +12.52 [+8.48, +16.55] |
| Both bursts, target 5 s | 5,321 | 24.10% | 20.13% | +3.98 [+1.86, +6.09] |
| Both bursts, target 4.5 s | 4,990 | 23.03% | 19.30% | +3.72 [+2.09, +5.35] |

Each job contributes its mean of Flash and Train recall. Each job has equal weight. The table reports subgroup diagnostics alongside the prespecified combined test. Each target uses 18 distinct jobs, so the arm rows do not identify a paired target effect. A uses 1,000 operations in 5 s and C uses 900 in 4.5 s.

**Decision.** The gain was +3.85 [+2.58, +5.12] pp (p < 0.0001). Both burst profiles improved and the primary test passed. Across the 36 paired differences, there were 32 wins, 4 losses and 0 ties. The exact two-sided sign test gives p < 0.0001. Leave-one-job-out means range from +3.60 to +4.08 pp. An exploratory stratified bootstrap with 100,000 draws gives [+2.64, +5.06] pp.

## Where does the improvement come from?

On the two burst profiles, the fitted policy used **12,600 alerts**, detected **2,336** of **10,311** target pairs before receipt, and attained **23.57%** mean recall. The count ratio (22.66%) gives large event sets more weight. Differences use unrounded run rates. All 14 methods used the same number of alerts within each run.

| Comparator | Early hits | Recall | Fitted minus comparator, pp [95% CI] | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|
| Earlier learned allocator | 1,962 | 19.72% | +3.85 [+2.58, +5.12] | <0.0001 | — |
| Fixed 700 ms lead | 2,368 | 23.85% | −0.28 [−0.86, +0.29] | 0.3249 | 0.3249 |
| Latest receipt only | 2,208 | 22.12% | +1.44 [+0.38, +2.50] | 0.0092 | 0.0276 |
| Fixed 80 ms opening | 2,383 | 24.03% | −0.46 [−1.00, +0.08] | 0.0914 | 0.1828 |
| Phase table | 1,958 | 19.84% | +3.73 [+2.09, +5.36] | <0.0001 | 0.0002 |
| Phase × pressure | 1,760 | 17.73% | +5.83 [+4.32, +7.35] | <0.0001 | <0.0001 |
| Original tree cutoff | 1,801 | 18.00% | +5.57 [+3.81, +7.33] | <0.0001 | <0.0001 |
| Recalibrated cutoff | 1,866 | 18.96% | +4.61 [+3.03, +6.18] | <0.0001 | <0.0001 |
| Credit-dependent cutoff | 1,793 | 18.00% | +5.56 [+3.77, +7.36] | <0.0001 | <0.0001 |
| Logistic risk score | 1,399 | 13.75% | +9.82 [+8.07, +11.57] | <0.0001 | — |
| Every tenth pair | 1,013 | 9.71% | +13.86 [+12.22, +15.50] | <0.0001 | — |
| Learned allocator with phase | 2,019 | 20.12% | +3.44 [+2.20, +4.69] | <0.0001 | — |
| Learned allocator with phase × pressure | 2,069 | 20.73% | +2.83 [+1.34, +4.33] | 0.0005 | — |

The first row is the sole primary comparison. The next eight have Holm-adjusted p-values. A positive contrast with adjusted p below .05 qualifies only after the primary test passes. Other checks are descriptive. Intervals are pointwise, two-sided paired t intervals. Six of eight comparisons passed Holm correction. Projecting multiple receipts helped by +1.44 pp over the latest receipt alone. Neither fitting the peak nor adapting the opening showed a gain over its matched fixed rule.

**How much spending was mandatory?** To avoid overflow or drain the balance, the contract forced 8,254 of 12,600 burst alerts. These caught 553 targets versus 303 for the old rule. Forced selections depend on earlier decisions. This breakdown cannot isolate a causal effect. In total the new rule caught 374 additional cases, pooling counts across both streams. The difference between forced hits accounts for 250 of this net count.

How often did fitting change a choice? Compared with the 700 ms rule, the learned policy swapped out 1,044 of 12,600 reviews over the two burst profiles. The new selections caught 404 target pairs early. The displaced selections would have caught 436. These pooled counts are descriptive. [Compare the overlaps](tables/stress.json).

We also [tuned one fixed lead](tuned_lead.md) on the two historical surge series. The selected 730 ms lead reached 24.00% in replay. Fitted minus tuned was −0.43 [−0.72, −0.15] pp. This check uses the original common computation end time. It was added after launch and before retrieving the new tables. [Diagnostic plan](diagnostics.md).

## When is a warning useful?

| Diagnostic | Target pairs | Fitted peak | Earlier allocator | Difference, pp [95% CI] |
|---|---:|---:|---:|---:|
| High seconds at 260 or 280/s | 8,104 | 17.26% | 15.78% | +1.48 [+0.06, +2.90] |
| Low seconds at 80 or 110/s | 2,207 | 41.89% | 30.88% | +11.02 [+7.09, +14.94] |
| FIFO service at five starts/s | 10,311 | 1.27% | 1.23% | +0.04 [−0.34, +0.41] |

High and low seconds use the planned rate and combine target counts across Flash and Train within job. Alerts come from the original full streams, without resetting balances. Jobs with undefined denominators are omitted only from that diagnostic (0 high, 0 low). The service replay uses separate empty queues for every policy and run. It starts work in order, keeps expired requests, assumes 200 ms per trace and averages the two run recalls per job. It is not a field measurement.

During seconds scheduled at 260 or 280 payments/s, mean recall was 17.26% versus 15.78% for the earlier allocator. The difference was +1.48 [+0.06, +2.90] pp. The lower-rate seconds gave +11.02 [+7.09, +14.94] pp. In the peak seconds the new rule detected 1,406 cases with 8,204 alerts. The older allocator detected 1,256 cases with 8,922 alerts. Only the whole-stream budgets were matched. At five trace starts per second in a FIFO replay, recall at service start was 1.27% versus 1.23% for the earlier allocator. The change was +0.04 [−0.34, +0.41] pp. Expired work stayed in the queue. Requiring at least 250 ms warning gave a burst difference of +3.85 [+2.58, +5.12] pp. The new method issued up to 24 alerts in a rolling second across all streams. The observed p95 time from second dispatch through all 14 decisions was 1.97 ms. This includes submitting the second transaction. The planned second can differ from the actual second if a send is delayed. See [per-run lags](tables/9100/runs.csv).

## How to reproduce

Each of 36 jobs used a parent VM with two submitters and one observer and two guests with two validators each. Three of four votes require both guests. All three systems in a job share hardware. The jobs generated 108 separate private Core networks and verified 529,200 distinct transactions. Every rule decided on 176,400 pairs, with 17,640 alerts. The original jobs for 9109 and 9112 timed out. Complete, same-seed replacements supplied their records. See [startup exceptions](startup.md). Execution summaries were generated from the observer XDR on each runner. These burst measurements omit individual transaction IDs. Each frame in the network table gives its receipt time and count. Each numeric pair row gives only the two dispatch times and ledger numbers. Rows follow the job order defined in [the generator](burst_schedule.py). A complete [three-site extension](../burst-sites/) includes offline checks only.

## Verifying the public measurements

[The public reader](pairs.py) recovers the timing of every pair from these four numbers, the generated schedule, stream origins and the measured frame counts. It checks that all submissions succeeded against the XDR summaries. It uses a per-row checksum in memory for the scorer’s uniqueness check. This checksum identifies a timing record. It cannot attest to a transaction on the network. The separate transaction-identity audit was performed on original runner exports before removing identifiers. No code can recover those identifiers from this public projection alone.

The recorded policy decisions include only timing, scores, counts and actions. The raw XDR streams, original attempts archives, account keys and runtime configuration are excluded. The original archive and member digests are in [sources.json](tables/sources.json). The checksums of the published projection appear in [SHA256SUMS](SHA256SUMS).

Run from this directory with Python 3.12.

```sh
sha256sum -c frozen.txt
sha256sum -c SHA256SUMS
python3 -m unittest discover
python3 pairs.py
python3 tuned_lead.py
python3 -m pip install -r ../transfer-test/requirements.txt
python3 fit_burst.py
python3 audit.py
python3 sensitivity.py
python3 ../tools/build_burst.py --check
```

The public reader compares all measured decisions, run summaries, adjusted tests, peak and queue diagnostics and the 730 ms replay. [audit.py](audit.py) independently reconstructs all scores and actions from the numeric pairs. Use --raw for the additional transaction-identity check on original runner exports. The separate runner checks in verify.py, analyze_results.py, replay.py, stress.py and tuned_lead.py --replay require the original attempts archives in their respective job directories. The historical fit uses only the two older studies. See [the model description](burst.md). [The workflow](../.github/workflows/burst.yml) runs private networks without external payment traffic. New wall-clock runs can differ from these samples. The scripts above check the archived trials. An alert is a decision to inspect a pair. Its value depends on what the operator can still record when service actually starts.
