"""A local quadratic logit peak and online credit allocation, standard library only."""
import json
from bisect import bisect_left
from pathlib import Path

BURST = ("burst", "recent", "timing", "pulse")
FILE = Path(__file__).with_name("burst.json")


def inputs(sent, frames, cap):
    """All times are in seconds. Each frame is a (receipt time, payment count) pair."""
    interval = cap / 200
    now = sent[-1]
    nominal = min(t + (len(frames) - k) * interval for k, (t, _) in enumerate(frames))
    recent = frames[-1][0] + interval
    pressure = (len(sent) - sum(size for _, size in frames)) / cap
    rate = (len(sent) - bisect_left(sent, now - .2)) / 40
    # Bound extrapolation to the support of the two historical load profiles.
    return (now - nominal + .7, now - recent + .7, min(.2, max(-.2, pressure - .7)),
            min(.4, max(-.4, rate - .8)), min(140., max(40., rate * 100)))


def request(features, coefficients, credits, i):
    """Opening time is measured in pairs, closing time in seconds."""
    d, recent, pressure, rate, pairs_per_s = features
    a, b, c = coefficients
    shift = a + b * pressure + c * rate
    residual = dict(burst=d + shift, recent=recent + shift, timing=d + shift, pulse=d)
    out = {}
    for name in BURST:
        balance = credits[name] + int(i % 10 == 0)
        width = .080 if name == "timing" else .55 * balance / pairs_per_s
        out[name] = float(balance > 0 and -width <= residual[name] < .45)
    return out


class Burst:
    """All four policies use the same credit contract enforced by the caller."""
    def __init__(self, cap, rate, total):
        self.cap = cap
        self.coefficients = json.loads(FILE.read_bytes())["shift"]

    def step(self, i, x, scores, credits, sent, ledgers, cursor):
        frames = [(row["t"], len(row["txs"])) for row in ledgers[:cursor]
                  if row["t"] >= sent[0] and row["txs"]]
        if not frames:
            return dict.fromkeys(BURST, 0.)
        return request(inputs(sent, frames, self.cap), self.coefficients, credits, i)
