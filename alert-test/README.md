# Can a fixed review queue catch more uneven pairs?

[Interactive ranking](https://tuanminhpham.github.io/ledger-payment-bench/#alerts) · [Design fixed before this check](https://github.com/tuanminhpham/ledger-payment-bench/blob/a19b8253c11b5b99cea4e26719082f7c095d2545/alert-test/design.md) · [Eight runner jobs](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52669486808)

**The frozen model passed the ranking criterion.** Among pairs with just one timely payment, the top 10% selected by boosted trees gave a mean within-run recall of 64.57%. The strongest reference, phase × load, captured 61.22%. The paired difference was +3.36 [+0.50, +6.21] percentage points [descriptive 95% t interval].

We selected ranking after the [first four hosted jobs](../transfer-test/FINDINGS.md) and recorded the new rule before these eight fresh jobs. The earlier Brier comparison remains unchanged. We used the same frozen models with the same inputs and 24 historical runs. Every workload used two distinct entry validators. The 32 new runs contributed 134,400 successful payments. After the initial ten seconds of each run, 44,800 pairs were eligible for scoring.

## Top-decile recall

| Method | Steady | Surge | Combined | Refit · combined |
|---|---:|---:|---:|---:|
| Arm mean | 10.00% | 10.00% | 10.00% | 10.00% |
| Phase bins | 64.61% | 56.12% | 60.37% | 60.37% |
| Phase × load | 64.66% | 57.77% | 61.22% | 62.42% |
| Logistic model | 58.26% | 41.60% | 49.93% | 58.81% |
| Boosted trees | 66.69% | 62.45% | 64.57% | 66.67% |

High recall is better. Each run contributes equally within a schedule. A tie at the cutoff shares the remaining slots proportionally. The combined 95% intervals below use eight paired schedule differences. We required higher mean recall against every reference under both traffic profiles and positive lower bounds for all four combined differences. All differences use unrounded means. The last column above is secondary. We refit every method on 40 runs by adding all 16 initial hosted runs and retained the same test jobs.

| Comparator | Frozen boost minus comparator, percentage points [95% interval] |
|---|---:|
| Arm mean | +54.57 [+49.70, +59.45] |
| Phase bins | +4.21 [+0.86, +7.55] |
| Phase × load | +3.36 [+0.50, +6.21] |
| Logistic model | +14.64 [+9.47, +19.82] |

Against the phase-by-load table the gain was positive in seven of eight jobs. An additional two-sided sign test gives p = 0.0703, illustrating uncertainty with eight jobs. Leaving out one job at a time gave a minimum mean gain of 2.40 percentage points. These two checks were added after scoring.

This shortlisting test uses scores computed with information available at dispatch under the stated 100 ms processing assumption. Selecting a top tenth **after** the run requires seeing the score distribution and is not a live policy. We did not reroute a payment or measure a prevented delay. [All score tables](tables/alerts.json) also retain Brier losses for both outcomes, per-workload results and the full refit. [Run-level scores](tables/alerts.csv) include one row per fit and run.

## Payment outcomes

| Series | Traffic | Individual timely | Split | Both late | Just one timely | Trade-off |
|---|---|---:|---:|---:|---:|---:|
| Hosted II | Steady | +7.14 [+1.97, +12.31] | −0.23 [−2.82, +2.35] | −6.89 [−11.93, −1.85] | −0.50 [−3.00, +2.00] | 4/8 |
| Hosted II | Surge | +10.15 [+7.62, +12.68] | +0.77 [−0.70, +2.24] | −10.40 [−12.53, −8.28] | +0.50 [−1.16, +2.16] | 4/8 |

C minus A in percentage points [descriptive 95% t interval]. The last column counts schedules with fewer both-late pairs and more pairs with just one timely payment. These are secondary outcomes for this sample. All networks use loopback within a runner. Provisioning several VMs cannot substitute for propagation across regions.

## Reproduce

Use the environment in the [main analysis instructions](../transfer-test/README.md). The offline tests use [archived payment attempts](tables/attempts.csv.zip), [diagnostics](tables/runs.csv) and [XDR audit summaries](tables/verified.jsonl). We verified the original runner archive hashes in [the provenance record](tables/hosts.json) before combining rows by column name. Run these commands in a clean checkout.

```sh
python3 transfer-test/reproduce.py
python3 alert-test/verify.py
python3 alert-test/evaluate.py
python3 tools/build_transfer.py
```

For a live repeat use the [workflow](../.github/workflows/transfer.yml) on a suitable Ubuntu host. It runs [prepare.py](prepare.py) in a fresh checkout to copy the fixed live driver and change only the accepted seed list. Eight new seeds (5200 to 5207) were used once each. Each job ran A and C in parallel for steady traffic, followed by A and C for surge traffic. As in the earlier check, raw node files, logs and credentials stay private.

## What changed when we matched inputs?

We ran this exploratory analysis after reading the ranking results. It reuses the same 32 runs. It is separate from the original decision rule. Run `python3 alert-test/ablation.py` to verify the [per-run recall](tables/ablation.csv) and [pooled counts](tables/ablation.json) from the payment records. The fits use the original 24 training runs and fixed tree settings.

| Scores used for the top tenth | Mean recall | Expected true alerts | Pooled precision |
| --- | ---: | ---: | ---: |
| Smoothed table | 61.22% | 1,686.63 | 37.65% |
| Trees on the same arm, phase and pressure bins | 55.85% | 1,568.40 | 35.01% |
| Trees on the interval, phase and pressure before binning | 59.82% | 1,692.41 | 37.78% |
| Trees on all 15 inputs | 64.57% | 1,802.36 | 40.23% |

The full model also uses information about earlier dispatches, frame timing and outstanding work. Its logistic comparator used the same 15 inputs and had 49.93% mean recall. The gain over the table disappeared when we restricted the trees to the table inputs. This supports testing the combination of features and model. We cannot attribute the gain to the algorithm alone.

There were 2,916 events among 44,800 scored pairs. We allowed 4,480 reviews in total. At a tied cutoff each tied item gets the same fractional chance of selection. The full scores yield about 116 more expected true alerts than the table across the same slots. Mean recall weights the four runs within each job equally and then averages jobs. Pooled precision divides expected true alerts by total review slots, so the order can differ. No operator acted on these alerts.
