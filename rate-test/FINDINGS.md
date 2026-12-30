# Paired payments at matched nominal capacity

**How much of the change survives a matched rate?** In [12 fresh runs](tables/summary.csv) with 68,400 payments, shortening the target from 5.0 s to 4.5 s changed the share of payment pairs in different ledgers by **−2.03 pp** at the same ledger cap. At the same nominal rate of 200 classic operations/s, the change was **+0.18 pp**. Its exploratory 95% interval includes zero. Four short schedules cannot establish equivalence.

## What changed across settings?

| Arm | Split pairs | Split rate | On time within 5 s | On time from plan | p95 from actual dispatch |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 638 / 11,400 | 5.60% | 18,375 / 22,800 (80.59%) | 80.51% | 5.82 s |
| B | 407 / 11,400 | 3.57% | 20,565 / 22,800 (90.20%) | 90.19% | 5.30 s |
| C | 658 / 11,400 | 5.77% | 19,818 / 22,800 (86.92%) | 86.91% | 5.54 s |

All 68,400 payments succeeded. A used 5.0 s and 1,000 operations per ledger. B used 4.5 s and 1,000. C used 4.5 s and 900. See [the design](README.md) and [the interactive plots](https://tuanminhpham.github.io/ledger-payment-bench/#capacity).

## Paired differences in split rates

| Schedule | B − A, fixed cap | C − A, equal nominal rate | B − C, fixed interval |
| --- | ---: | ---: | ---: |
| 2400 | −4.53 | −2.77 | −1.75 |
| 2401 | −2.39 | +0.11 | −2.49 |
| 2402 | −1.58 | +1.30 | −2.88 |
| 2403 | +0.39 | +2.07 | −1.68 |

Changes are percentage points. Every primary pair contains two successive sends on different paths. In the offset check, starting at the next send and keeping only opposite-path neighbors changes C minus A to +0.06 pp. Each arm then contains 5,710 eligible pairs. This sensitivity check changes which payments are compared.

## Uncertainty and interpretation

| Contrast | Split rate | On time within 5 s | On time from plan |
| --- | ---: | ---: | ---: |
| B − A | −2.03 pp [−5.26, +1.21] | +9.61 pp [+3.50, +15.71] | +9.68 pp [+3.54, +15.82] |
| C − A | +0.18 pp [−3.21, +3.56] | +6.33 pp [+3.13, +9.53] | +6.39 pp [+3.22, +9.57] |
| B − C | −2.20 pp [−3.12, −1.28] | +3.28 pp [−3.20, +9.75] | +3.29 pp [−3.18, +9.75] |

Brackets show exploratory 95% t intervals calculated across four paired schedule differences, with three degrees of freedom. They cannot account for a shared host or the short observation period. B minus C holds the target fixed. C minus A holds the nominal operation rate fixed but changes the batch size. The two contrasts sum to B minus A by construction.

[Exactly one payment met the deadline](tables/deadlines.csv) in 639, 399 and 600 of 11,400 pairs under A, B and C respectively. The split outcome was chosen after inspecting the earlier crossover. Its [earlier signed result](../crossover/FINDINGS.md) remains inconclusive. We specified the unsigned split comparison before this series. The private network used a common entry validator, a local timing override and one host. These estimates do not describe public traffic.
