# Forecasting the same 12-second aggregate as before

This additional secondary analysis was specified during data collection, before examining the new outcomes. It preserves the [earlier target](../ingress-test/forecast-plan.txt). The [dispatch-time comparison](model-plan.md) addresses another question. Its performance cannot establish an improvement on this aggregate task.

## One prediction per run

Pair consecutive sends, starting at zero. A pair counts as discordant when exactly one transfer succeeds within five seconds of its actual dispatch, as observed in a full ledger frame.

- History consists of planned seconds [0,12). The target is the discordant fraction in [18,30). The six-second gap allows all historical deadlines to expire. Verify that the last historical send plus five seconds strictly precedes the first target send. Report the remaining margin in seconds. No gap-period measurements are inputs.
- Each window has 1,140 pairs at 190 sends/s, 600 at 100 sends/s or 1,080 in the surge workload. Every two-second surge cycle contains 360 sends, so indices at 12 and 18 seconds are exact. The middle six seconds and the suffix need no imputation.
- Use only whether each historical transfer was timely and when a timely transfer became visible. Never supply the eventual receipt time of a late transfer. This offline calculation assumes that historical results are available by forecast time. It does not measure live decoding overhead.
- Check continuity by fitting the earlier two simple methods on the original eight matched runs. Reproduce all 16 earlier target values, arm means and corrected prefix predictions. Then fit all four methods on all 24 historical A/C runs. These are 24 run-level examples from eight schedules. All new schedules are held out.

## Four fixed methods

1. **Mean** predicts the average historical target for that arm.
2. **Paired** predicts the current prefix discordant fraction plus the mean historical target-minus-prefix residual for that arm.
3. **Ridge** uses a linear model with intercept, L2 penalty 24 and singular value decomposition.
4. **Trees** uses 128 extremely randomized regression trees, maximum depth three, minimum three runs per leaf, all features available at each split, no bootstrap, one thread and seed 419.

The fitted regressors use the same six inputs, standardized on historical runs only. Inputs are the nominal interval, prefix discordant fraction, prefix individual on-time fraction, absolute difference between the two path-specific on-time fractions, change in discordance from the first six seconds to the next six and time from first dispatch to the first timely observation divided by the nominal interval (zero if absent). The last input describes alignment with the ledger cycle. Clip all predictions to [0,1]. No test-run labels enter fitting or model choice. Check that withholding all target labels leaves the predictions unchanged.

## Scoring

Compute the absolute difference in percentage points for each run. Average the four settings within each schedule, then weight schedules equally. Also show each workload separately, averaging A and C. Keep local seeds 4600–4607 and any external seeds 5100–5103 separate. Each included schedule must contain every setting.

Report mean absolute errors and descriptive 95% Student t intervals over schedules. Report each reference error minus the tree error. A positive difference favors trees. The separate paired-minus-mean diagnostic is positive when the historical mean wins. Intervals are untruncated, even if the lower bound for an absolute error falls below zero. These exploratory comparisons do not adjust for multiplicity, shared hosts or uncertainty in the historical fit. A small point difference cannot establish transferability.

Use the same Python environment as the dispatch-time analysis. Run `python3 transfer-test/aggregate.py --check-training` to verify only historical calculations. Run without arguments to check the released tables or with `--write` to rebuild them. See [per-run values](tables/aggregate.csv) and [schedule summaries](tables/aggregate.json).
