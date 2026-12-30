# Do payment pairs stay together at equal nominal capacity?

[Interactive comparison](https://tuanminhpham.github.io/ledger-payment-bench/#capacity) · [Findings](FINDINGS.md) · [Per-payment CSV archive](tables/attempts.csv.zip) · [Per-run results](tables/summary.csv)

A single-operation payment consumes one classic operation. A cap of 1,000 operations every five seconds gives 200 operations/s. Shortening the target to 4.5 seconds at that cap raises the limit to 222.2 operations/s. Reducing the cap to 900 restores the original nominal rate. Observed throughput may differ.

| Arm | Ledger target | Classic cap | Nominal operations/s | Offered load |
| --- | ---: | ---: | ---: | ---: |
| A | 5.0 s | 1,000 | 200 | 95% |
| B | 4.5 s | 1,000 | 222.2 | 85.5% |
| C | 4.5 s | 900 | 200 | 95% |

## Run the offline checks

Use Python 3.12 with its standard library from a checkout of the whole repository. The commands below start in the repository root.

```sh
python3 rate-test/reproduce.py
python3 tools/build_capacity.py
```

The first command checks the two file manifests, matches scheduled slots, counts and outcomes, recomputes the summaries and checks the recorded XDR audits. The second rebuilds the interactive data and the [paired deadline table](tables/deadlines.csv) from this test and the earlier [crossover](../crossover/). Every row of the deadline table counts split pairs, pairs in which just one payment met the five-second deadline, and their overlap.

## How the test worked

Before running the triplets, we recorded the [design](design.txt) and [checksums of the run scripts](frozen.txt). The split outcome was chosen after analyzing the earlier crossover. Four fresh schedules (2400–2403) each ran the three configurations concurrently on one machine. We rotated the start slots. Each run used a separate seven-node Stellar Core 30.0.0 network, a local timing override, two submission nodes connected through FIFO relays to a common validator and a separate metadata decoder process. All traffic and accounts were synthetic.

In 30 seconds each configuration received 5,700 planned payments from distinct accounts. Every adjacent pair had one send per path. Each path sent first in a randomly selected half of the pairs. Both paths received the same 60 high-delay and 240 low-delay bins (120 and 20 ms respectively, per direction). The first grouped high bins into four unequal bursts. The second shuffled the bins. The 10-second tail kept delay active while the network processed the last payments. Queuing and scheduling affected realized times. See [the schedule generator](schedule.py).

For a pair to split, the two successful payments must enter different ledgers. We divide by all pairs. For the signed gap we subtract the share where the shuffled path entered later from the share where the bursty path entered later. We report incomplete pairs separately. The sensitivity analysis starts at index one and keeps only opposite-path neighbors. This changes its denominator. The five-second deadline runs from actual dispatch to receipt of the successful ledger frame. We separately report timing from planned dispatch.

Each contrast averages four within-schedule differences. The descriptive t interval has three degrees of freedom. The primary contrast C minus A changes cadence and batch size at equal nominal throughput. B minus A changes cadence at the original cap. B minus C changes the cap at 4.5 seconds. Their arithmetic relationship does not identify a unique mechanism. The shared host and short runs preclude a public-network inference.

## Data and verification limits

- [Runs](tables/runs.csv) contains cap, interval, dispatch lag and relay diagnostics. [Results](tables/results.json) contains pooled rates, differences and uncertainty intervals. All times in the attempt table are seconds from a monotonic host clock.
- [Audits](tables/verified.jsonl) summarizes independent reads of the observer’s raw ledger metadata. The audit checks protocol and cap, ledger links, transaction hashes, operation results, accounts and amounts. The release excludes raw metadata, local keys, host configurations, peer identities and logs. Raw XDR checks require a fresh run.
- The implementation reuses [the crossover utilities](../crossover/) for account setup, networking, relays and reading ledger frames. The specific core build, package hash, dependencies and non-release build warning are documented there.

## Fresh private run

On isolated Linux with the same Core binary on PATH, run from the repository root. Keep the live directory private. It contains local credentials. This does not touch production networks.

```sh
mkdir -p rate-test/live/rate-test
cp -R crossover rate-test/live/crossover
cp rate-test/*.py rate-test/launch.sh rate-test/design.txt rate-test/frozen.txt rate-test/live/rate-test/
cd rate-test/live/rate-test
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r ../crossover/requirements.txt
bash launch.sh
python3 collect.py
python3 verify_xdr.py trials/*_? > tables/verified.jsonl
python3 reproduce.py --write
python3 reproduce.py
```

Fresh timing, account keys, transaction hashes and estimates will vary.
