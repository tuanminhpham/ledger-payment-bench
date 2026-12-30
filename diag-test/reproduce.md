# Reproducing the gateway experiment

## Audit the published records

Use Python 3.12 with assertions enabled. Run from the repository root in a fresh virtual environment. This path needs neither Core nor KVM.

```bash
cd diag-test
python3 -m pip install numpy==2.3.5 scipy==1.17.0 scikit-learn==1.8.0
sha256sum -c acquisition.txt
sha256sum -c locked.txt
python3 -m unittest -q test_field test_selector
python3 fit.py
python3 check8.py --json
```

The fit reads only jobs 9500–9511 and checks the saved model. The independent checker reconstructs the seven selectors' decisions and 32-byte records at 6,400 ticks, then recomputes job-level contrasts and budget checks. The continuous one-byte screen has a different access rule and sits outside this check. For fresh CPU readings run `python3 budget.py /tmp/diag-timing` on Linux with a new output path. Expect machine-dependent timings.

## Collect fresh Core measurements

The [workflow](../.github/workflows/diagnosis.yml) is the executable recipe. On a fork with Actions enabled, dispatch **Observe private gateway delays and ledger receipts** for evaluation seeds 9600–9631. For one trial or the development cohort, set the workflow's `matrix.seed` to `[9500]` or the list 9500–9511 on a separate branch and dispatch that branch. Use a fresh runner per seed.

* Use Ubuntu 24.04 x86-64, accessible `/dev/kvm` (nested virtualization on a VM), and sudo for an isolated network namespace, bridge and TAP devices. The workflow installs QEMU and builds two RAM guests with one vCPU and 1,536 MiB each. Ubuntu supplies the current kernel and QEMU. Record their versions for comparisons.
* The workflow checks SHA-256 digests for Stellar Core 30.0.0-3642.0e49751aa and LLVM 20.1.8 runtime packages. It uses Python 3.12, stellar-sdk 17.1.0 and requests 2.34.2. Keep the setup, guest launch and privilege drop together. [campaign.sh](campaign.sh) requires that environment.
* Each job runs two fresh 30-second streams on protocol 30. Download `diag-records-<seed>` within 14 days. Keep its `measurements.json` and `verified.jsonl` together under a separate `tables/<seed>/` tree. New timings will differ from the frozen inputs.

## What the checks establish

Export requires KVM, distinct OS boots, cross-guest peer observations, traffic, and seven-node ledger agreement before and after the run. The runner [decodes raw observer XDR](../transfer-test/verify_xdr.py) and checks ledger continuity, payment envelopes, sources, fees and results. [Export](export.py) checks the schedule, gateway spans, ticks and receipt counts. Published summaries cannot repeat the raw XDR audit. Keep raw logs and disposable node state private.

Both guests share one host with the submitters and observer. The gateway and observer use the parent's monotonic clock. [Replay](design.md) measures selection and early localization of deliberately inserted gateway holds. It cannot establish a live alerting benefit, identify an internal Core fault or isolate the effect of removing a hold on a specific payment.
