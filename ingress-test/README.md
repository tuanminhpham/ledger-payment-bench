# Payment pairs through distinct entry validators

[Interactive comparison](https://tuanminhpham.github.io/ledger-payment-bench/#ingress) · [Findings](FINDINGS.md) · [Attempt records](tables/attempts.csv.zip) · [Per-run summaries](tables/summary.csv) · [Forecast errors](tables/forecast.csv)

This experiment tests whether changing the ledger target has a different effect when the two paths have different or identical **assigned** delay traces. Each path connects to a separate validator. We crossed two cadence settings with two delay conditions in four fresh schedule blocks.

| Configuration | Target | Classic operations per ledger | Nominal operations/s |
| --- | ---: | ---: | ---: |
| A | 5.0 s | 1,000 | 200 |
| C | 4.5 s | 900 | 200 |

- In **contrast** mode one path receives four irregular bursts and the other a shuffled sequence with the same delay histogram.
- In **identical** mode both relays use the same burst trace. The exported label `shuffle` still identifies the second group of payments for consistency. The actual timing of writes can differ on the two FIFO connections.
- Each of the four schedules (3500–3503) sends 5,700 payments in 30 seconds on each of four fresh private networks. Within a schedule, all four runs use the same planned slots and phase. Each path leads exactly half of the 2,850 successive pairs. The role of the bursty path rotates between submitters.
- Each seven-node network contains four validators, two submitters and a separate observer. Submission nodes 4 and 5 connect through relays to validators 0 and 1 respectively. We check peer identity before and after sending. Each observer has a separate decoder process. All four networks in a schedule share a host.

## What to compare

The [design](design.txt) specifies the interaction as the primary diagnostic. Compute C minus A in the share of pairs split across ledgers, once per delay condition. Subtract the identical-delay change from the contrasting-delay change **within each schedule**. Each schedule receives equal weight. The 95% t interval uses the four differences, with three degrees of freedom. A negative interaction means a larger reduction, or a smaller increase, with contrasting delays.

We also report the share of pairs with exactly one payment observed within five seconds and both clock origins. The signed gap counts the path that entered the later ledger. The one-slot offset analysis retains opposite-path pairs only and reports the reduced denominator. These outcomes are distinct. Two late payments in the same ledger still count as a tie.

The [common-entry experiment](../rate-test/README.md) used different schedules and three concurrent networks. Comparing the two studies cannot separate routing from changes in schedules or machine load. Matching nominal capacity still changes batch size. We tested a local timing override, synthetic funds and isolated loopback connections. These trials do not measure Mainnet performance.

## Reproduce offline

Use a complete checkout with Python 3.12. The analysis needs only the standard library.

```sh
python3 ingress-test/reproduce.py
python3 ingress-test/forecast.py
python3 tools/build_ingress.py
```

The first command checks the [frozen inputs](frozen.txt), [release checksums](SHA256SUMS), schedule, cap, metadata audit summaries and all measured outcomes. The second regenerates and compares a [secondary offline check](forecast-plan.txt) that uses only earlier A/C runs to calibrate four simple forecasts. This plan was written during startup of the new series before examining its measured outcomes. The third command checks all 45,600 payment pairs and builds the browser data.

The first 12 seconds of each run supply history. We estimate the share of pairs with exactly one timely payment in the last 12 seconds. The code verifies that the intervening time covers each history payment's five-second deadline. The previous runs set the arm-specific mean target or mean residual. The held-out data do not tune the estimates. This calculation uses archived confirmation times. It does not establish how fast a live decoder could make those outcomes available.

[Run diagnostics](tables/runs.csv) include the observed ledger cadence, dispatch lag and relay timing. [XDR checks](tables/verified.jsonl) reconcile the successful transactions and operations with the raw observer stream. The export omits raw ledger frames, peer identities, logs, node files and credentials. Verifying the raw frames again requires a fresh experiment. A preliminary startup stopped before any measured payment because empty peer lists could be returned as null. We corrected the parser and restarted the entire first block with the same plan. No measured runs were discarded.

## Run new private networks

Use the isolated Linux setup and Stellar Core 30.0.0 build in the [environment notes](../crossover/README.md#optional-fresh-experiment). Work from the repository root and keep the live directory private. Repeating the run generates fresh keys, hashes and timings.

```sh
mkdir -p ingress-test/live/ingress-test ingress-test/live/rate-test
cp -R crossover ingress-test/live/crossover
cp rate-test/schedule.py ingress-test/live/rate-test/
cp ingress-test/*.py ingress-test/launch.sh ingress-test/design.txt ingress-test/frozen.txt ingress-test/live/ingress-test/
cd ingress-test/live/ingress-test
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r ../crossover/requirements.txt
bash launch.sh
python3 collect.py
python3 verify_xdr.py trials/*_*_? > tables/verified.jsonl
python3 reproduce.py --write
python3 reproduce.py
```

The forecast check above uses the released training records. A fresh check would require a corresponding training archive and a fresh analysis of timing separation.
