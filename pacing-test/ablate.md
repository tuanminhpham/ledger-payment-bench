# Which budget inputs change decisions?

This additional replay checks the spending model after separating its inputs. It leaves the original live comparisons unchanged. Every replay uses the same frozen trees, boosted risk score, five payment timing and load features, and actual earned allowance. Each variant maintains its own credit history. A model input may be hidden even while the executor enforces the true balance and exact 10% quota.

| Variant | Balance seen by model | Credit cycle and remaining horizon seen by model | Margin cutoff |
| --- | --- | --- | --- |
| pace | Actual | Actual | Zero |
| no_balance | 5 | Actual | Zero |
| no_clock | Actual | Position 0, 100 remaining | Zero |
| fixed | 5 | Position 0, 100 remaining | Zero |
| fixed_tuned | 5 | Position 0, 100 remaining | Recalibrated |

The full policy must reproduce every recorded live choice. For the four alternatives we apply the recorded shared decision end time, without claiming a new latency measurement. A late review consumes a credit and earns no hit. The table holds only the budget clock fixed. The payment features, including ledger phase, remain time varying.

For the tuned static comparison, compute the clamped margins on the 48 prior [development runs](../live-test/tables/). Within each traffic profile and arm, form a sorted pool of N margins and try zero plus the values at indices floor((N − 1)k/100) for k from 0 through 100, indexed from zero. Choose the cutoff maximizing mean pre-receipt recall over the 12 runs. Break ties by proximity to zero, then by smaller value. [The four cutoffs](static.json) are separate from the original live policies.

The most informative contrast is pace minus fixed_tuned. Report all four differences in mean run recall, with equal weights for the four runs in each job and descriptive paired 95% t intervals over 12 jobs. This is a diagnostic comparison. Clamping can create states unlike those observed in normal operation. A decrease would show sensitivity to the hidden inputs under this intervention. It cannot establish superiority over all models trained without those inputs.

Run the following from the directory containing this file, after verifying the original decision replay.

```sh
python3 ablate.py --calibrate
python3 ablate.py
```
