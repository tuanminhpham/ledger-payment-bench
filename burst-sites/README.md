# Three-site extension for burst traffic

**Protocol and offline fixtures only.** This directory contains no physical or regional measurements. Keep its results separate from the [two-guest experiment](../burst-test/) and the [earlier three-site protocol](../sites/).

## What changes?

The controller runs Flash and Train in both ledger settings on every measurement date. It imports the [fourteen frozen policies](../burst-test/burst.md) and their replay checks before loading the shared regional controller. The binding is local to this process. Always launch one fresh Python process per trial.

| Profile | Planned payments/s | Payments per trial | Scored pairs | Alerts per policy |
|---|---|---:|---:|---:|
| Flash | 80 and 280 in random order every two seconds | 5,400 | 1,800 | 180 |
| Train | Cyclic shifts of 260, 260, 110, 110, 110 every five seconds | 5,100 | 1,700 | 170 |

Use fresh seeds 9200–9211. A targets 5 seconds at 1,000 operations per ledger. C targets 4.5 seconds at 900. Each 30-second trial has ten seconds of warm-up. The four trials in each daily block use a balanced order. A and C receive the same planned workload within each profile. The controller rotates among the three sites, four blocks per controller. Entry validators exchange sites after six days. The clustered delay trace alternates between them by seed parity, with the shuffled trace on the other path. This follows the original regional placement plan.

The principal setting requires 4 of 4 validator votes. Two validators run at the controller, one at each remote site. A separate optional 3-of-4 block checks quorum sensitivity. Schedule the four principal trials first and any optional block afterwards, within the assigned two-hour window. Per quorum the plan calls for 48 trials, 252,000 payments, 84,000 scored pairs and 8,400 alerts per policy.

## Before starting

Read and follow the [original prerequisites and SSH preflight](../sites/README.md#before-deployment). Use only authorized bare-metal systems with independently confirmed allocations in three distinct regions and an isolated, privately routed test network. Keep inventory, private evidence, keys and trial outputs outside the checkout. Verify host keys, firewall, clocks, identities and the deployment record independently. Automated checks alone cannot establish location or tenancy. All hosts need the same pinned checkout and runtime.

Freeze the inventory order, first UTC date and quorum plan. Print this extension’s schedule, substituting the locked first date. The example date is illustrative.

```sh
python3 burst-sites/site_plan.py 2030-01-01
```

From each controller, run the original preflight with its inventory index. Only the assigned controller launches a block in its UTC window. For example, after preflight on the first controller, the first principal block uses the commands below from the repository root.

```sh
set -eu
umask 077
inventory="$HOME/private-sites.json"
out="$HOME/private-burst-results"
seed=9200
for position in 0 1 2 3; do
  python3 burst-sites/run_burst.py "$inventory" "$out" "$seed" "$position" --quorum 4
done
```

The entry point verifies the frozen manifest, confirms all three hosts, checks both private paths and validates the schedule, observer XDR and chronological decisions. Record failures separately. Retry only documented startup or instrumentation failures in the original window on the same condition. Preserve incomplete or unfavorable measurements. Do not claim complete coverage after an unresolved failure.

## Analysis

Never publish the trial directories. Collect only the two private reports `site-private.json` and `audited.json` from each trial as described in [the original protocol](../sites/README.md#schedule-and-operation). Preserve the directory structure. Use the same checkout for analysis and inspect any proposed release for private information.

```sh
python3 burst-sites/regional_summary.py "$inventory" "$out" --quorum 4 > "$out/summary-q4.json"
```

Review `scores.comparisons.pace` for the change from the earlier learned policy and `scores.comparisons.pulse` for the comparison with a fixed 700 ms lead. Recall counts alerts issued before the first receipt among pairs with exactly one timely payment. Averages weight the four runs equally per day and days equally overall. The report includes descriptive paired intervals, daily differences, and slices by traffic profile, ledger setting and controller. An empty event cell makes the corresponding daily recall undefined and is flagged separately. The same three hosts recur, controller slices contain only four days, and network conditions can persist across days. This exploratory protocol supplies no confirmatory significance claim. Report the optional quorum separately.

## Offline tests

Run the following with the [controller Python dependencies](../crossover/requirements.txt). Tests use synthetic records and dispatch times. They never start Core, connect to a host or read machine identities.

```sh
python3 burst-sites/test_adapter.py
```
