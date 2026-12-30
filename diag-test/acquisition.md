# Gateway delay localization on private Core networks

Collect real gateway and observer times separately from the later decision replay. Each job places four validators on two KVM guests, with three votes required. Two submitters and the observer use the same parent VM. The guests share the physical machine. Use the transaction source, envelope, fee, ledger chain, successful result and path checks from the preceding experiment.

## Intervention

Both transfers enter two asynchronous gateway stages, admission and forwarding, before Core submission. Each has a nominal two-millisecond dwell at each stage. Draw the target leg uniformly before each pair, independently of the transaction order. With probability 1/2 leave both legs unchanged (sham). Otherwise choose admission or forwarding uniformly and add 350, 850 or 1,600 milliseconds with equal probability at that stage on the designated leg. The driver records entry, stage boundary, actual start of HTTP submission and acknowledgement, including overshoot. It continues handling other arrivals while an extra dwell is scheduled. HTTP submission itself is synchronous. Timing and competition for block space can spill across pairs.

Start each payment's five-second deadline at its gateway entry. A successful frame reaching the observer in that interval is timely. Score a target only when the leg with an injected delay is late and its peer is timely. Independently verify both outcomes against XDR. Require a snapshot strictly before either receipt identifying both the delayed leg and its stage. Record all other disagreements, sham accusations, abstentions and erroneous stage or leg calls. A stage hold can be identified on a late payment without proving that removing it alone would have made the payment timely. The observed randomized contrast is separate from localization.

## Splits and clocks

Development jobs 9500–9511 precede evaluation jobs 9600–9631. Each job runs two fresh 30 s streams. Crest averages 180 payments/s and Ramp 160. Vary order, path assignment, target A or C, and rate by seed. Testing introduces different rate blocks with higher peaks. Exclude the first ten seconds by planned index. Give a worker 100 opportunities on the actual monotonic clock per stream. One stream uses 5/s and the other alternates 2 and 8/s. Jitter cannot be reclaimed. Collect timestamps independently of any selector. All policies will be tested by causal replay on identical slots. The operational claim is about replay under this contract.

Keep the full measurement infrastructure independent of the policy comparison. After validating all development runs, freeze the model, test, CPU and storage rules before collecting evaluation results. Replace only failed or incomplete jobs on the identical seed. Report all equipment failures. No replacement based on observed performance. No production payments or public ledger traffic.
