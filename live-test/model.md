# Live scoring with a fixed number of reviews

Each rule spends one credit per alert. All rules start with zero credits and earn one on every tenth eligible pair. At the end of each 30-second run each has reviewed exactly 10% of eligible pairs. No rule can spend future credits. Alerts are recorded in shadow mode and do not change how a payment is sent.

## What the scorer sees

At the second dispatch in a pair, the rule receives the send history and a prefix of observer frames. A frame must have been fully read more than 100 ms before dispatch **and** have been decoded and available by dispatch. The scorer uses the timestamp and transaction count of each payment-bearing frame, with the first dispatch as the fallback clock origin. It has no access to pair labels, transaction identities, future frame times or future scores. Log timestamps use the client’s monotonic clock.

The first ten planned seconds initialize the histories without earning credits. After this warm-up, there are 1,000 eligible pairs at steady load and 1,800 under surges. A positive outcome means exactly one payment met its five-second deadline. Reviewing the pair cannot establish that a delay could have been prevented.

## Training and calibration

We used 112,800 pairs from 72 earlier runs. The 24 runs at 190 payments/s contributed 45,600 pairs. The earlier [workload transfer experiment](../transfer-test/) contributed 67,200. We used another 44,800 pairs from the 32 earlier [ranking runs](../alert-test/) to set the live thresholds. All of these records are development data here. The live trials use new schedules.

We reused the [feature definitions and estimators](../transfer-test/model-plan.md). The grid refines phase bins with normalized outstanding load. Logistic regression and 50 boosted trees use all 15 timing and load features. A periodic rule reviews each tenth pair. The four fitted methods and the periodic control bank at most ten credits. A sensitivity check gives the grid and trees room to bank 100 credits without increasing their total allowance. Each larger buffer has its own calibrated cutoff, so this comparison includes recalibration.

For each method, ledger setting and buffer, we tried cutoffs at score percentiles from 0 to 100 in steps of 0.5. We replayed the credit rule on the 16 calibration runs for that setting. We kept the cutoff with the highest mean run-level recall. Ties favor the percentile nearest 90, then the lower percentile.

## Credit rule

With a credit available, spend one when the score meets or exceeds the fixed cutoff. Also spend one just before a new credit would overflow a full buffer, or whenever the known remaining number of pairs equals the unspent allowance including future credits. The latter two rules ensure exact volume. They can trigger a low-score alert, particularly near the end of a run. They require the planned stream length. A service running continuously would need a defined accounting window.

## Reproduction

Use Python 3.12 and the versions in [requirements.txt](../transfer-test/requirements.txt) for refitting and the vectorized feature comparison. The live scoring and decision replay require only Python's standard library.

```sh
python3 live-test/train_live.py
python3 live-test/test_online.py
python3 live-test/replay.py
```

The first command checks the portable scores and model export. The second checks warm-up, guard boundaries, credit accounting and equivalence to the earlier batch inputs on 44,800 pairs. The last recomputes all recorded decisions from the dispatch stream and frame readiness times. It reports how often frames were old enough but still unavailable, and counts alerts issued below the threshold solely to satisfy the quota.
