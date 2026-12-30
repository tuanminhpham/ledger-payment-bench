# Can two validator machines agree while an alert is still useful?

This plan fixes the trial blocks, workload, eligible observations, scoring code and decision rule before payment measurements on these machines. The network startup checks do not include the payment workload or fit any model.

## What is physically tested

Use 12 GitHub-hosted Ubuntu jobs, one per seed 6100–6111. A fresh job contains one client VM and two nested Linux VMs on a bridge without an uplink. Four validators divide evenly between the two guest operating systems. A 67% threshold over four validators requires three, so neither guest can form a quorum by itself. The client runs the two submitters, observer and all seven alert rules. The two guests can share CPU, power and the same underlying hardware. This experiment changes the machine boundary, not geography.

Require three distinct boot digests per block, traffic in both directions at both virtual interfaces, authenticated validator peers across guests, correct entry identities and a common ledger hash on all seven nodes before and after measurement. Record CPU acceleration, kernel and clock checks. Timings are measured on the client alone. Confirm payments by independently reading Core XDR. Keep counts of missing transactions, failures, credit mismatches and unverified blocks. Only publish a complete positive result if all 12 blocks pass validation.

Use fresh databases and disposable accounts for each run. Topology is unchanged within a job. Balance the four orders by a Latin square. Compare A (5 s, 1,000 operations) with C (4.5 s, 900) under two profiles. Steady sends 100 payments/s. Surge permutes 120 and 240/s in each two-second window. Adjacent payments go through different gateways. The two assigned delay streams use the same 10, 55 and 180 ms counts in different orders. Retain the [previous traffic generator](../transfer-test/schedule.py) with new seeds. Count individual and paired outcomes over 30 seconds, including warm-up. Report the C minus A changes in on-time rate, split-ledger rate and outcomes with zero, one and two timely payments. These payment contrasts are descriptive.

## Online comparison

Use [fixed weights and cutoffs](model.json) and the [streaming rules](model.md). Keep each decision in the sending process after the second submission returns, before the next send. Take a snapshot of visible information immediately before dispatch. No receipt can enter prediction unless its observation time predates the second send by more than 100 ms and it was available then. Record all decisions before joining payment labels. Score exactly one timely transaction in a pair, with five seconds from each actual send to receipt of the complete observer frame. There is no change to transaction routing.

Omit the first ten planned seconds for alerts. Each policy earns one credit every tenth eligible pair, may hold ten, and must use all credits by the last planned pair. Compare phase-by-load bins, phase bins, a fixed cycle, logistic regression and boosted trees. The secondary comparison allows 100 credits of carry and uses separately calibrated cutoffs. Record below-threshold spending. Report score time, full dispatch-to-decision time, the proportion decided before either receipt and lead time. Test chronological decisions against replay from archived send and availability times. A decision after first receipt stays in the analysis.

## Decision rule

The primary contrast is the difference in recall between trees and the phase-by-load table with a ten-credit limit. Give each of the four cells equal weight within each job, and each job equal weight. Use a paired two-sided 95% t interval over 12 job differences and also report a two-sided exact sign test. Require a positive lower t bound, a positive average gain separately for each workload and each ledger arm, equal review volume and complete observations. No event in a run makes its recall undefined and precludes a pass. Treat timing, the larger credit buffer and other comparisons as secondary. Do not enlarge the test or retune the model on these blocks. Restart a failed job on its original seed only for a documented infrastructure or measurement problem. Record any such changes.

The primary question differs from the [earlier ranking check](../alert-test/design.md), which used complete runs to set cutoffs. The two experiments also differ in training, traffic realizations and placement. Cross-experiment differences do not isolate the cost of going online.
