# Three-site payment timing protocol

This directory is an executable protocol. It contains **no measurements from physical sites**. A successful loopback test checks the integration only. The [guest experiments](../pacing-test/) ran in a different environment.

## What would a regional run establish?

Use three independently documented bare-metal hosts in three distinct geographic regions. One controller runs validators 2 and 3, submitters 4 and 5, observer 6 and all shadow policies. Each other site runs one entry validator, 0 or 1. The two submission paths go to different remote validators. All four validators connect directly to one another over a private routed network. All seven Core processes must agree on the sequence and hash before and after traffic.

The primary **4-of-4** configuration requires all three sites. It sacrifices fault tolerance. The optional 3-of-4 configuration reproduces the vote threshold of the guest experiments and can proceed without one remote site. Keep these analyses separate. The 4-of-4 result by itself cannot isolate the effect of geographic distance because the quorum rule and placement also changed. Synthetic gateway delay traces run on top of the actual network. The observer connects to validator 0. These measurements represent the controller's view of confirmation.

## Before deployment

Use only pre-authorized hosts and a private test network. Every machine must have the following.

1. A non-root account, synchronized UTC clocks, systemd, iproute2, a working OpenSSH server, Python 3.12 and a checkout at `~/ledger-payment-bench` with the same commit. Install the [Python requirements](../crossover/requirements.txt) for the controller role. Install the pinned Ubuntu 24.04 x86-64 Stellar Core 30.0.0 binary from the [distributed workflow](../.github/workflows/live.yml) and its runtime libraries. Both a non-interactive SSH login and a local process must find `stellar-core` on PATH. The binary SHA-256 is checked in [worker.py](worker.py).
2. Three distinct private IPv4 addresses. Restrict SSH to the authorized controllers. Restrict overlay TCP ports 28020 and 28021 to the other two private test addresses. Allow loopback traffic. Deny external access to the other Core ports, including 28000–28006, 28022–28026 and 28034–28035. Restrict egress to the test peers and management services. Do this on **all** hosts before launching any processes. The program does not install firewall rules. Leave the ports free. No public testnet, user wallets or real assets are involved.
3. SSH host keys verified via an independent inventory and already pinned on all controllers. Use ordinary non-interactive authorization with no forwarded agent, no forwarding rules and no untrusted proxy commands. Remote workers run over SSH standard input and output. Core administration binds to loopback. Temporary remote validator state is deleted on normal exit, control EOF or the worker timeout.
4. Independent operator evidence identifying the physical asset and its geographic location, such as a provider bare-metal assignment or signed site inventory. Verify the three assets and locations manually. Store each host's own record privately at `~/.config/ledger-payment-bench/asset-evidence.pdf`. Record its SHA-256 and the SHA-256 of the machine ID without its trailing newline. An operator must bind those digests to the verified SSH host key and asset. The script also checks distinct boot IDs, virtualization indicators, OS-reported NTP status, interface address, worker code and binary hashes. These checks can detect mistakes. They cannot prove geographic placement or bare-metal tenancy.

For the two inventory digests, run locally on **each** machine and keep the output private.

```sh
tr -d '\n' </etc/machine-id | sha256sum
sha256sum "$HOME/.config/ledger-payment-bench/asset-evidence.pdf"
```

Create an identical private JSON inventory outside the repository on the three machines. The placeholders below deliberately fail validation. Change the flags only after the reviews above.

```json
{
  "day0_utc": "2030-01-01",
  "isolation_verified": false,
  "assets_verified": false,
  "hosts": [
    {"region":"region-a", "address":"10.0.4.2", "ssh_user":"bench", "machine":"<digest A>", "evidence":"<PDF digest A>"},
    {"region":"region-b", "address":"10.0.4.3", "ssh_user":"bench", "machine":"<digest B>", "evidence":"<PDF digest B>"},
    {"region":"region-c", "address":"10.0.4.4", "ssh_user":"bench", "machine":"<digest C>", "evidence":"<PDF digest C>"}
  ]
}
```

Before the campaign, use each authorized host as the controller in turn. Replace 0 below with that machine's inventory index, 0, 1 or 2. This checks SSH, inventory commitments, software identity and the clock uncertainty bound. It does not start Core. Confirm the overlay firewall separately.

```sh
python3 sites/hosts.py --preflight "$HOME/private-sites.json" --controller 0
```

## Schedule and operation

Lock the inventory order, the first UTC date and the optional sensitivity arm before collecting data. Use twelve consecutive UTC dates, one seed per day, 8100–8111. The controller rotates every day. Each controller receives four blocks spanning all three UTC windows. The two entry sites exchange roles after six days. Within each controller, each remote receives the burst trace twice. A balanced Latin square places each of the four workload conditions in each position once per controller. Each block uses a single two-hour window. Keep the four runs sequential and start each in a fresh process. Complete the primary block first, then optionally repeat it at 3-of-4 during that same window. This fixed order makes quorum differences descriptive.

From the repository root, print the schedule, substituting the locked first date.

```sh
python3 sites/hosts.py 2030-01-01
```

On the indicated controller only, during its assigned window, set the scheduled seed and run the four conditions. The example uses the first date. Set restrictive file permissions and choose a private output directory outside any checkout.

```sh
set -eu
umask 077
seed=8100
inventory="$HOME/private-sites.json"
out="$HOME/private-measurements"
for position in 0 1 2 3; do
  python3 sites/run_sites.py "$inventory" "$out" "$seed" "$position" --quorum 4
done
```

Each trial starts fresh databases, waits for Protocol 30 and the expected cap, funds distinct disposable accounts and runs the [frozen policies](../pacing-test/design.md). The client uses a single monotonic clock for dispatch, decisions and observer receipts. An SSH clock exchange checks gross skew before starting. Its round trip includes software overhead and does not measure validator propagation. Interface counters also include management traffic.

The controller verifies each trial using an independent XDR decoder, the two relay logs and a chronological replay of the scores, alert quotas and decisions. Store failed runs separately with a reason. Retry only a documented startup or instrumentation failure on the same seed and position within its window. Do not replace a valid unfavorable outcome. If the client loses a payment or the protocol cannot complete, publish the failure count separately and withhold a complete-case success claim.

**Never publish the raw trial directories.** They include disposable keys, configs, private addresses, host identifiers and operational logs. For aggregation, securely collect only `site-private.json` and `audited.json` from each completed directory with their `q4/trials/SEED_MODE_ARM/` relative paths. Keep these copies private too. On the analysis host, use the following command.

```sh
python3 sites/summarize.py "$inventory" "$out" --quorum 4 > "$out/regional-summary.json"
```

The summary checks the roster, source consistency, network records, site-day order, timing and completion. Review the report before any release. Retain the private evidence for independent verification.

## Decision rule

Use recall for detecting pairs in which exactly one transfer meets its five-second deadline. Only alerts strictly before the first receipt count as true detections. The review budget is exactly 10% with at most ten accrued credits. Average the four runs per site-day. Compare the learned spending policy with the fixed tree threshold, two tuned spending rules, phase and phase-by-load. Require nonempty event sets in every trial and a positive lower bound of all five paired 95% t intervals over the twelve blocks. Also require positive mean differences in each load, each cadence and each controller stratum. Four observations per controller give a directional check only. Reusing the same hosts over twelve dates can leave temporal dependence. Report individual block differences and sign tests. A positive pilot still needs independent replication on new sites.

## Integration checks

The first command runs offline placement checks. The remaining commands require the pinned Core executable, controller dependencies and an isolated test host. They replace SSH with local pipes and mock host identity and interface counters. The full check starts seven real Core processes on one host, issues 3,000 synthetic payments and replays 1,000 live decisions. It creates no regional evidence.

```sh
python3 sites/test_sites.py
python3 sites/check_loopback.py --payments --quorum 4
python3 sites/check_loopback.py --payments --quorum 3
```

[Local integration checks](loopback_checks.json) record two one-host runs. Each used a distinct process for each of seven nodes, one 30-second steady workload, the 5.0 s target and the frozen spending policies. We excluded these payments from all reported experiments and estimates.
