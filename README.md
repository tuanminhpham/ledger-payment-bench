# Do Faster Ledgers Mean Faster Payments?

[Explore the interactive demo](https://tuanminhpham.github.io/ledger-payment-bench/) · [Pilot data and methods](pilot/README.md) · [Reproduce the results](#reproduce-the-results)

**More payments met a five-second deadline in all eight paired trials** when the ledger target dropped from 5.0 to 4.5 seconds. ANET Lab measured 72,000 synthetic payments on local, seven-node Stellar Core networks. In the demo, move the deadline from one to eight seconds and compare individual trials.

## How many payments arrived on time?

The clock starts at actual dispatch and stops when the observer receives the ledger containing a successful result. Every attempt counts. All 72,000 payments eventually succeeded. The measurement excludes wallet notifications.

| Offered load | 5.0 s target | 4.5 s target | Gain in percentage points |
| --- | ---: | ---: | ---: |
| 10 payments/s | 1,507 / 1,800 (83.72%) | 1,650 / 1,800 (91.67%) | +7.94 |
| 190 payments/s | 26,798 / 34,200 (78.36%) | 30,851 / 34,200 (90.21%) | +11.85 |

Gains use unrounded [rates](pilot/metrics.csv). At 190 payments/s, the pooled gain was +10.99 points on the bursty path and +12.71 points on the path with the same delays shuffled. The shuffled path gained more in [all four high-load pairs](pilot/paired.csv). At 10 payments/s, the ordering varied across pairs.

Two additional [diagnostic pairs](pilot/diagnostic_paired.csv) ran the decoder in a separate process at 190 payments/s. Their 34,200 attempts yielded a gain of 12.39 points and are excluded from the table.

Each load had four matched 45-second trials on one host. Payments in the same ledger share timing, and the nine-second delay cycle could align with the 4.5-second target. These observations cannot isolate the effect of delay ordering or predict public-network performance.

## Reproduce the results

From the repository root, run the offline check with Python 3.12. It uses only the standard library.

```sh
python3 pilot/reproduce.py
```

The check verifies nine files, reconciles 106,200 payment records across 20 runs and rebuilds four tables byte for byte. See the [pilot guide](pilot/README.md) for the data fields, audit limits and instructions for running fresh trials.

## Run the demo locally

[Rebuild the deadline curves](tools/build_demo_data.py) from the two payment archives and serve the static site.

```sh
python3 tools/build_demo_data.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
