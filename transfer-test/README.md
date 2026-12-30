# Predicting deadline risk after a workload change

[Interactive comparison](https://tuanminhpham.github.io/ledger-payment-bench/#transfer) · [Results](FINDINGS.md) · [Payment records](tables/attempts.csv.zip) · [Forecast scores](tables/scores.csv) · [Independent alert check](../alert-test/)

What does a gateway know at the second dispatch of two successive payments? The model predicts whether **exactly one payment** will be observed within five seconds of its own dispatch. We also record whether payments land in different ledgers and whether both payments miss their deadlines. These events have different meanings. Timing stops at complete receipt of the observer's ledger frame. All payments use disposable assets on private Stellar Core networks.

The transfer archive uses ZIP with LZMA compression. The reproduction scripts read it directly with Python’s standard zipfile and lzma modules.

## Three data sets

| Purpose | Settings | Schedules | Runs | Payments | Pairs scored after warm-up |
| --- | --- | ---: | ---: | ---: | ---: |
| Fit and development | Historical A/C at 190/s | 8 | 24 | 136,800 | 45,600 |
| Local evaluation | Four concurrent networks per block | 8 | 32 | 134,400 | 44,800 |
| Hosted evaluation | One fresh virtual machine per schedule | 4 | 16 | 67,200 | 22,400 |

Training uses A and C from [matched rates](../rate-test/) and [separate entries](../ingress-test/). Those payments are already in the earlier archives. Only the last two rows contribute to this [test archive](tables/attempts.csv.zip). The [later alert experiment](../alert-test/) uses its own schedules and a separate archive.

- Each run uses four validators, two submitters and an observer on one machine. The two submitters have separate entry validators. We checked the authenticated entry routes before and after measurement. Node clocks never cross machine boundaries within a run.
- A and C allow 1,000 classic operations per 5.0 seconds and 900 per 4.5 seconds respectively. This holds nominal operation rate constant while changing batch size. Both arms use Protocol 30 and the local close-time override.
- Steady traffic uses 100 payments/s. Surge traffic reorders 120/s and 240/s within each two-second block. The paths have the same histogram of 10, 55 and 180 ms assigned delays, grouped or shuffled in 100 ms bins. FIFO buffering can change realized delays. The same planned slots and first-send assignment are used across arms, with balanced send order. Each schedule draws its own initial phase.
- The [initial hosted workflow](https://github.com/tuanminhpham/ledger-payment-bench/actions/runs/52668586693) used standard Ubuntu 24.04 jobs. A and C ran concurrently within each profile, steady first. This differs from local concurrency. Machine provisioning, seeds and concurrency changed together. Do not interpret the difference between environments as a causal hardware effect or as communication between sites.

## What was fixed and when

The local [design](design.md) and [source hashes](frozen.txt) predate the measurement series. The [model and comparison rule](model-plan.md) were frozen during the first local run before inspecting its outcomes. The [public snapshot](https://github.com/tuanminhpham/ledger-payment-bench/tree/2213243c7ec8f3484c9dc2b178a2ab2a00d63ff7/transfer-test) preceded the four hosted jobs. This sequence is documented to distinguish a local freeze from public registration.

The [aggregate comparison](aggregate-plan.md) was fixed during collection before examining results. It preserves the earlier task of predicting a 12-second rate. A better per-pair ranking does not establish better aggregate prediction. The second [public snapshot](https://github.com/tuanminhpham/ledger-payment-bench/tree/a19b8253c11b5b99cea4e26719082f7c095d2545/alert-test) records the separate ranking test selected after the initial four hosted results.

## Reproduce the analysis

Use a clean checkout, Python 3.12 and assertions enabled. The first two commands below need only the Python standard library.

```sh
python3 transfer-test/reproduce.py
python3 transfer-test/context.py
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r transfer-test/requirements.txt
python3 transfer-test/predict.py --check-training
python3 transfer-test/predict.py
python3 transfer-test/aggregate.py
python3 alert-test/verify.py
python3 alert-test/evaluate.py
python3 tools/build_transfer.py
```

Each scoring script accepts `--write` to regenerate its output. Checksum verification uses the released file bytes. Numeric reproducibility checks compare saved outputs in the pinned environment. Platform differences in floating-point operations can affect final digits.

[Run diagnostics](tables/runs.csv) include actual close cadence, dispatch lag, relay statistics and assignment. The standard-library check regenerates the [paired comparisons](tables/results.json), validates schedules and compares successful payments and deadlines against [XDR audit counts](tables/verified.jsonl). [Hosted artifact digests](tables/hosts.json) describe the original download archives. We joined columns by name because the two relay labels can appear in different orders. We did not include raw node state, raw XDR, secrets or logs. Independent raw XDR verification requires running a fresh network.

## Public ledger context

The [public sample](tables/context.csv) includes 1,200 ledger headers in six windows of 200 ledgers. We stepped back 3,200 ledger numbers at a time from 66,261,767. We used separate within-window differences, never an interval across a gap. All six snapshots fall on 29–30 December 2026 UTC. This is a systematic sample over part of one day. It was collected after the experimental loads were chosen.

The optional command below reads only the [Horizon ledgers endpoint](https://horizon.stellar.org/ledgers). It checks XDR header hashes and links, protocol, millisecond close times and the header limit. The transaction-set operation count comes from Horizon. A count of executed or included operations cannot identify offered load, client timing or a payment pair. Public sample records are excluded from training and from private payment totals.

```sh
python3 -m pip install -r crossover/requirements.txt
python3 transfer-test/context.py --fetch
```

## Repeating the private networks

Use a disposable clone, keep trial directories local, and install the [Core 30.0.0 build](../crossover/README.md#optional-fresh-experiment) and the live dependencies in `crossover/requirements.txt`. The [original workflow](https://github.com/tuanminhpham/ledger-payment-bench/blob/2213243c7ec8f3484c9dc2b178a2ab2a00d63ff7/.github/workflows/transfer.yml) pins Ubuntu packages and confines the network to loopback. For a local block use the following in a clean scratch copy of the repository.

```sh
cd transfer-test
bash launch.sh 4600 both
python3 collect.py
python3 verify_xdr.py trials/*_*_? > tables/verified.jsonl
```

The collector replaces the data tables in that scratch copy. It exports complete four-run schedules only. For the local series repeat with seeds 4600 through 4607 before collecting. In each hosted job run the corresponding seed (5100 through 5103) twice, first with `steady` and then `surge` instead of `both`. Timing and hashes differ on every launch.
