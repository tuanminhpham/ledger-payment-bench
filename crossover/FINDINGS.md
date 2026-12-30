# Do faster ledgers mean faster payments?

The follow-up did not meet the pre-run criterion for a positive replication. The balanced shift was **+0.111 percentage points (pp)**. The interval spans both zero and the earlier +1.65 pp estimate. The 16 private Stellar Core runs produced 136,800 distinct successful payments, but only four matched schedules for assessing variation.

## How often did the bursty path enter a later ledger?

Gap = 100 × (pairs where bursty was later − pairs where shuffled was later) / all pairs. The shift subtracts the 5.0 s gap from the 4.5 s gap. Positive values mean a relative disadvantage for the bursty path at the shorter target. All numbers below use unrounded counts.

| Condition | Pairs per target | Gap at 5.0 s (pp) | Gap at 4.5 s (pp) | Shift (pp) | Exploratory 95% t interval (pp) |
|---|---:|---:|---:|---:|---:|
| Earlier periodic baseline | 17,100 | −0.298 | +1.351 | +1.649 | [−0.200, +3.498] |
| Irregular, original order | 17,100 | −0.988 | +0.392 | +1.380 | [−0.288, +3.048] |
| Irregular, reversed order | 17,100 | +0.263 | −0.895 | −1.158 | [−3.467, +1.151] |
| Irregular, bursty sent first | 17,100 | +0.234 | −0.287 | −0.520 | [−4.101, +3.060] |
| Irregular, bursty sent second | 17,100 | −0.959 | −0.216 | +0.743 | [−1.121, +2.607] |
| Irregular, both orders | 34,200 | −0.363 | −0.251 | +0.111 | [−1.808, +2.030] |

The first row uses the earlier experiment. Rows for original and reversed order divide the same follow-up sample as the two rows for bursty first and bursty second. They are alternative groupings, so adding all four rows would count each payment twice.

## Variation by schedule

| Schedule | Original (pp) | Reversed (pp) | Bursty first (pp) | Bursty second (pp) | Mean of orders (pp) |
|---|---:|---:|---:|---:|---:|
| 1300 | +0.959 | −2.643 | −2.643 | +0.959 | −0.842 |
| 1301 | +2.292 | +0.468 | +0.468 | +2.292 | +1.380 |
| 1302 | +0.094 | −2.082 | −2.082 | +0.094 | −0.994 |
| 1303 | +2.175 | −0.374 | +2.175 | −0.374 | +0.901 |

With the pairing offset by one send, the balanced estimate is +0.102 pp. Omitting one schedule at a time yields estimates between −0.312 and +0.480 pp. These checks reuse the same measurements.

## Inclusion counts and five-second deadlines

| Target | Bursty later | Shuffled later | Same ledger | On time from actual send | On time from planned send |
|---|---:|---:|---:|---:|---:|
| 5.0 s | 1,727 | 1,851 | 30,622 | 53,159 / 68,400 (77.72%) | 76.49% |
| 4.5 s | 705 | 791 | 32,704 | 62,173 / 68,400 (90.90%) | 89.70% |

The overall on-time rate changed by +13.178 pp from actual dispatch and by +13.203 pp from scheduled dispatch. By path, the changes from actual dispatch were +13.193 pp for the bursty path and +13.164 pp for the shuffled path. These clock-based changes answer a different question from the relative ledger position of a pair.

## What the follow-up can establish

Per-run 99th-percentile dispatch lag ranged from 550 to 1099 ms. Four networks shared a host. Arrival schedules were reused, and we did not rerun a concurrent periodic control. The comparison with the earlier trial cannot separate irregular spacing from host conditions. A fixed number of operations per ledger also gives the shorter target a higher nominal processing rate. The results apply to these private runs. See the README for data provenance, safeguards and reproduction instructions.
