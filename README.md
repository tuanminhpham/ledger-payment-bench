# Do faster ledgers mean faster payments?

[**Explore gateway diagnoses**](https://tuanminhpham.github.io/ledger-payment-bench/diagnosis/) · [Frozen design](https://github.com/tuanminhpham/ledger-payment-bench/blob/2b6975f297dae038afdb3ac5864cb992c65b1116/diag-test/design.md) · [Full analysis](diag-test/) · [Three-host runner](trace-sites/)

**Which payment waited, and where?** On a private Stellar Core testbed, 64 new runs tested whether a gateway could identify both the delayed payment and the stage of an injected hold before the first receipt. A learned planner achieved 18.51% mean diagnostic recall versus 17.66% for a tuned clock, a gain of 0.845 percentage points (95% CI 0.439 to 1.251). The same AI choosing greedily scored 18.56%. We found evidence for the learned ranking and no incremental benefit from three-slot planning.

**The recording format mattered more.** Each full-record method could retain 100 snapshots in 3,200 bytes. The reference planner used 58.05 ms median CPU per stream versus 7.63 ms for the clock. At a tighter 25 ms ceiling it recovered 8.01% versus 17.66%. A one-byte monitor inspecting *every* pair found all 11,707 target cases. Every planted hold exceeded its threshold. It cannot preserve dwell lengths or explain general ledger delays. These are replay measurements on real private Core streams, with all VMs in each job sharing a host.

**Does the CPU comparison survive optimization?** Compiling all four main selectors preserved every decision. Median CPU fell to 6.77 ms with the learned planner and 6.37 ms with the clock. Both completed all 100 decisions within a 25 ms median allowance per stream. With each stream capped at what the compiled clock itself used, the planner scored 17.38% versus 17.66% for the clock. [Check the implementation and the equal-budget test](diag-test/#does-the-result-survive-a-tighter-cpu-limit).

## Earlier study of selection at service time

[**Explore service-time selection**](https://tuanminhpham.github.io/ledger-payment-bench/trace/) · [Study design](https://github.com/tuanminhpham/ledger-payment-bench/blob/c89b365fc2d1d31e92b9dbf6a93ebd96353c3a47/trace-test/design.md) · [Measured trials](trace-test/) · [Three-host runner](trace-sites/)

**Which pair should a free trace worker choose?** A gateway can take only five queue snapshots a second. We compared nine online policies on 32 new schedules with 672,000 synthetic payments in 128 private Stellar Core runs. Each 30-second stream has ten seconds of warm-up. Each method has access to the same 100 opportunities per stream.

**At five starts/s**, the adaptive score caught 9.21% of pairs with exactly one timely receipt, compared with 9.20% for a fixed clock tuned on historical data. The mean paired difference was +0.008 [−0.183, +0.198] percentage points. The adaptive score did not outperform the tuned clock in the primary test.

**When service alternated between two and eight starts/s**, the adaptive score caught 8.95% versus 8.76% with the tuned clock. Changing the rate input alone contributed +0.011 [−0.026, +0.048] points relative to holding that input at five. None of the five secondary comparisons passed Holm correction.

The best reason to change the service policy comes from a descriptive replay. At five slots/s, serving the older queued alerts in arrival order caught 1.64%. Selecting a pair when service was available caught about 9.2% with either method. The algorithms and eligibility rules also differ. [Inspect the controls, queue readings and offline ceiling](trace-test/). Each job ran on one physical host with two validator guests and a parent VM. The [physical protocol](trace-sites/) has local integration checks only.

## Earlier study of traffic bursts

[**Explore the burst trial**](https://tuanminhpham.github.io/ledger-payment-bench/burst/) · [Locked design](https://github.com/tuanminhpham/ledger-payment-bench/blob/21ff0ab17c36e46e5b4d092ae3971fb8bdf33d1b/burst-test/design.md) · [Paired measurements](burst-test/tables/) · [Test the model](burst-test/burst.md)

**Do warnings survive a traffic spike?** This policy estimates when a pair is most likely to have one timely payment. It can save up to ten reviews for that window. In 108 private Stellar Core runs, each of 14 policies spent exactly 17,640 reviews on the same 176,400 eligible pairs. We verified 529,200 payments across 36 schedules.

**Primary result.** Before either receipt, the fitted policy caught 23.57% of the target pairs on average across both burst profiles. The earlier learned allocator caught 19.72%. The gain was +3.85 [+2.58, +5.12] pp (p < 0.0001). Both burst profiles improved and the primary test passed.

**What accounts for the difference?** Six of eight comparisons passed Holm correction. Projecting multiple receipts helped by +1.44 pp over the latest receipt alone. Neither fitting the peak nor adapting the opening showed a gain over its matched fixed rule. At five trace starts/s, a queue replay yielded 1.27% mean recall at service start versus 1.23% for the earlier rule. [Read the control comparisons and trace-start replay](burst-test/). Each job used two guests on one parent VM. The traffic was synthetic, the alerts ran in shadow mode and the experiment did not test geographic transfer.

## Earlier allocation trial

[**Explore the allocation trial**](https://tuanminhpham.github.io/ledger-payment-bench/pacing/) · [Locked design](https://github.com/tuanminhpham/ledger-payment-bench/blob/2b845748721c85ad6de6be31548add54069e62e5/pacing-test/design.md) · [Raw records](pacing-test/tables/) · [Three-site protocol](sites/)

**When should a gateway save its next alert?** We tested a learned spending rule on 67,200 pairs during 48 fresh Stellar Core runs. Every rule spent exactly 6,720 alerts. The learned rule caught 29.43% of pairs with one payment on time before either payment was observed. The previous cutoff caught 25.51%, a recalibrated cutoff 27.16% and a credit-dependent cutoff 25.33%. These are unweighted means across runs.

**What did learning add?** The learned policy minus the recalibrated cutoff was +2.28 [−2.56, +7.11] percentage points, with a paired 95% interval across twelve schedules. The learned policy did not clear the five-control test. Its gain over the recalibrated cutoff remained uncertain. [Compare the controls and the replay](pacing-test/). The three virtual machines in each experiment shared a physical host. We have no cross-region measurement.

## Earlier streaming experiment

[**Explore live alerts**](https://tuanminhpham.github.io/ledger-payment-bench/live/) · [Data and verification](live-test/) · [Fixed design](https://github.com/tuanminhpham/ledger-payment-bench/blob/0da776b807e72ce877b5527631c6cc9184035469/live-test/design.md) · [All 48 trials](live-test/tables/outcomes.csv)

**Which pairs can a gateway identify before either payment is observed?** In 12 jobs, a quorum had to span two guest machines. We recorded 201,600 payments and 67,200 real-time decisions for each policy. With 6,720 review slots and room to save ten unused credits, boosted trees caught **25.20%** of uneven pairs versus **26.62%** for the phase and load table. The primary comparison did not pass its prespecified rule.

**The comparison changed direction.** Ranking the exact same scores at the end of each run put trees ahead by 3.37 percentage points. Their relative advantage declined in every job under live constraints. The [paired comparison](live-test/tables/paired.json) was chosen after inspecting outcomes.

**What did the spending limit allow?** On the same scores, ranking pairs after each run would have caught 66.04%. Even a scheduler that knew every outcome could only reach 62.17% mean recall with ten credits of carry. The [offline calculation](live-test/limits.md) keeps the same earning rate and review volume. This is a shared-host experiment using separate operating systems, synthetic traffic and private networks.

## Earlier workload and ranking experiments

[Explore workload transfer](https://tuanminhpham.github.io/ledger-payment-bench/#transfer) · [Check alert ranking](https://tuanminhpham.github.io/ledger-payment-bench/#alerts) · [Protocol and data](transfer-test/) · [Reproduction](#reproduce-the-results)

**More payments on time does not guarantee that two payments arrive together.** At a matched nominal rate, shorter ledger targets improved individual five-second success in 40 of 40 paired workload comparisons. In 25 of 40, fewer pairs were both late while more had exactly one payment late. These comparisons come from 20 schedules with two workloads each. They share a single implementation and use loopback networks.

**Probability accuracy and alert ranking gave different answers.** Boosted trees did not consistently outperform simpler tables in the [first transfer test](transfer-test/FINDINGS.md). We then tested a frozen top-decile ranking on eight new hosted schedules. Mean recall was **64.57%** versus **61.22%** for the strongest reference. It passed the [separate ranking criterion](alert-test/). The ranking is retrospective. An [input comparison](alert-test/#what-changed-when-we-matched-inputs) found that restricted trees lost their edge over the table. The full model identified about 116 additional true cases at the same 4,480 review slots, in expectation over ties.

All 80 earlier workload and ranking runs used four validators, two submitters and one observer. We verified 336,000 payments against Stellar Core observer records. The [public ledger sample](transfer-test/tables/context.csv) provides separate timing context. It contains no client submission times.

## Earlier measurements

[Separate entry validators](https://tuanminhpham.github.io/ledger-payment-bench/#ingress) · [Compare matched capacity](https://tuanminhpham.github.io/ledger-payment-bench/#capacity) · [Explore payment deadlines](https://tuanminhpham.github.io/ledger-payment-bench/) · [Compare ledger order](https://tuanminhpham.github.io/ledger-payment-bench/#order) · [Get the follow-up data](crossover/tables/) · [Reproduce the results](#reproduce-the-results)

**Two paths, two entry validators.** In [16 controlled runs](ingress-test/FINDINGS.md), shortening the target at equal nominal capacity changed the split rate by **+1.54 pp** with contrasting delay traces and **+1.38 pp** with identical assigned delays. The difference was **+0.17 pp**. The exploratory 95% interval was −5.16 to +5.49 pp. Each estimate uses four paired schedules. We calculated differences before rounding.

The [offline forecasting check](ingress-test/FINDINGS.md#can-earlier-measurements-predict-later-deadline-outcomes) uses the same measurements. The average from earlier runs had the lowest mean absolute error (1.75 pp). Paired history gave 3.22 pp and estimates by second gave 4.63 pp.

**How much of the change survives a matched rate?** In [12 fresh runs](rate-test/FINDINGS.md) with 68,400 payments, shortening the target from 5.0 s to 4.5 s changed the share of payment pairs in different ledgers by **−2.03 pp** at the same ledger cap. At the same nominal rate of 200 classic operations/s, the change was **+0.18 pp**. Its exploratory 95% interval includes zero. Four short schedules cannot establish equivalence.

ANET Lab tested private seven-node Stellar Core 30.0.0 networks. [Check the three settings and individual schedules](rate-test/README.md) or compare the earlier experiments below. All differences use unrounded rates, expressed in percentage points (pp).

## Earlier experiments with 1,000 operations per ledger

### How many payments arrived on time?

We measured elapsed time from actual dispatch until an observer received the ledger record. We checked each transaction hash and execution result. Late attempts stay in the denominator. The clock excludes wallet notifications.

| Experiment | Load | 5.0 s target | 4.5 s target | Gain |
| --- | ---: | ---: | ---: | ---: |
| [Irregular bursts, both orders](crossover/FINDINGS.md) | 190/s | 53,159 / 68,400 (77.72%) | 62,173 / 68,400 (90.90%) | **+13.18 pp** |
| [Periodic bursts](pilot/metrics.csv) | 190/s | 26,798 / 34,200 (78.36%) | 30,851 / 34,200 (90.21%) | +11.85 pp |
| [Periodic bursts](pilot/metrics.csv) | 10/s | 1,507 / 1,800 (83.72%) | 1,650 / 1,800 (91.67%) | +7.94 pp |

Each gain is the difference in unrounded rates, in percentage points (pp). In the follow-up the bursty path gained **13.19 pp** and the shuffled path gained **13.16 pp**. Starting the clock at planned dispatch gave an overall gain of 13.20 pp. The [separate-decoder check](pilot/diagnostic_paired.csv) contains another 34,200 attempts and stays separate from the main comparisons.

### Which payment waited for a later ledger?

We paired consecutive payments, one per path. The **inclusion gap** is the percentage of all pairs where the bursty payment entered a later ledger minus the percentage where the shuffled payment did. Pairs in the same ledger count in the denominator. A positive shift means the bursty path waited for a later ledger more often relative to the shuffled path when the target shortened. This measure uses ledger positions and has no deadline.

| Delays and send order at 190/s | Pairs per target | Gap at 5.0 s | Gap at 4.5 s | Shift |
| --- | ---: | ---: | ---: | ---: |
| Periodic, original | 17,100 | −0.30 pp | +1.35 pp | +1.65 pp |
| Irregular, original | 17,100 | −0.99 pp | +0.39 pp | +1.38 pp |
| Irregular, reversed | 17,100 | +0.26 pp | −0.89 pp | −1.16 pp |
| **Irregular, both orders** | **34,200** | **−0.36 pp** | **−0.25 pp** | **+0.11 pp** |

The last row combines the two irregular orders. The original order put the bursty payment second in three of four schedules. Reversing the order swapped the two sends within every pair. Both paths received the same number of 20 ms and 120 ms delay bins.

Across four schedule means, the exploratory 95% t interval was **−1.81 to +2.03 pp**. It includes zero and the earlier +1.65 pp estimate. The follow-up did not establish a consistent direction. See the [per-schedule results](crossover/FINDINGS.md), [pre-run design](crossover/design.txt) and [recorded delays](crossover/tables/traces.json).

## What the measurements cover

The repository contains 1,671,000 payments across 348 experimental runs. The [burst trial](burst-test/) adds 529,200 across 108 runs. The [allocation trial](pacing-test/) contributes 201,600 in 48 runs. Two one-host [integration checks](sites/loopback_checks.json) are excluded. The [distributed check](live-test/) contributes 201,600 in 48 runs. The [transfer test](transfer-test/) adds 201,600 in 48 runs and the [alert check](alert-test/) another 134,400 in 32 runs. The [separate-entry check](ingress-test/) contributes 91,200 payments in 16 runs. The [capacity comparison](rate-test/) accounts for 68,400 attempts in 12 runs. The [original pilot](pilot/README.md) includes 72,000 main and 34,200 diagnostic payments. The [follow-up](crossover/README.md) adds 16 runs with four matched 45-second schedules. It reuses the original arrivals and replaces the nine-second cycle with five irregular bursts per schedule.

Payments sharing a ledger are dependent. Four networks ran concurrently on one host in each follow-up schedule. Dispatch lag varied. The periodic baseline was recorded separately, and keeping a cap of 1,000 operations per ledger changes nominal capacity per second when the target changes. These measurements cannot isolate a single cause or predict public-network performance.

## Reproduce the results

Run these offline checks from the repository root with Python 3.12 and the standard library.

```sh
python3 pilot/reproduce.py
(cd crossover && python3 verify_tables.py)
python3 rate-test/reproduce.py
python3 ingress-test/reproduce.py
python3 ingress-test/forecast.py
python3 transfer-test/reproduce.py
python3 transfer-test/context.py
python3 alert-test/verify.py
python3 live-test/verify.py
python3 live-test/analyze.py
python3 live-test/replay.py
python3 live-test/limits.py
python3 live-test/compare.py
python3 pacing-test/verify.py
python3 burst-test/pairs.py
```

The checks verify file integrity, reconcile successful transactions with the recorded execution audits and recompute the reported statistics. To run new private networks, follow the [original instructions](pilot/README.md#run-a-fresh-experiment) or [follow-up instructions](crossover/README.md#optional-fresh-experiment). Keep generated node credentials and raw logs local.

To reproduce the model fits and score tables in a Python 3.12 environment, run the following. The two forecast tasks use different information and units. See the [model plan](transfer-test/model-plan.md) and [aggregate check](transfer-test/aggregate-plan.md).

```sh
python3 -m pip install -r transfer-test/requirements.txt
python3 transfer-test/predict.py
python3 transfer-test/aggregate.py
python3 alert-test/evaluate.py
python3 alert-test/ablation.py
python3 live-test/train_live.py
python3 live-test/test_online.py
python3 burst-test/fit_burst.py
python3 burst-test/audit.py
python3 burst-test/sensitivity.py
```

## Run the demo locally

Rebuild [the demo data](tools/build_demo_data.py) from the payment archives, matched counts and delay traces. The site runs entirely in the browser.

```sh
python3 tools/build_demo_data.py
python3 tools/verify_demo.py
python3 tools/build_capacity.py
python3 tools/build_ingress.py
python3 tools/build_transfer.py
python3 tools/build_live.py
python3 tools/build_pacing.py
python3 tools/build_burst.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open [the local demo](http://127.0.0.1:8000/). In **Payment deadlines**, choose an experiment, delay pattern and schedule. Move the deadline between one and eight seconds. In **Ledger order**, compare the original and reversed sends, inspect paired counts and view the two delay traces. In **Capacity**, compare a fixed cap with a matched nominal service rate. In **Entry validators**, compare distinct or identical delay assignments and inspect the forecast errors. In **Model transfer**, choose a test series and workload, compare the five models or inspect how a fixed review queue performs. In [Live alerts](https://tuanminhpham.github.io/ledger-payment-bench/live/), choose an operating limit and compare decisions with the maximum allowed by the same budget. In [Burst alerts](https://tuanminhpham.github.io/ledger-payment-bench/burst/), change the comparator, workload and lead requirement. Inspect each job and the eight adjusted comparisons.
