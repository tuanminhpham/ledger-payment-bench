# Which payment waited, and where?

[**Open the explorer**](https://tuanminhpham.github.io/ledger-payment-bench/diagnosis/) · [Design on the evaluation revision](https://github.com/tuanminhpham/ledger-payment-bench/blob/2b6975f297dae038afdb3ac5864cb992c65b1116/diag-test/design.md) · [Results](results.json) · [Independent replay](check8.py)

**Which payment waited, and where?** On a private Stellar Core testbed, 64 new runs tested whether a gateway could identify both the delayed payment and the stage of an injected hold before the first receipt. A learned planner achieved 18.51% mean diagnostic recall versus 17.66% for a tuned clock, a gain of 0.845 percentage points (95% CI 0.439 to 1.251). The same AI choosing greedily scored 18.56%. We found evidence for the learned ranking and no incremental benefit from three-slot planning.

**The recording format mattered more.** Each full-record method could retain 100 snapshots in 3,200 bytes. The reference planner used 58.05 ms median CPU per stream versus 7.63 ms for the clock. At a tighter 25 ms ceiling it recovered 8.01% versus 17.66%. A one-byte monitor inspecting *every* pair found all 11,707 target cases. Every planted hold exceeded its threshold. It cannot preserve dwell lengths or explain general ledger delays. These are replay measurements on real private Core streams, with all VMs in each job sharing a host.

## Evidence under a common service contract

We froze the model on 122,400 development payments from 12 paired jobs before acquiring 326,400 new payments on 32 jobs. The 64 evaluation runs produced 108,800 eligible pairs, 17,676 disagreements and 11,707 diagnostic targets (5,789 at admission and 5,918 at forwarding). Two independent implementations agreed on the 44,800 decisions, retained evidence and the aggregate estimates.

| Full-record rule | Correct | Admission | Forwarding | Recall | 25 ms recall | Median CPU | Max stream | Peak tick |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AI with planning | 2,098 | 1,031 | 1,067 | 18.51% | 8.01% | 58.05 | 74.56 | 5.86 |
| Greedy AI | 2,105 | 1,038 | 1,067 | 18.56% | 8.75% | 53.60 | 66.99 | 4.02 |
| Tuned clock | 2,008 | 986 | 1,022 | 17.66% | 17.66% | 7.63 | 10.41 | 2.18 |
| Clock with planning | 1,999 | 980 | 1,019 | 17.58% | 17.58% | 11.68 | 14.95 | 2.32 |
| One acknowledgement first | 1,811 | 883 | 928 | 15.94% | 15.94% | 6.96 | 11.02 | 2.18 |
| Oldest | 500 | 247 | 253 | 4.39% | 4.39% | 6.33 | 8.12 | 2.15 |
| Newest eligible | 640 | 316 | 324 | 5.58% | 5.58% | 6.67 | 11.10 | 2.16 |

The table uses the Python reference. All CPU columns are milliseconds. Allow 250 ms per stream, 10 ms per decision and exactly 3,200 bytes per stream. Run order rotates over three repetitions pinned to one logical CPU with garbage collection suspended. Use separate medians for total and maximum tick times. We charge candidate extraction, scoring, scheduling, serialization and decoding from memory. Exclude common measurement infrastructure, logging, model memory, training, disk I/O, network and evaluation. CPU ceilings were identical. Actual consumption varied. The 25 ms column includes only the prefix of decisions completed before reaching that tighter limit.

## What changed when we allowed planning?

Use the mean of two within-stream percentages for each job. Weight each job equally. Counts are pooled. A gap is the AI planner minus its comparator, in percentage points. Two-sided paired t intervals use 32 jobs. The three secondary tests use Holm-adjusted p-values with ordinary 95% intervals.

| Comparison | Gap [95% interval] | Two-sided p | Wins / losses / ties |
|---|---:|---:|---:|
| Tuned clock | +0.85 [+0.44, +1.25] | 0.0002 | 24 / 8 / 0 |
| Greedy AI | −0.05 [−0.20, +0.10] | 0.5164 | 10 / 17 / 5 |
| Clock with planning | +0.93 [+0.48, +1.38] | 0.0004 | 23 / 8 / 1 |
| One acknowledgement first | +2.57 [+2.13, +3.02] | <0.0001 | 32 / 0 / 0 |

The primary sign test gives p = 0.0070. Leaving out one job at a time gives primary estimates between +0.766 and +0.914 points. The frozen decision including the budget and direction checks **passed**.

| Descriptive slice | Plan | Greedy AI | Tuned clock | Plan minus clock [95% interval] |
|---|---:|---:|---:|---:|
| Crest | 17.36% | 17.43% | 16.65% | +0.71 [+0.14, +1.28] |
| Ramp | 19.66% | 19.68% | 18.68% | +0.98 [+0.37, +1.59] |
| 5 per s | 18.71% | 18.81% | 18.00% | +0.72 [+0.08, +1.36] |
| 2 or 8 per s | 18.30% | 18.30% | 17.33% | +0.97 [+0.43, +1.51] |
| 5 s, cap 1,000 | 18.66% | 18.68% | 17.56% | +1.10 [+0.51, +1.68] |
| 4.5 s, cap 900 | 18.36% | 18.43% | 17.77% | +0.59 [−0.01, +1.19] |

* **Contention.** 11,590 targets were individually reachable. At most 3,206 could simultaneously receive correct early records even with hindsight. The corresponding equal-job means are 99.03% and 28.12%. Out of 6,400 ticks, planning changed the immediate greedy choice on 423 ticks given the same remaining pool. It deferred 406 distinct pairs, eventually selected 105 of them and correctly diagnosed 51 targets among those. In the two separate full runs the planner alone caught 103 targets and greedy alone caught 110.
* **Bursts.** Among 6,517 targets in seconds with at least 240 planned payments, the AI planner diagnosed 695, greedy AI 703 and the tuned clock 659. These are pooled descriptive counts.
* **Other outcomes.** The AI planner selected 2,300 targets. Of these, 198 were late captures, 4 early abstentions and 0 early wrong calls. It obtained a record before either receipt on 2,159 of 17,676 disagreements, including non-targets. It made 0 early accusations among 5,173 discordant shams. Correctly locating a hold on a pair that was not a target earns no credit.
* **Assignment effect.** In 54,690 treated pairs the designated leg alone was late 11,707 times, versus 2,529 in 54,110 sham pairs. The mean within-job contrast was +16.79 [+15.79, +17.78] points. Shared queue effects may remain.
* **Cost sensitivity.** With the tuned clock's actual per-stream CPU as a retrospective ceiling, the planner completed 979 of 6,400 decisions. Recall fell to 2.46% against 17.66% for the clock. Both still reserve 3,200 bytes. This prefix test is descriptive.
* **Alternative sensor.** Checking one byte of threshold flags per pair at age 250 ms correctly located 11,707 targets (100.00%) with five early calls on 54,110 shams, none among the 5,173 discordant shams. Median CPU including decoding was 2.82 ms and the maximum stream median was 4.69 ms. This uses the same 3,200-byte allocation but reads every pair, bypasses the tick limit and cannot return durations. All extra holds exceed the threshold by design.

## Does the result survive a tighter CPU limit?

The reference implementation met all median-based limits. One raw planner tick reached 13.34 ms in the third repetition of Ramp job 9601. The performance loss at 25 ms in Python motivated a separate implementation check. We compiled just the selectors for all four main methods. The Python feature feed, serializer, decoder and worker clock were unchanged. We verified 76,800 decisions and byte records against the original replay, including all three repetitions. No policy was retuned.

| Compiled selector | Median CPU in ms | Recall at 25 ms | Slots at clock cost | Recall at clock cost |
|---|---:|---:|---:|---:|
| AI with planning | 6.77 | 18.51% | 5,921 | 17.38% |
| Greedy AI | 6.69 | 18.56% | 6,061 | 17.83% |
| Tuned clock | 6.37 | 17.66% | 6,400 | 17.66% |
| Clock with planning | 6.46 | 17.58% | 6,208 | 17.22% |

All four completed all slots at 25 ms on the median pass of each stream. Some individual repetitions exceeded 25 ms, up to 31.10 ms for the clock. The planner consumed 8.47% more CPU in summed stream medians than the tuned clock. In the last two columns, we truncated every method at the compiled clock's own measured allowance in each stream. Compared with the clock, planning with AI changed recall by −0.284 points (95% CI −0.791 to +0.223), and greedy AI by +0.170 (−0.255 to +0.594). These exploratory comparisons reuse the same schedules. They do not establish an advantage at the clock's CPU cost. No policy pads its time. These timings exclude building and loading the compiled selector.

The [compiled timings](optimized.json) are independent of the frozen reference measurements. Run `python3 compare_cpu.py` to score them. For fresh measurements use `python3 fast.py /tmp/new-cpu.json` and `python3 compare_cpu.py /tmp/new-cpu.json` with CPython development headers and a C++17 compiler. We used g++ 14.2.0 and CPython 3.12.16 on Linux x86-64.

## What an early diagnosis means

The two payments in a pair are independent. A receipt is timely when the observer gets the successful ledger frame within five seconds of that payment's gateway entry. A disagreement means exactly one payment was timely. At random, one leg receives an additional 350, 850 or 1,600 ms at admission or forwarding, or neither payment receives a hold. We call the last case a sham. A target requires a hold on the only late payment. Correct early diagnosis requires both the right payment and the right stage strictly before either receipt. A missing, late or incorrect record loses credit. An assigned hold is observable ground truth for localization. It does not show that removing that hold alone would have changed the outcome of an individual payment.

Each worker gets one record per tick and no second look at a selected pair. Opportunities arrive five times a second, or alternate between two and eight per second in five-second blocks. Each run reserves 100 × 32 bytes. An idle tick costs the same space. The worker sees the last second's candidates. The sensor clips four elapsed stage times at tick + 10 ms. With those times alone, the decoder names the longest wait of at least 200 ms or abstains. We never give the learned ranker access to stage measurements or intervention labels. It learns which pair to inspect. All seven full-record policies share the same decoder.

A job uses four validators in two KVM guests, two submission paths and an observer in the parent VM. The machines in a job share a host. Three validator votes are required. A targets 1,000 operations every 5 s. C targets 900 every 4.5 s. This comparison varies both settings. Each job stays on one setting. The two 30 s runs in each job have different demand patterns and service rates. Ignore the first 10 planned seconds for scoring. Test peaks (340 and 300 payments/s) exceed development peaks (320 and 260). The intervention distribution stays the same. The measurements come from real private Core runs. Selection uses a chronological replay of those runs. The experiment does not establish performance on separate physical sites or identify a consensus fault.

## Reproduce and inspect

See [setup and acquisition](reproduce.md) for versions, KVM instructions and limits. The [field protocol](acquisition.md), [decision rules](design.md) and [model description](model.md) cover the split, blinding, clock tuning and assignment problem. After installing the listed dependencies, run these commands from this directory.

```bash
sha256sum -c acquisition.txt
sha256sum -c locked.txt
sha256sum -c SHA256SUMS
python3 -m unittest -q test_field test_selector
python3 fit.py
python3 check8.py --json
python3 analyze.py
python3 competition.py
python3 screen_check.py --verify screen-cost.json --results results.json
```

* [Archive receipts](tables/sources.json) link each of the 44 jobs to a workflow artifact and hashes of its two exported files. [Development run](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52696203834) and [evaluation run](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52697098829) include the acquisition steps. Repository tables remain available after artifact expiry.
* Each seed directory has numeric `measurements.json` and acquisition-time XDR audit totals in `verified.jsonl`. Each pair is two groups of five values in order of entry. Each group stores entry, stage boundary, HTTP start, acknowledgement and ledger number. Frame entries give receipt time, decode time and count. Clocks are monotonic seconds local to a run. The original XDR stays off the site.
* Held-out directories add `cost.json`. The `hex` field is a printable encoding of a 3,200-byte buffer. The full record layout is little-endian `<Id4II` for pair index, timestamp, four dwell lengths in microseconds and acknowledgement count. Index 4294967295 means idle. Timing histories, indices, raw research tables and JSON encoding are audit metadata outside the retained buffer. The flags buffer instead has one byte per scored pair plus unused capacity.
* [Results](results.json) include subgroup estimates, [competition](competition.json) describes different decisions, and [supplemental screen costs](screen-cost.json) charge decoding as well as recording. The original flags timing in the individual logs ends at writing the bytes. The explorer uses the supplemental measurement. For new timings on Linux choose unused output paths for `python3 budget.py /tmp/diag-full` and `python3 screen_check.py --write /tmp/diag-flags.json`. Do not expect historical CPU measurements to reproduce exactly.

## How to read the controls

A target is individually reachable if any tick permits a timely, decodable 32-byte record for it. For the joint ceiling we compute a maximum bipartite matching of all targets to those feasible ticks, without peeking in the actual policy. The difference isolates conflicts under the fixed one-pair-per-tick rule. Any remaining difference from this ceiling includes lack of future information. The ceiling is a bound on this recording format, with no learned minimum age restriction. A flag-only monitor operates under a different access rule.

The three adjusted contrasts share the learned planner as reference. A planning gain needs a significant win over the same model choosing greedily. A learning gain at matched scheduling needs a win over the planned clock. The latter keeps the coefficients selected for the greedy clock. Its planner uses the same empirical survival distribution as the learned planner. It is not a separately optimized planned clock. The primary test, both rate and profile checks and all three Holm decisions were fixed before acquisition.

The follow-up in [competition.py](competition.py) asks a greedy selector to choose from the planner's exact remaining set at each actual tick. Repeated deferrals can refer to one pair, so unique counts are listed separately. These within-tick comparisons describe choices. The full-policy replay is the comparison of outcomes. The follow-up also truncates each run at the tuned clock's own measured CPU allowance, using cumulative microseconds for the repetition with median total CPU. This retrospective limit was unknown to the policy during the run. It excludes incomplete decisions and never spends later slots first. Both follow-ups are exploratory.

[Schedule 9625](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52697098829/job/163087415008) timed out during network startup on its first attempt. Only this incomplete job was repeated at the same revision with the same inputs. No choice depended on a diagnostic outcome.
