# How sensitive is the comparison to a fixed lead?

This exploratory replay was added after the [prospective design](design.md) was locked. It leaves every live method, outcome and formal comparison unchanged. It asks whether a single constant chosen on historical surges could explain an apparent benefit of fitting a different lead for each pair.

The original `pulse` rule targets a peak 700 ms before the projected next close. It shares the multi-frame clock, recent-rate estimate, credit-dependent opening and 450 ms post-peak limit with `burst`. Here only the target lead changes. We chose one constant for both ledger settings from 500 through 900 ms in 10 ms increments. Each candidate is scored by mean pre-receipt recall across 48 historical surge runs, weighting each run equally. The smaller lead wins a tie. The search uses only the two historical surge series (seeds 6100–6111 and 7100–7111, A and C). The selected lead is **730 ms**, with 23.930% historical recall versus 23.716% at 700 ms. These are selection scores.

Run from this directory in Python 3.12. The first command uses only historical data. The second checks the new numeric pair projections and the tuned-lead replay. The optional command with --replay requires the original runner archives.

```sh
python3 tuned_lead.py
python3 pairs.py
```

Each counterfactual review consumes a credit under the original expiry and exact-volume rules. The script recovers visible frames using both the decode timestamp and the 100 ms guard. At 700 ms it must reproduce every recorded request, action and remaining balance. It applies the recorded joint decision end time to both leads and counts a hit only before the first receipt. This assumes unchanged computation time. The tuned comparator did not run live.

The output reports per-profile recall and the equally weighted Flash and Train mean within each job. Differences pair policies within jobs. The 95% t intervals describe variation across jobs. No new significance test or adjustment is used. The replay cannot replace the prespecified comparison against `pulse` or overturn a failed test.
