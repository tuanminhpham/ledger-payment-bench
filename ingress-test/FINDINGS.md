# What changed with distinct entry validators?

**Two paths, two entry validators.** In the [latest 16 runs](tables/summary.csv), shortening the target at equal nominal capacity changed the split rate by **+1.54 pp** with contrasting delay traces and **+1.38 pp** with identical assigned delays. The difference was **+0.17 pp**. The exploratory 95% interval was −5.16 to +5.49 pp. Each estimate uses four paired schedules. We calculated differences before rounding. The interval includes zero. This check leaves the direction of the interaction uncertain and does not establish equivalence.

[Interactive measurements](https://tuanminhpham.github.io/ledger-payment-bench/#ingress) · [Design and checks](README.md) · [Summary per run](tables/summary.csv)

## Counting pairs and payments

Each row contains 11,400 pairs or 22,800 individual successful payments. The three deadline columns count mutually exclusive pair outcomes. The last column is the share of individual payments observed within five seconds of actual dispatch. Pairs can split and still both meet their deadline.

| Assigned delays | Arm | Split pairs | Both on time | One on time | Both late | On-time payments |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Contrasting | A | 724 (6.35%) | 8,651 | 733 | 2,016 | 79.10% |
| Contrasting | C | 900 (7.89%) | 9,689 | 885 | 826 | 88.87% |
| Identical | A | 621 (5.45%) | 8,925 | 630 | 1,845 | 81.05% |
| Identical | C | 778 (6.82%) | 10,017 | 749 | 634 | 91.15% |

A uses 1,000 classic operations every 5.0 seconds. C uses 900 every 4.5 seconds. Both have a nominal limit of 200 operations/s. A change of cadence at this rate still changes ledger size.

## Differences across schedules

| Schedule | C − A, contrasting | C − A, identical | Contrasting minus identical |
| --- | ---: | ---: | ---: |
| 3500 | +3.72 | +0.63 | +3.09 |
| 3501 | +0.81 | +0.07 | +0.74 |
| 3502 | +0.60 | +5.23 | −4.63 |
| 3503 | +1.05 | −0.42 | +1.47 |

Each value is a percentage-point change in split risk. The next table reports mean changes and exploratory 95% t intervals over four schedule contrasts. Each schedule is weighted equally.

| Assigned delays | Split pairs | Exactly one timely | Individual payments on time |
| --- | ---: | ---: | ---: |
| Contrasting | +1.54 pp (−0.78 to +3.87 pp) | +1.33 pp (−1.18 to +3.84 pp) | +9.77 pp (−1.19 to +20.73 pp) |
| Identical | +1.38 pp (−2.76 to +5.52 pp) | +1.04 pp (−3.39 to +5.48 pp) | +10.10 pp (−0.19 to +20.40 pp) |
| Difference of changes | +0.17 pp (−5.16 to +5.49 pp) | +0.29 pp (−5.46 to +6.04 pp) | −0.33 pp (−14.48 to +13.82 pp) |

The comparison holds the entry routes fixed within the series. The earlier [common-entry series](../rate-test/FINDINGS.md) used different schedules, so a comparison between series cannot establish a routing effect.

## Can earlier measurements predict later deadline outcomes?

The [offline comparison](forecast-plan.txt) used calibration data from eight earlier runs and test data from the 16 runs in this series. All methods predict the same 1,140 pairs in the last 12 seconds of each run. The three history-based estimates use the first 1,140 pairs in the first 12 seconds. The intervening six seconds leave time to observe the earlier deadlines. The code checks actual send times.

| Estimate | Contrasting delays | Identical delays | All runs |
| --- | ---: | ---: | ---: |
| Earlier runs only | 1.053 | 2.445 | 1.749 |
| Separate path rates | 8.617 | 6.636 | 7.626 |
| One-second bins | 4.530 | 4.726 | 4.628 |
| Paired history | 3.443 | 3.004 | 3.224 |

Values are mean absolute error in percentage points. Lower is better. The mean learned from earlier runs alone had the lowest error in both delay conditions. The average error of paired history minus the error using per-second path rates was **−1.40 pp** with an exploratory interval of −3.32 to +0.52 pp. That interval includes zero. These four local schedules do not establish a reliable prediction advantage. See [run-level errors](tables/forecast.csv) and [the recorded estimates](tables/forecast.json). Roundoff can affect displayed differences.
