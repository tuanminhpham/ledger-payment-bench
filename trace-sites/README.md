# Can a service-time ranking policy transfer across three physical sites?

**Protocol and integration checks only. No three-site measurements are included.** The [virtual experiment](../trace-test/) uses the same scoring and service logic. Its results stay separate. The commands here use the pinned four-vote, three-site [network driver](../sites/run_sites.py) and private asset verification.

## What changes across hosts?

Place two validators, both submitters, the observer and one measurement worker on the controller. Each other host runs one ingress validator. Require all four votes. Each controller needs both remote sites. Rotate the controller daily. Swap the entry validator placement after six days in each twelve-day cycle. Alternate the clustered path and the shuffled path. Vary start time across three two-hour UTC windows. These are repeated observations of the same three hosts.

Each day has four fresh networks in balanced order. Spike and Wave each run once with A (1,000 operations every 5 s) and C (900 every 4.5 s). A and C share their planned dispatch schedule within each profile. Use 30 s of traffic per run, including 10 s of warm-up, and the nine rules in the [service design](../trace-test/design.md). Every policy sees the same 100 opportunities to take a point sample. The primary worker waits at least 200 ms between snapshots. It reads both upstream relay queues only after the policies choose. An empty opportunity expires. A shared queue reading cannot identify bytes belonging to one transfer.

| Phase | IDs | Days | Runs | Payments | Scored pairs | Slots per policy |
|---|---|---:|---:|---:|---:|---:|
| Flat service calibration | 9400–9411 | 12 | 48 | 252,000 | 84,000 | 4,800 |
| Flat service evaluation | 9412–9435 | 24 | 96 | 504,000 | 168,000 | 9,600 |
| Optional switching evaluation | 9412–9435 | 24 | 96 | 504,000 | 168,000 | 9,600 |

The numbers above are planned totals. The optional block follows the four flat trials on each evaluation day, under the same offered load but in new networks. It alternates two and eight opportunities/s. The fixed block order makes service differences descriptive.

## Prepare and run

First follow the [hardware, network isolation, runtime, evidence and SSH checks](../sites/README.md#before-deployment). Confirm three separate physical allocations and regions from independent records. Check the three inventory bindings and host keys, private routes, firewall and clocks. The software checks reject many placement errors but cannot prove physical separation. Never use public networks or live assets. Keep identical private inventories and the same pinned code on all three hosts. Fix the first UTC date and whether to include the switching block before starting.

The examples run from the repository root. Substitute the first UTC date. Run the preflight on each controller with the appropriate index.

```sh
set -eu
umask 077
inventory="$HOME/private-sites.json"
out="$HOME/private-traces"
python3 trace-sites/site_plan.py 2030-01-01
python3 sites/hosts.py --preflight "$inventory" --controller 0
```

Run only on the assigned controller, in the scheduled order and time window. Each invocation starts a fresh process. Here is the first calibration day.

```sh
seed=9400
for position in 0 1 2 3; do
  python3 trace-sites/run_trace.py "$inventory" "$out" "$seed" "$position"
done
```

The program checks inventory, clocks, mesh, traffic, seven-node agreement, XDR payment records, dispatch schedules, sampling intervals and exact decision replay. Record any failure separately. Preserve unsuccessful measurements. Retry only a documented startup or instrumentation failure in the original window, on the exact same settings. Archive the failed directory outside the live path first. A missing trial, unresolved payment failure or zero event count prevents a complete success claim.

Never share the raw trial directories. They contain private configuration, disposable keys, addresses and machine records. For private analysis collect only `site-private.json` and `audited.json` from each completed run. Preserve `trials/SEED_MODE_ARM/` relative to the output directory. Keep these reports private too.

## Lock the comparator

After day 12, securely collect the 48 report pairs on the analysis host. Create the lock before the first evaluation window.

```sh
python3 trace-sites/physical.py lock "$inventory" "$out"
```

At the actual calibration slots, replay 71 fixed leads from 100 to 1,500 ms in 20 ms steps. Take the best mean early recall across 24 runs per ledger setting, breaking ties toward the shorter lead. This optimizes the greedy fixed policy. The learned policy and expiry control use the same chosen lead as their timing reference. The trees remain frozen. Copy the same private `$out/lead-lock.json` to each controller's output directory. Record its digest and creation time independently before testing. The program checks consistency and timestamps but cannot attest to when someone inspected a file.

On days 13–36 use the same four commands with the assigned evaluation seed. If specified in advance, follow them with the optional block.

```sh
for position in 0 1 2 3; do
  python3 trace-sites/run_trace.py "$inventory" "$out" "$seed" "$position" --variable
done
```

## Analyze the held-out days

Collect the evaluation reports into the same private analysis directory. The primary command recomputes the lock and checks all scheduled reports. The optional command additionally requires a full switching evaluation.

```sh
python3 trace-sites/physical.py summary "$inventory" "$out" > "$out/summary.json"
python3 trace-sites/physical.py variable "$inventory" "$out" > "$out/switching.json"
```

An event has exactly one payment receipt within five seconds of its own dispatch. A hit requires the actual snapshot to precede both receipts. Count every event after warm-up. Average four paired recall differences per date, then weight dates equally. The unit of analysis is the date. Each controller has eight evaluation dates.

For a joint transfer claim at five starts/s, require a positive lower endpoint of the two-sided 95% paired Student interval in every controller stratum against **both** the optimized fixed lead and its expiry-aware control. All six inequalities must hold. A pooled win or optional result cannot replace this gate. This conjunction tests one joint claim. The intervals are marginal, with no simultaneous coverage guarantee. Inspect individual date differences and eight consecutive three-day averages for sensitivity. Day-level inference assumes independent differences and is fragile with eight dates per controller or serial dependence. The summary also reports exact two-sided sign tests excluding ties. The same hosts recur. Do not extrapolate to a population of independent networks. For any claim that rate adaptation and the learned score both transfer, specify the switching block before the first day. The analysis requires primary success first. Then require a positive lower 95% bound at **each** controller under switching service against all four controls (tuned clock, expiry-aware clock, constant rate and constant risk). Report the joint result only if every comparison passes. Use the other estimates descriptively. This conservative rule may have little power on eight dates per origin. Failure to pass is inconclusive.

The replay-only `flat_risk` comparison isolates the tree estimate. Replay the same recorded opportunities with each tree probability replaced by the fixed historical training prevalence (13,107 / 176,400). Keep the original expiration adjustment, prior, rate response, candidate eligibility and tie rule. This is one additional offline replay. The live `constant` policy keeps the model and sets the scoring rate to five in every slot. A win against fixed or expiry-aware timing alone does not isolate the tree. The summary reports assigned slots, stale selections, hits with at least 250 ms lead and hits with a nonempty upstream queue on either path.

## Checks without remote access

With the [Python dependencies](../crossover/requirements.txt) installed, the following tests generate invented records and never contact a host.

```sh
python3 trace-sites/test_physical.py
```

The separate integration checks below require the pinned Core runtime on one isolated Linux test machine. Use a non-root account. They substitute local pipes for SSH, mock machine checks and traffic counters, and use out-of-study IDs. All seven Core processes run on that one machine. Results are excluded from calibration, evaluation and any cross-site claim.

```sh
python3 trace-sites/check_local.py
python3 trace-sites/check_local.py --variable
```

[Local test records](loopback_checks.json) cover Spike A at five starts/s and Wave C with variable service. The independent XDR audit confirmed 5,400 and 5,100 successful synthetic payments, respectively. Each run replayed all 900 policy choices at 100 sample times. The calibration grid matched the fixed rule’s live hit count at the test lead in the flat trial. Ledger numbers and hashes will vary on another run.
