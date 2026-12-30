# Additional descriptive ceiling for a metered observer

This diagnostic was specified after starting the workers, before opening any outcome files. It cannot change the primary endpoint or the five-test family in [the design](design.md).

A worker can miss a disagreement for two different reasons. No earlier slot may be available for that pair, or many discordant pairs may compete for the same slot. Even with the completed ledger log in hand, how often could the worker have succeeded?

Draw an edge from a positive pair to every observed slot where it was in the available prefix, was dispatched in the last second by the eligibility tick and its first receipt was strictly later than the measured sample. A payment pair and a slot can each be used at most once. Count positives with any edge, then find the maximum number of matched pairs. Report all three fractions of all positive pairs:

* No eligible slot before receipt.
* At least one slot but no room in a maximum assignment, counted in aggregate.
* Matched by an offline assignment that knows the future.

This is a ceiling for the recorded opportunities, not an online comparator. Each pair has a contiguous interval of eligible slots. In slot order, select the eligible unmatched target with the earliest last compatible slot. In an optimal matching, assigning this target now either fills a gap or exchanges the current target with one assigned later. The displaced target remains eligible at that later slot because its interval ends no earlier. Thus the greedy count is optimal. Verify with independent bipartite matching.

Report the ceiling and recall by rate regime. Do not treat the gap as an achievable improvement. A point sample measures shared path state. As an additional check, count hits where at least one path had pending bytes. Those bytes need not belong to the chosen pair.
