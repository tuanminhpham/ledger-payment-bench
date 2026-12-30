# Spending one alert now or saving it

A busy period can span many eligible pairs. A fixed cutoff may spend the entire balance near the beginning of that period. We ask whether a small supervised model can learn when it is worth saving a credit. All new rules use exactly one review per ten pairs, bank at most ten, and never borrow. Only credit expiry and the final quota can override a rejection. The number of eligible pairs and planned average rate are known at startup. There is no access to future send or ledger times.

## What the models learn

The 48 previous [cross-VM runs](../live-test/tables/) supply 67,200 historical decisions. They are development data for every new policy. On each historical sequence the label y(i) is one when only one member of pair i met the five-second deadline. Write V(i+1,b) for the maximum number of such events that an observer with all future labels could flag after pair i, carrying b credits. Future earnings follow the original schedule. For each possible positive balance b after earnings at i, compute the net reward of spending now by backward dynamic programming.

    margin(i,b) = y(i) − [V(i+1,b) − V(i+1,b−1)]

The teacher can discard excess credits. This gives the same optimal count at reachable states because using a spare credit before it expires, or spending it before the final deadline, never reduces a nonnegative count. A model sees training examples for all ten balances at each pair, including balances that are impossible early in a run. There are 672,000 expanded examples and 48 run traces grouped into 12 jobs. The live code enforces admissible balances and the exact final quota.

Three separate gradient-boosted regressors predict the margin from the observed ledger interval setting, normalized age of the last available frame, outstanding and carried load, recent send rate, one frozen risk score, available balance, position within the ten-pair cycle and remaining pairs clipped to 100. Each has 50 trees of at most 14 leaves. A nonnegative predicted margin requests a review when a credit is available. Only the historical teacher sees future labels. The online model uses the same delayed frame stream as the original rules.

| Policy | Frozen input to the learned decision |
| --- | --- |
| pace | Boosted risk score |
| pacegrid | Phase and load table |
| pacephase | Phase table |

The new score fields are binary requests, recorded before forced spending. The original risk scores are stored separately. All three models can reassess risk from the shared timing features. A gain over a fixed cutoff would support the combined decision rule. It would not isolate credit timing from risk recalibration. The matched models test whether the more elaborate risk input helps.

## Simpler policies

Both new controls use the original boosted risk score. For each cap and average traffic rate, choose the parameters with highest mean recall over the 12 historical runs. The cutoff is c + s(5 − b), where b is the credit balance including the current earning. Try c from 0 to 0.60 in steps of 0.01. The rule control uses s = 0. The slope control tries 0.005, 0.01, 0.02, 0.03, 0.04 and 0.05. Ties retain the first setting in ascending order of slope and then intercept. Both see the same quota and forced-spending rules as the learned policies.

## Reproduction

Use Python 3.12 and [the pinned offline dependencies](../transfer-test/requirements.txt) for calibration. Run these commands from the directory containing this file.

```sh
python3 fit_pacing.py
python3 test_pacing.py
```

The first checks the portable export against a fresh fit, with one numerical thread. The second checks the teacher against an independent recursion enforcing exact volume on small streams, then replays the historical choices for credit accounting. Its in-sample recall is a diagnostic. Only new schedules can evaluate transfer. The online [policy module](pacing.py) uses the Python standard library.
