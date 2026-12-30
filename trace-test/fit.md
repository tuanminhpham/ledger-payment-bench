# Timing calibration and service scores

The runtime reads the bundled [weights](weights.json) using the Python standard library.
Rebuild the scores in this directory with `python3 fit_rank.py`. Use Python 3.12,
NumPy 2.3.5 and scikit-learn 1.8.0 for the exact tree export. The program verifies
the portable evaluator against the fitted estimator on every development pair and
checks the serialized weights. The optional `--write` flag replaces the weights.

## What went into training?

The [historical tables](../burst-test/tables/) for seeds 9100–9135 contain 108 streams.
Only pairs.csv, streams.json and network.jsonl are required. The first third of
each stream warms up the history. The remaining 176,400 pairs include 13,107
with exactly one payment meeting its own five-second deadline. We used all
three traffic profiles for development. Choices about the model and regularization
were informed by inspecting historical subsets. These data cannot provide a
confirmatory test of the learned score.

At the second dispatch use only decoded nonempty measurement frames whose
receipt was strictly more than 100 ms ago. Let L be the smallest projection of
the next frame from each available receipt, minus the current dispatch time.
A receipt k intervals back projects forward k target intervals. The most recent
receipt projects one interval forward. Before any frame is available all scores tie.

## Optimized fixed comparator

A candidate with projected lead L has priority F = −|L − c| in seconds.
We chose c independently at each ledger setting from 71 values between 100 and
1,500 ms inclusive, every 20 ms. The replay opens one service slot every 200 ms
from 10.2 through 30 seconds. Select the highest-scoring unused pair in the
trailing second, breaking ties toward the newest pair. A start earns credit only
before both receipts. Maximize the unweighted mean of stream recalls, taking the
smaller lead in a tie. This gives **680 ms at 1,000 operations** and **760 ms at
900 operations**. The 730 ms reference uses the same projection and selection.
Training uses ideal service times. In a live run, dispatch processing, worker
wake-up and snapshot overhead can shift actual starts.

## Learned comparator

The boost model uses 45 trees with at most 12 leaves per tree. Its seven inputs
are L, the latest-frame lead, ledger cap, unconfirmed dispatch count divided
by cap, dispatch counts in the last 0.2 and 1 seconds and the within-pair dispatch
gap. The logistic output p estimates the chance of disagreement. It excludes
transaction identities, path settings, future arrivals and the worker schedule.

At service time let d be L minus elapsed time since the second dispatch.
The multiplier S equals 1 at or above −5 ms and 0.1 at or below −125 ms, with
linear interpolation in between. For current rate r in starts per second,
the learned priority is

    S × p + 0.80 × min(1, sqrt(r / 5)) × F

When opportunities are scarce, the policy places more weight on estimated risk
relative to distance from the calibrated peak. The multiplier discounts pairs whose
projected frame has passed. The coefficients are design choices, and the product
is a priority rather than a calibrated probability of a timely trace. The static
control returns p + 0.80 F. The expiry control returns F − (1 − S). The worker
specifies the set of policies used and the service rule. A comparison with F alone
tests the combined procedure. It cannot isolate the effect of any single term.
