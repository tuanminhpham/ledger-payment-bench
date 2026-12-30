# Reproduce the ledger timing pilot

How often does a payment succeed within **five seconds of dispatch**? The clock starts immediately before submission. It stops when the observer receives a complete ledger frame, before decoding. A payment counts only if its hash matches a successful result. All attempts enter the denominator. A pending acknowledgement alone is insufficient. The measurement excludes wallet notification time.

## Rebuild the results offline

From the repository root, use Python 3.12. No packages or running nodes are needed.

```sh
cd pilot
python3 reproduce.py
```

The script checks nine files against [SHA256SUMS](SHA256SUMS), recomputes elapsed times and deadline flags, checks 106,200 distinct transaction hashes across 20 runs, and reconciles run and path counts with [verified.jsonl](verified.jsonl). It rebuilds four tables and compares them byte for byte. Use `python3 reproduce.py --keep replay` to save the rebuilt tables in a new directory.

| Main data | Separate decoder | Contents |
| --- | --- | --- |
| [Payments](payments.csv.zip) | [Payments](diagnostic_payments.csv.zip) | One CSV per archive. Each attempt includes a transaction hash, path, times in monotonic seconds, ledger, result and deadline flag. The `node` column marks a submission slot (4 or 5). |
| [Metrics](metrics.csv) | [Metrics](diagnostic_metrics.csv) | Per-seed and pooled results. `percent` uses the five-second deadline. `from_planned_pct` starts at scheduled dispatch. |
| [Pairs](paired.csv) | [Pairs](diagnostic_paired.csv) | Gain in percentage points at 4.5 seconds relative to 5.0 seconds. The gap is burst gain minus shuffled gain. |
| [Runs](runs.csv) | [Runs](diagnostic_runs.csv) | Counts, ledger cadence, observer intervals, dispatch lags and relay diagnostics. |

The export excludes peer lists, addresses, node identities, configurations, raw logs and binary ledger records. The replay checks dispatch lag and counts from individual payments. Ledger cadence, relay diagnostics and the original XDR audit are preserved as summaries only. Rechecking those measurements from raw records requires a new experiment.

## Trial design

| Cohort | Payments/s | Schedule seeds | Runs | Attempts |
| --- | ---: | --- | ---: | ---: |
| Light | 10 | 1300–1303 | 8 | 3,600 |
| High | 190 | 1300–1303 | 8 | 68,400 |
| Separate decoder | 190 | 1300–1301 | 4 | 34,200 |

Each seed pairs two concurrent private networks with matched 45-second schedules and ledger targets of 5,000 and 4,500 ms. Each network had four validators, two submitters and one observer. Each payment used one classic operation. The cap was 1,000 operations per ledger. Light runs rotated 200 sources. High runs used 8,550 distinct sources.

One path applied 120 ms of delay per direction for 18 consecutive 100 ms bins every 90 bins and 20 ms otherwise. The other shuffled the same bins. The nine-second cycle could align with the shorter target. Processes shared one host and some pairs overlapped. Payments sharing a ledger are dependent. Compare separate-decoder trials only with their matching high-load seeds. These trials cannot establish a public-network effect.

## Run a fresh experiment

The recorded build was [Stellar Core 30.0.0](https://github.com/stellar/stellar-core/tree/0e49751aa9ddf892302cca02cea7f3f5d97df9f1), Protocol 30. The [Ubuntu noble package](https://apt.stellar.org/pool/noble/s/st/stellar-core_30.0.0-3642.0e49751aa.noble_amd64.deb) had SHA-256 `2c1eb74aa1dcf1c4799feeb91cfaf3eb50667232308910165e6b7f8ddff19c30`. The CLI displayed a non-release version warning. Nodes used the local `ARTIFICIALLY_SET_CLOSE_TIME_FOR_TESTING` setting and automatic consensus. No public network settings changed.

Use an isolated Linux x86-64 environment with `stellar-core` on the path. From `pilot/`, keep the entire `live/` directory private because it contains temporary keys.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r requirements.txt
mkdir live
cp *.py *.sh live/
cd live
bash run.sh
bash high.sh
bash separate.sh
python3 analyze.py
```

The scripts run pairs sequentially. Fresh trials generate new keys, hashes and timings. To audit the new local XDR records, run this from `live/`.

```sh
python3 verify_xdr.py runs/*_4500 runs/*_5000 heavy/*_4500 heavy/*_5000 isolated/*_4500 isolated/*_5000
```
