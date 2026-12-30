# Which warnings could have been issued?

For each run, compare the same sequence of scores under two hindsight allocations and the logged online decisions. These calculations use no new payments. No hindsight results enter live decisions. A positive pair has exactly one payment received successfully within five seconds of its dispatch.

## What changes between comparisons?

1. **Free ranking.** After the run, select the highest tenth of the scores. This can spend reviews before they are earned. Split cutoff ties proportionally.
2. **Feasible ranking.** Given every score in advance, select the sequence maximizing total selected score under the live credit rules. Begin empty, credit one slot at each tenth eligible pair before deciding, forbid a balance above ten even momentarily, and finish empty. Average uniformly over all maximizing sequences. Neither ranking uses outcomes to resolve ties.
3. **Live allocation.** Replay the recorded choices from the experiment and check every credit balance. The fixed and adaptive policies have the same total allocation and carry limit. A live policy cannot see the future scores.
4. **Label ceiling.** Replace scores with the actual binary rewards and optimize again. This is an upper bound on achievable hits for this realized sequence and credit rule. It uses future outcomes and cannot be deployed.

The first difference measures how the credit constraint changes a hindsight ranking. The second compares an allocation that knows future scores to a particular online rule. That gap combines missing future information and the policy's decisions. A live rule can beat the score optimizer on realized hits. Only the label ceiling bounds feasible hits. Comparisons against a different score function also reflect differences in prediction.

## Computing the feasible ranking

Round each score to 12 decimal places, with ties to even. Use integer arithmetic thereafter. For each prefix and possible balance, store the highest total score and the number of ways to attain it. A step may skip or spend one slot if available. Reject overflow before any spending. Add the current score only upon spending. Keeping only the maximum per balance is sufficient because two prefixes ending with the same balance have the same remaining options.

Backtrack from a zero final balance across **all** optimal edges. On a spending edge multiply the count of optimal prefixes by the count of optimal suffixes. Divide the resulting count for each pair by the total number of optimal schedules to obtain its selection probability. These are marginal probabilities, not an implementable fractional schedule. A tie across schedules can give a fractional expected hit count. The tests enumerate every ternary sequence of six scores for three different carry limits and check the optimum, the number of tied schedules and every marginal count.

## Measures and files

The denominator for all recall measures is the complete count of positive eligible pairs in a run. The numerator counts detected cases regardless of timing (`any`), before the first observer receipt (`before`), or at least 250 ms earlier (`lead250`). A late alert uses a slot and earns no timely hit. The 250 ms lead is a sensitivity check. It is not an estimate of operator response time. For both hindsight rankings, credit the selected positions at their recorded decision times for comparison only. Recompute the label ceiling separately for each timing requirement.

The fixed fraction of reviews does not imply fixed instantaneous workload. Report the peak number of actual alerts in any interval (t − 1 s, t] of a run. The group peak is the largest run peak. No peak is inferred from fractional selection probabilities.

Run from the repository root with Python 3.12 and the standard library.

```sh
python3 pacing-test/analyze.py
python3 pacing-test/oracle.py --test
python3 pacing-test/oracle.py
```

The last command reconstructs and verifies the published outputs. Add `--write` to regenerate them. The run-level file `tables/oracle.csv` records expected hits, recall percentages, signed paired differences in percentage points and one-second peaks. The group file `tables/oracle.json` gives all-run and subgroup summaries. Average runs within a seed first, then weight seeds equally. A run without events leaves its recall undefined and removes that seed from the corresponding descriptive recall summary. Seed-level two-sided 95% t intervals and exact sign tests are descriptive. No diagnostic overrides the primary test. The two advantage drops compare the tree advantage in unrestricted or quota-feasible hindsight ranking with its advantage under the original live cutoff.
