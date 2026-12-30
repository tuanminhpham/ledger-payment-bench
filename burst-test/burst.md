# Predicting when to open a review window

An old observer frame can shift a forecast of the next close. A second problem arises when the alert budget fills before the most informative part of a burst. We separate three choices. How should the gateway estimate the clock, where should it place the peak of risk, and how early should it begin spending?

## Observable inputs

At the second dispatch of each pair, filter the decoded observer frames using the shared 100 ms age guard. Keep only nonempty payment frames received since traffic began. Let T be the configured interval. For m visible frames at times t₁ through tₘ, the nominal reference is

    F = min over j of { tⱼ + (m − j + 1) × T }.

The minimum projects each frame to the same nominal next close and favors earlier projections when some receipts lag. This is a forecast of a timing reference. The system does not observe the future close or the actual nomination cutoff. Sustained drift, empty intervening frames or a change in ledger cadence can make this forecast unreliable. Without any qualifying frame, the four new policies make no voluntary request.

Use seconds throughout. Define d = current dispatch time − F + 0.70. Offset and bounds were chosen in development. Define p as outstanding payment count divided by ledger capacity, minus 0.7, clipped to ±0.2. Outstanding count is the number sent so far minus the sum of visible frame counts. Define r as the number of payments dispatched in the last 200 ms, divided by 40, minus 0.8, clipped to ±0.4. This limits the extrapolation of the timing model. The allocator separately uses the estimated rate of pairs, λ, equal to the same 200 ms count divided by 0.4 and clipped to 40–140 pairs/s.

## The learned component

Fit an L2-regularized logistic model on the local interval |d| < 0.45. The binary label indicates that exactly one member of the pair met its own five-second deadline. With v = (1, p, r), the log odds are

    v · a + d (v · b) + c d².

The fitted c is negative, so the predicted risk peaks at d = −(v · b)/(2c). Only three numbers from the fit are needed to calculate the distance to the predicted peak. For the live model the signed residual in seconds is

    e = d + 0.03064903 + 0.11298677 p − 0.04570229 r.

The fit used 25,190 local pairs out of 134,400 historical decisions across 96 runs. The peak estimate is used for scheduling. The model does not claim calibrated probabilities outside the local interval. Cases outside this interval remain in every evaluation denominator.

## Allocation and matched controls

For a positive balance B after this pair's earning, request a review when −0.55 B/λ ≤ e < 0.45. Roughly half of the available balance can be spent as the forecast peak approaches. A faster recent stream shortens the window before the peak in wall-clock time. The shared contract enforces forced spending and the final review quota independently of requests.

| Name | Change from the new policy |
|---|---|
| burst | Full clock, fitted peak and adaptive opening |
| recent | Use only the latest frame plus T as the reference |
| timing | Open 80 ms before the fitted peak regardless of rate or balance |
| pulse | Use the same allocation and multi-frame clock, with e = d and no learned peak correction |

The pulse rule is deliberately competitive. Its fixed 700 ms lead was informed by historical data. A difference from the previous learned policy alone cannot identify a benefit from fitting the peak.

## Rebuilding the model

Use Python 3.12 and the [offline dependencies](../transfer-test/requirements.txt). Run the following in this directory.

```sh
python3 fit_burst.py
```

The command checks the complete portable model against a refit. It also refits on the 48 [earlier runs](../live-test/tables/) and replays on the next 48 [historical runs](../pacing-test/tables/). The table shows the mean percentage of target pairs selected per run in that exercise, averaged equally across ledger settings. Both sets informed method selection, including comparisons with boosted regression, alternative timing features, widths and peak offsets. These numbers are development checks. Only new schedules can evaluate transfer.

| Historical traffic | burst | recent | timing | pulse | prior pace |
|---|---:|---:|---:|---:|---:|
| Steady | 44.16 | 40.11 | 44.92 | 44.59 | 39.32 |
| Surge | 23.49 | 21.42 | 23.14 | 23.04 | 19.55 |

This development replay checks selected pairs without timing a fresh decision. In the prospective test every policy must finish before the first receipt to earn a hit. See the [evaluation design](design.md).
