# Can a model flag a pair likely to miss one deadline?

This offline analysis predicts an event at the second dispatch of each pair. The earlier [aggregate check](../ingress-test/forecast-plan.txt) forecast the fraction of such events in a later window. These are different prediction tasks. An improvement here would give no evidence that tracking recent pairs improves the earlier aggregate estimate.

## Fixed development and evaluation data

- Fit only on the 24 A/C runs at 190 sends/s from [one entry](../rate-test/) and [two entries](../ingress-test/). These eight historical schedules were available for feature and model development. We compared candidate tree sizes by testing each old series against the other. The final fit uses both. No held-out result is used to set parameters.
- Exclude the first ten planned seconds of every run from scoring and fitting. Retain this history to initialize the observer. There are 45,600 training pairs. Each 30-second test run contributes 1,000 steady or 1,800 surge pairs. Each two-second surge cycle contains 360 sends, so ten elapsed planned seconds always cover 1,800 sends.
- Evaluate separate schedule blocks for local runs (4600–4607) and, if available, external runners (5100–5103). Every included seed must have both workloads and both A/C configurations. Keep the environments separate. Report incomplete coverage if present.

## What information is available?

Use consecutive pairs (indices 0 and 1, 2 and 3, and so on). Freeze inputs at the second actual dispatch. The observer sees only payment-bearing frames received more than 100 ms before that instant. Reconstruct frame times from receipt timestamps, discard the payment-to-frame mapping and count receipts per frame. At seven checkpoints per run, recompute features from truncated sends and already available frames. These must match full-stream replay exactly. This assumes processing within 100 ms. No online processing guarantee was measured.

Inputs include the target interval, elapsed time since the last visible frame, its fraction of the target interval (phase), outstanding receipts per ledger cap, the outstanding fraction at the last frame, one-second send rate divided by 200, within-pair separation capped at 50 ms, outstanding count relative to traffic over a target interval, and functions of these measurements. They include two sinusoidal harmonics, an interaction and timing relative to the next two nominal closes. Use the first send as the clock origin if no frame is visible. No test identifier, workload name, future inclusion time, eventual queue time or current transaction outcome enters the forecast.

## Targets and comparisons

1. **Primary.** Exactly one member of the pair succeeds within five seconds of its own actual dispatch. Compare predicted probabilities by mean squared error against this binary event (Brier score).
2. **Secondary.** A uniformly selected payment misses the deadline. Use one probability per pair. Average the two individual binary Brier losses, retaining the outcome variance within pairs.
3. **Secondary ranking check.** Within each run, review the highest 10% of primary predictions. Split the remaining places proportionally among predictions tied at the cutoff. Report the fraction of actual primary events captured. An uninformative constant captures 10% in expectation. Recall is undefined for an event-free run, which stays in both Brier analyses. The rank cutoff uses the full run and cannot be deployed as a live rule.

Fit one histogram gradient boosting classifier per target with logistic loss, 50 rounds, learning rate 0.06, at most four leaves, minimum 500 binary examples per leaf, L2 penalty 8, 128 bins, seed 419 and no early stopping. Every pair supplies two binary examples. For the primary endpoint these are copies, for the secondary endpoint they represent the number of individual misses. The ledger cap is 1,000 for A and 900 for C.

Compare against all four references.

- **Mean** uses the training event rate for the same arm.
- **Phase** subdivides each arm into 5% phase bins, capped at bin 23. Shrink bin rates toward the arm mean using 50 prior pair equivalents.
- **Grid** refines those bins by outstanding receipts divided by the cap, with cut points 0.75, 0.9, 1.0 and 1.1. Shrink toward the phase estimate with the same weight.
- **Logit** fits L2-regularized logistic regression to the same features as boosting, standardized on training observations, with C = 0.01. Clip test inputs for both fitted classifiers to the observed training range per feature.

## Reporting

Give each run equal weight within a schedule and each schedule equal weight within an environment. Show both workloads separately. Report all reference comparisons and an exploratory two-sided 95% Student t interval on schedule-level differences. Positive differences favor boosting. Subtract boosted loss from reference loss for Brier scores and reference recall from boosted recall for ranking. Intervals use schedule counts, never individual sends. They exclude model-fitting uncertainty and shared-host dependence.

Relative skill compares boosting to the highest-scoring reference for each endpoint and group, selected descriptively after scoring. A primary advantage requires lower Brier loss than every reference in each workload and positive lower interval bounds against all four references in the combined analysis of that environment. A secondary result alone cannot establish this. A result on one host gives no independent replication.

Run with Python 3.12, NumPy 2.3.5, SciPy 1.17.0 and scikit-learn 1.8.0. Use `python3 transfer-test/predict.py --check-training` for the historical check alone. The default command verifies the released score tables. Use `--write` to regenerate them. Last digits may vary across platforms.
