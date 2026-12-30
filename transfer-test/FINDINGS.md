# What carried over to new traffic?

[Interactive results](https://tuanminhpham.github.io/ledger-payment-bench/#transfer) · [Methods](README.md) · [Per-run outcomes](tables/summary.csv) · [All paired contrasts](tables/results.json)

The 48 new runs involved 201,600 successful payments. Every four-cell schedule used separate entry validators. We tested two workloads and a new relay delay distribution. Local and hosted results refer to separate schedules.

## Shorter ledger targets at the same nominal rate

| Series | Traffic | Individual timely | Split | Both late | Just one timely | Trade-off |
|---|---|---:|---:|---:|---:|---:|
| Local | Steady | +8.60 [+6.91, +10.29] | +0.81 [−1.43, +3.05] | −8.77 [−10.95, −6.59] | +0.33 [−1.72, +2.38] | 5/8 |
| Local | Surge | +6.63 [+3.54, +9.72] | +3.07 [+1.06, +5.08] | −7.88 [−11.13, −4.62] | +2.49 [+0.28, +4.70] | 7/8 |
| Hosted I | Steady | +10.94 [+5.93, +15.95] | +0.88 [−1.75, +3.51] | −11.13 [−17.36, −4.91] | +0.38 [−2.48, +3.25] | 3/4 |
| Hosted I | Surge | +8.74 [+2.69, +14.79] | +0.58 [−4.57, +5.74] | −8.73 [−15.72, −1.75] | −0.01 [−4.40, +4.38] | 2/4 |

Each number is the mean C minus A change in percentage points [descriptive 95% t interval]. The last column counts schedules with fewer both-late pairs **and** more pairs with just one timely payment. The two rows for each series share a schedule set. The unit of analysis is a schedule, not an individual payment. A positive change in individual timeliness can coexist with an increase in splits.

## Can the model forecast exactly one timely payment?

| Method | Local steady | Local surge | Local all | Hosted steady | Hosted surge | Hosted all |
|---|---:|---:|---:|---:|---:|---:|
| Arm mean | 0.05020 | 0.07492 | 0.06256 | 0.05144 | 0.07794 | 0.06469 |
| Phase bins | 0.03953 | 0.05756 | 0.04855 | 0.04367 | 0.06166 | 0.05267 |
| Phase × load | 0.03921 | 0.05679 | 0.04800 | 0.04388 | 0.06129 | 0.05259 |
| Logistic model | 0.04976 | 0.09382 | 0.07179 | 0.05157 | 0.09023 | 0.07090 |
| Boosted trees | 0.04107 | 0.05682 | 0.04895 | 0.04443 | 0.06021 | 0.05232 |

Brier scores are average squared probability errors. Lower is better. We required improvement against all four comparators in both workloads and a positive lower 95% bound against each one across schedules. Local did not pass the joint criterion. Against the phase-by-load table the mean reduction in Brier loss was −0.00094 [−0.00292, +0.00104]. Hosted I did not pass the joint criterion. Against the phase-by-load table the mean reduction in Brier loss was +0.00027 [−0.00635, +0.00688]. This precludes a general claim of better probability forecasts.

[Score tables](tables/scores.json) include performance on individual late payments and retrospective alert recall. On the four hosted schedules, top-decile recall was 59.04% for boosting versus 51.48% for the strongest reference. This exploratory signal motivated an [independent check on new jobs](../alert-test/). It is separate from the original probability criterion.

## Does the result also hold for the previous aggregate task?

| Series | Arm mean | Paired prefix | Ridge | Trees | Mean minus trees [95% interval] |
|---|---:|---:|---:|---:|---:|
| Local | 2.496 | 3.089 | 2.580 | 2.573 | −0.076 [−0.188, +0.035] |
| Hosted I | 2.749 | 3.165 | 2.744 | 2.720 | +0.030 [−0.416, +0.475] |

Mean absolute error in percentage points. Lower is better. Each run contributed a single forecast of the rate in its last 12 seconds using its first 12 seconds and a six-second gap. All four methods were fit on 24 earlier runs. The [aggregate analysis](aggregate-plan.md) includes the checks against all 16 earlier held-out targets. [All estimates](tables/aggregate.json) and [run-level errors](tables/aggregate.csv) are available.

## Public context

Across six windows of 200 public ledgers, the median interval within a window was 5,000 ms and the 95th percentile was 5,003 ms. The median transaction-set operation count was 547 and the 95th percentile was 972. This snapshot contextualizes the reference timing. It cannot establish individual deadlines or the timing of public submissions.
