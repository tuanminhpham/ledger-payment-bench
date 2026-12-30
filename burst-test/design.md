# Will a different alert policy help when the arrival pattern changes?

## What is fixed before the first job?

The previous [streaming study](../pacing-test/) improved on a tuned cutoff at a steady load but lost 0.59 percentage points in the surge profile. We compare a new frozen policy (`burst`) with that study's learned policy (`pace`). All historical [live](../live-test/) and [pacing](../pacing-test/) data are development data. No outcome, trace or calibration sample from the new schedules may enter fitting, selection or threshold setting. Public test generators are known at design time. The holdout is a prospective test of specified changes in demand, not a blind test on production traces.

## Workloads and pairing

One job per seed, 9100 through 9135. Run three 30-second streams in each job on separate fresh private Stellar Core 30 networks. Assign even seeds to A (5 seconds, 1,000 operations) and odd to C (4.5 seconds, 900). Both limits imply 200 operations/s. Use each of the six orders three times per arm and balance the burst-delay path across validators. Each job places two validators in each of two KVM guests, and two submitters plus the observer on the parent VM. Three votes out of four require both guests. All share one underlying machine per job. No geographic or independent physical replication is claimed.

| Stream | Payments per planned second | Eligible pairs | Alerts per method |
|---|---|---:|---:|
| Flash | Random order of 80 and 280 in each two-second block | 1,800 | 180 |
| Train | Independent cyclic shift of 260, 260, 110, 110, 110 per five-second block | 1,700 | 170 |
| Level | Constant 140 | 1,400 | 140 |

A cyclic shift can split consecutive peaks at a block boundary. The first ten seconds warm up the system. Compare with development traffic of 100/s or shuffled 120 and 240/s. Flash retains the old surge mean of 180/s. Train changes the mean and temporal pattern. Level is a steady-load diagnostic. Sample initial phase and path delays per seed as in the earlier trial. One path uses runs of equal delay, the other a shuffle of the same delays. Pair independent transactions from different paths and balance send order. The unit for policy comparisons is the job, never a payment, pair, ledger or VM. Each job has only one ledger target, so the experiment does not estimate a paired effect of changing the target.

## Decision and measurements

All policies see the same dispatch prefix and can use decoded observer frames received strictly over 100 ms earlier. They know the ledger setting and eligible pair count. They have no access to the load generator, future schedule, path delays or outcome of the current pair. No policy changes routing. Issue decisions at second dispatch, using the end of the joint computation as the common time. Each rule starts at zero, earns one credit on every tenth eligible pair and may hold ten. Spend before overflow and to end at zero. Require exactly 10% review for every rule in every run. This fixes review volume, not service throughput.

A positive pair has exactly one successful ledger receipt within five seconds of that payment's actual dispatch. A hit requires an alert strictly before the first receipt of the pair. A late alert uses credit and contributes no hit. Recall divides hits by all positives. Retain all outcomes. Check pre/post agreement across all seven nodes, remote connections, successful transaction identities and results using observer XDR, frame timing and deterministic decision replay. A startup, collection or verification failure permits a documented whole-job replacement on the same seed with identical policy and workload. Never replace a valid job or extend the experiment on statistical grounds. Failure to obtain all verified jobs and exact volumes blocks a success claim.

## One primary test

In each job compute the unweighted mean of the two burst recalls for each policy. Subtract pace from burst. On the 36 differences require the lower endpoint of the two-sided 95% paired Student t interval to exceed zero, two-sided p below .05 and positive mean differences separately in Flash and Train. Every surge run must have a positive event count. An undefined recall precludes success. With a job-difference SD of 4 pp, the planned half-width is approximately 1.35 pp. The true SD is unknown. Report the exact two-sided sign test without ties and the range of leave-one-job-out means.

Only after primary success test the secondary family against phase, phase × pressure (grid), the frozen tree cutoff (boost), recalibrated cutoff (rule), balance rule (slope) and the specified matched controls. Apply Holm at .05 across all members using the same two-sided paired tests. Require a positive difference and adjusted p below .05 to claim a particular win. Report all results regardless of gate. Rate-specific controls use the closest historical mean (140 maps to 100, 170 and 180 to 180). Other historical variants are descriptive. A win over pace alone does not show the model adds value over simple rules.

## Planned diagnostics

Report level and each profile separately, arm-specific gains in the burst streams, actual dispatch lag, decision latency, agreement, peak reviews in a rolling second and recall with at least 250 ms warning. Separate seconds scheduled at 260 or 280/s from those at 80 or 110/s. Pool the two shock streams within job for each high/low diagnostic. Tag by planned second, without exposing that tag to any policy. Also replay each entire stream with a separate initially empty FIFO per method. Each alert requires 200 ms on one worker. Count only trace starts before receipt, retaining stale work in the queue. Average the two shock recalls per job for this check. Report descriptive intervals and missing denominators. No subgroup, queue or sensitivity result can rescue a failed primary test. No result proves that warning changes payment outcomes.

## Identifying the source of a gain

Estimate the time of maximum disagreement from the visible history of ledger receipts and a quadratic logistic fit to historical pairs. Open a spending window whose start depends on the estimated peak, the recent arrival rate and the credits available. The exact fitted coefficients and implementation in this commit are binding. The matched secondary controls are `recent` (latest frame as reference), `timing` (fixed 80 ms opening with the learned peak) and `pulse` (fixed 700 ms lead with adaptive spending). This gives eight Holm comparisons in total. A claim that fitting helps beyond the fixed lead requires beating pulse. A claim that the adaptive window helps requires beating timing. A claim of dominance requires every adjusted contrast to pass. Logit, periodic spending and two older learned lookup variants are additional descriptive checks.
