# Can a gateway learn when to spend its next alert?

We previously found that ranking the highest tenth of scores over a complete run favored boosted trees, while spending at a fixed threshold in real time erased that lead. Those [48 experiments](../live-test/) are development data here. This test changes the spending policy while preserving the workload, the earlier risk scores and the credit contract. It uses new traffic, freshly initialized networks and no feedback to payment routing.

## Physical scope and runs

Use 12 fresh schedules 7100–7111. Each hosted job places two pairs of Stellar Core 30 validators on separate KVM guests. The parent VM hosts two submitters and one observer. Three of four votes require both guest machines. The three kernels share the underlying server. There is no wide-area link or physical independence within a job. The separate three-site study requires independent machine and site records. Do not count these jobs toward that study.

Each job compares A (5 s target, cap 1,000 classic operations) with C (4.5 s, cap 900) under steady 100 payments/s and alternating 120 and 240/s in random order within two-second windows. The target rate is 200 operations/s for both arms. Use the original [schedule generator](../transfer-test/schedule.py) and the [previous protocol](../live-test/design.md) for randomized sending order, bursting and shuffled paths, test order, XDR checks, links and agreement on all seven nodes. Count all 30 s for payments and the final 20 planned seconds for alerts. A failed startup or documented measurement problem permits a retry on that seed only. Preserve the failure record. Do not extend the study or tune against these data.

## Interventions

An event means exactly one of two independent payments meets its own deadline of five seconds from actual dispatch to observer receipt of its successful ledger frame. Alert on the second dispatch with data available at dispatch, including decoded frames older than 100 ms. Record the shared end time for all rules. Late decisions are misses and consume credit. Do not omit their events. The ten-credit contract starts empty, earns one review every tenth pair and never borrows. Spend before overflow and as necessary to finish at zero. All methods know the planned pair count. This fixes a fraction of input rather than staff time per second.

The primary policy uses the earlier frozen boosted risk score and a learned estimate of the benefit of spending now instead of saving the credit. Compare with (1) that score at its original cutoff, (2) a newly calibrated constant threshold, (3) a newly calibrated cutoff decreasing in available credit, (4) the earlier phase lookup and (5) the earlier phase-by-load lookup. Train the spending policy and tune the balance rule on the earlier 48 runs only. Cross the learned policy design with the two lookup scores to assess whether the original tree scorer itself adds value. All methods act in shadow mode. Record decisions before linking outcomes.

## Primary decision

Compute pre-receipt recall (alerts issued strictly before first receipt among all positive pairs) per run. Average the four runs equally per job. Compare the learned tree policy with each of the five named controls. Require a positive lower bound of every paired two-sided 95% t interval over the 12 schedules, positive mean gains in each traffic profile and in each ledger arm, complete verification, nonempty event sets for all runs and exact spending for every method. All five comparisons must pass for the joint claim. Show two-sided sign tests as sensitivity. Report the outcomes even on failure. There is no claim about a population of regions. Do not infer a unique benefit of tree scores from a win over fixed cutoffs.

## Secondary diagnostics

Report the 250 ms lead sensitivity, dispatch and computation times, peak alerts in a rolling second, two 100-credit legacy rules, matched-rate payment contrasts and the change in the tree-minus-grid advantage between unrestricted ranking and fixed live thresholds. Separate foresight from feasible scheduling by comparing unrestricted ranking, future-score maximization under the credit rules and live decisions. Round scores to 12 decimal places (ties to even), average over tied optima and evaluate with true outcomes afterwards. A separate optimum with future labels bounds feasible recall. None of the hindsight methods is deployable. Timing on replay uses the recorded decision timestamps.
