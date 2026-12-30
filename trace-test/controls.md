# Descriptive replays with matched timing

These additional comparisons were designed while the workers were running, before viewing any measured outcomes. They cannot change the planned tests. Both use recorded ticks, prefix lengths and snapshot times. They cannot measure the effect on CPU load of changing a running implementation.

## Replace the risk estimate only

Repeat the learned policy with the fitted risk for every pair replaced by the historical development prevalence 13,107/176,400. Preserve the same service-rate function, expiry multiplier, calibrated lead, one-second window and tie rule. Preserve ties before any visible receipt. Contrast early recall with the full policy. This diagnostic isolates variation in estimated risk more directly than changing the form of the expiry penalty at the same time. Keep it distinct from the online constant-rate control, which retains the fitted risk.

## Decide at dispatch or service

Replay the earlier [burst allocator](../burst-test/burst.py) on the actual dispatch streams. Use its original projected peaks, warm-up, ten-credit carry and 10% quota. Enqueue its requests in order and pop the oldest ready request at each actual service tick. Keep stale work. A late start, an unused slot or an unserved request earns zero. Check that each stream requests its full quota. Retain the effective times of all measured slots, even the last one. No pair can be served twice. This comparison changes the queue discipline, model and eligibility rule. A gain cannot be attributed to the model alone.

Report mean recall and paired differences by service regime for both replays with pointwise 95% intervals. Do not include either in the set of online policies.
