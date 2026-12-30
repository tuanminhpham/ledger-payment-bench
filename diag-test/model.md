# When two pairs need the same trace slot

A candidate may disappear before the worker is free again. Suppose the most promising candidate has value 0.9 now and could still earn 0.9 next time. A second candidate is worth 0.8 but expires before then. Taking the second one first leaves both opportunities open. The first test in [test_selector.py](test_selector.py) checks this case. In a busy stream, the worker does not know which new candidates will arrive.

## What the selector sees

At each recorded worker tick, [feed.py](feed.py) forms an eligible set from pairs whose second entry occurred in the trailing second. Exclude warm-up and each method's own previous choices. The selector receives the pair index, age, number of acknowledgements observed so far and three features calculated at the second entry. It also knows the ledger cap and current worker rate. It has no access to stage timestamps, assignment, late leg, outcomes or future ticks.

The three entry features are:

* **Lead** L, in seconds, estimates the interval from entry to the next observer receipt. Advance each known frame by as many target intervals as its position counting back from the most recent frame (one for the latest). Use the earliest projection. Only decoded payment frames stamped more than 100 ms before the second entry qualify. With none, use one target interval.
* **Pressure** divides the number of entries still unaccounted for in visible frames by the ledger cap.
* **Recent rate** counts payment entries in the last 200 ms and divides by 0.2 seconds.

Every rule first considers pairs aged at least 210 ms so a 200 ms dwell can leave evidence at either stage. If none has matured, take the oldest eligible pair. An empty slot cannot be recovered. The snapshot follows the tick by 10 ms.

## Development-only fit

Use `python3 fit.py` here to regenerate and check the [frozen model](model.json). The code reads only development jobs 9500–9511. Each job has two streams. Training uses Python 3.12, NumPy 2.3.5 and scikit-learn 1.8.0. The deployed [selector](selector.py) uses only the Python standard library. The optional `--write` flag replaces the model.

Build training rows for every mature candidate at every development tick, including subsequent opportunities for the same pair. The binary label requires the delayed leg alone to miss its five-second deadline, the affected stage to have accumulated at least 200 ms since its start by the snapshot, and the snapshot to precede the first receipt. Labels for fitting use the known injected stage. The independent evaluation must decode the affected leg and stage from the retained record. The fitted score estimates a useful opportunity. It does not itself identify a stage.

Compare two 32-tree logistic gradient boosting models. Both see age A, acknowledgement count, lead L, projected slack L − A and ledger cap. The full version adds pressure and recent rate. Use three consecutive groups of four development jobs for validation, holding out both streams together. Refit the model and the receipt-error distribution inside each fold. Maximize mean held-out diagnostic opportunity recall across the streams under the three-slot policy. Round to the nearest part per billion and break ties in favor of the smaller feature set. Refit the winner on all 24 development streams. Training observations can be dependent. Statistical tests on new trials use whole jobs.

## Assignment

Given scores for the current set, consider service at the tick and one and two periods later at the current rate. A pair is excluded from future slots if its age then reaches one second. The forecast assumes no arrivals, rate changes or additional information during this short horizon. Only the current choice is executed. Recompute everything at the next measured tick.

Estimate timing uncertainty separately per ledger setting. From each development target with an eligible positive training opportunity take its first such opportunity. Let E be the first receipt time minus the projected receipt time at entry. Store 200 equally spaced empirical quantiles at the midpoints of probability bins. For current age A and lead L let u = A − L + 0.010. Scale the current score for a future slot h seconds away by the fraction of E values above u that are also above u + h. If no quantile exceeds u, give no future credit. This approximates survival by pooling errors within a ledger setting.

The solver maximizes the sum of the three slot scores with at most one use per pair. It suffices to keep the three leading candidates per slot. At most two can be occupied by the other slots, so a lower-ranked choice can always be replaced without reducing value. Future slots can stay empty. Break objective ties by higher immediate score and then larger pair index. This solves the small forecast assignment exactly. Its predictions can be wrong, and it cannot see future competition.

## Matched comparisons

| Method | Immediate score | Service choice |
|---|---|---|
| plan | Fitted opportunity score | Three-slot assignment |
| greedy | Same fitted score | Highest score now |
| fixed | Tuned clock | Highest score now |
| clockplan | Same tuned clock | Same assignment and empirical survival as plan |
| pending | One acknowledged leg preferred | Oldest within that priority |
| oldest | Age | Earliest entry |
| newest | Recency | Latest mature entry |

The clock receives a strong observable signal as well as ledger phase. Its weight w is 1 for exactly one acknowledgement and 0.01 otherwise. Its score is w / (1 + 4 × (L − c − s × (A − 0.5))²). Search 121 centers c from 100 through 2,500 ms in 20 ms steps and three age slopes s (0, −0.5, +0.5). Replay all 363 rules per cap on the same development opportunities, accounting for earlier choices. Maximize mean recall per stream, preferring smaller centers and then the listed slope order in a tie. The optimized parameters then stay fixed. The fitted filter, clock and service allocation can each be tested by changing one element at a time.

The serialized model contains the feature choice, validation scores, optimized centers and slopes, quantile arrays and tree parameters. The fitting script checks every exported development prediction against scikit-learn and checks that the optimized runtime clock reproduces the vectorized tuning score on each stream.
