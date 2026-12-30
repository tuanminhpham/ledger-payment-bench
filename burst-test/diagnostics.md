# Additional descriptive checks

This addendum was written after starting the jobs and before retrieving the new trial tables. It leaves the [original test](design.md), all eight comparisons, and the 14 real-time policies unchanged. These checks are exploratory.

* How much of the advantage over a fixed lead could a tuned constant recover? Search 500 to 900 ms inclusive in steps of 10 ms. Use the 48 surge streams in the two earlier data sets, select the highest mean recall across runs and use the smaller lead on ties. Keep the multi-frame clock and adaptive opening identical to pulse. Transfer that single constant to the new streams. Use the recorded common decision end time for replay. Verify exact recovery of the original 700 ms pulse choices. Report a paired contrast against the fitted policy. A constant matching the model would weaken the case for context-dependent fitting.
* How sensitive is the estimate to the mix of ledger targets? Draw 100,000 paired job bootstrap samples, each with 18 jobs per target, using PCG64 seed 610093. Keep both burst profiles together. Check the differences from pace and pulse and delete one job at a time with stratum weights preserved.

Neither check can change the primary result, justify another test or select a different candidate on the new streams.
