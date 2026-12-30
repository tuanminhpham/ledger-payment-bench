# Real-time alerts across two validator machines

[Explore all schedules](https://tuanminhpham.github.io/ledger-payment-bench/live/) · [Live rules](model.md) · [Schedule-level evidence](tables/) · [Ceiling calculation](limits.md)

The client sent pairs of independent payments through separate entry validators. A positive event means one and only one payment was observed within five seconds of its own dispatch. Each policy made decisions during the experiment without changing the way a payment was routed. We compare mean recall across schedules at identical review volume. Precision below pools all 6,720 slots per method.

## What happened?

| Rule | Carry limit | Mean recall | True alerts | Precision | Below cutoff |
| --- | ---: | ---: | ---: | ---: | ---: |
| Every tenth pair | 10 | 10.59% | 496 | 7.38% | 0.00% |
| Ledger phase | 10 | 27.95% | 1,126 | 16.76% | 64.35% |
| Phase × load | 10 | 26.62% | 1,058 | 15.74% | 64.81% |
| Logistic model | 10 | 23.46% | 907 | 13.50% | 63.17% |
| Boosted trees | 10 | 25.20% | 1,000 | 14.88% | 64.38% |
| Phase × load | 100 | 48.96% | 2,167 | 32.25% | 12.84% |
| Boosted trees | 100 | 52.45% | 2,220 | 33.04% | 19.63% |

- **Primary comparison.** Trees minus the table gave −1.42 [−3.15, +0.31] percentage points in recall. Brackets show a paired 95% t interval over 12 equally weighted jobs. The two-sided sign test gave p = 0.38770. The gains under steady and surge load were −3.12 and +0.28 points. The primary comparison did not pass its prespecified rule.
- **Timing.** 67,200 of 67,200 decisions preceded both observed receipts. The 95th percentile from the second dispatch to a decision was 2.07 ms, including the submission response. Computing the policies alone took 0.097 ms at the 95th percentile. Trees flagged 1,000 true cases before either receipt and the table flagged 1,058. We did not intervene or measure prevented delays.
- **Secondary comparison.** When the two policies could bank 100 credits with recalibrated cutoffs, trees minus table gave +3.49 [−0.37, +7.36] points of recall. Credits accumulated at the same rate and the total review count was unchanged. The below-cutoff column counts a decision required by the credit limit or the need to finish the quota.
- **Same-stream diagnostic.** Retrospective ranking of the tree scores would reach 66.04% mean recall. A scheduler with access to labels could reach at most 62.17% under ten credits. Increasing the limit to 100 raises the upper bound to 88.29%. The dynamic program is checked by exhaustively enumerating small cases. See the [additional plan](https://github.com/tuanminhpham/ledger-payment-bench/blob/d7307342b884854aed504ddf2a55a38c8454d8c5/live-test/limits.md) recorded during execution before inspecting outcomes, and [results for all four cutoff and carry combinations](tables/limits.csv).
- **Payment outcomes.** Individual timeliness improved in 23 of 24 matched comparisons. In 11, the shorter ledger target reduced the fraction with both payments late but increased the fraction with exactly one late. Each of the 12 schedules supplies two comparisons. Shortening the target changes both the batch size and cadence.

## Execution record

The [fixed comparison](https://github.com/tuanminhpham/ledger-payment-bench/blob/0da776b807e72ce877b5527631c6cc9184035469/live-test/design.md), [model bytes](https://github.com/tuanminhpham/ledger-payment-bench/blob/0da776b807e72ce877b5527631c6cc9184035469/live-test/model.json) and [analysis](https://github.com/tuanminhpham/ledger-payment-bench/blob/0da776b807e72ce877b5527631c6cc9184035469/live-test/analyze.py) precede the new measurements. The preflight [quorum check](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52673447013) used no measured payments. The [first campaign](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52673681080) encountered a startup race on schedule 6111 before traffic. We allowed the existing readiness check to wait for the **info** field and [repeated that schedule](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52673951913). The test seeds, policy, scoring code and endpoints stayed fixed.

## Did the order of the scorecards change?

Using the same new pairs, ranking after the run put trees at **66.04%** and the table at **62.67%**. At a ten-credit limit, live recall was **25.20%** and **26.62%** respectively. In a [post hoc analysis](compare.py), the tree advantage fell in all 12 jobs, by an average 4.79 percentage points (descriptive 95% interval 2.92 to 6.66). This concerns the change in the gap. Trees did not lose every job. The [paired results](tables/paired.json) include each job and all cutoff and carry combinations. A phase-only table led the five ten-credit policies at 27.95%. A wider buffer brought trees to 52.45% and the recalibrated table to 48.96%. Their paired interval includes zero.

The tree score’s retrospective recall exceeded the label-informed ceiling in 28 of 48 runs. The remaining gap between realized recall and what the budget could achieve means that credit limits explain only part of the loss. This comparison assumes the same input traces under all rules and requires a replication on new jobs before drawing broader conclusions.

## Files and checks

The [origin manifest](tables/sources.json) records the original archive digests and the hashes of their payloads. Each directory contains raw synthetic payment attempts, timestamped decisions, run diagnostics, ledger agreement records, guest traffic counters, frame readiness times and the totals from the [independent XDR checker](../transfer-test/verify_xdr.py). Raw XDR and local node credentials stay on the ephemeral runner. Without those raw frames, public replay verifies the submitted measurements and audit totals but cannot redo the original binary decode.

## Verify the results

From the repository root in Python 3.12, run:

```sh
(cd live-test && sha256sum -c frozen.txt && sha256sum -c SHA256SUMS)
python3 live-test/verify.py
python3 live-test/replay.py
python3 live-test/analyze.py
python3 live-test/limits.py
python3 live-test/compare.py
python3 tools/build_live.py --check
```

To check the model fit and streaming scores use the [model instructions](model.md). The static demo reads [bundled data](../docs/live/data.js) and can run from a local static server. For fresh trials run the [distributed workflow](../.github/workflows/live.yml) manually. Each manual run schedules all 12 jobs. Download only the five measurement files per job. A new realization will differ in account hashes, timings and outcomes.

## The two guest machines

One hosted Ubuntu runner launches two independent Linux guests with QEMU. Each has a separate kernel, boot ID, memory, interface, process tree and RAM-only SQLite state. Guest 1 hosts validators 0 and 2. Guest 2 hosts validators 1 and 3. The runner hosts both submitters, the observer and the dispatch client. A three-of-four quorum needs votes from both guests. The guests share the runner's CPU and power domain, so this tests communication between virtual machines on one host. It cannot measure geographic propagation or host failures.

A network namespace encloses the three machines. It contains a Linux bridge at `10.42.0.1`, guest interfaces at `10.42.0.2` and `10.42.0.3` and no default route. The runner brings up two TAP interfaces and drops privileges before launching QEMU. Each guest receives its own configuration over a control share. All validator traffic uses real TCP connections over virtual NICs. A validator opens its database locally and runs as an ordinary guest account. The control share carries startup files, clocks, interface counters and private logs. No private key, node database or raw control file is part of the published archive.

The workflow downloads the distribution kernel and matching modules from Ubuntu's signed package indexes. It fixes the Core binary by SHA-256, creates a minimal initramfs, and records whether the machine used KVM or QEMU software emulation. Guest clocks are initialized from the runner and checked against it over four exchanges after initialization. The shortest round trip bounds uncertainty in the midpoint estimate. The test rejects a startup offset plus half trip time over 500 ms. All payment, forecast and observer timestamps come from one monotonic clock on the runner. Interface byte counters include synchronization, administrative checks and consensus, so they establish traffic activity rather than per-payment overhead.

Use the workflow in the repository for a full repeat on a disposable Ubuntu 24.04 runner. Control paths expect a fresh VM directory. Each trial copies two configs per guest, starts fresh databases, waits for agreement, and sends a stop marker after testing. The next trial starts only when both VMs have removed the prior node state and signaled readiness.
