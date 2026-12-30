"""Stream fixed comparators and model scores using Python's standard library."""
import json
from bisect import bisect_left, bisect_right
from math import cos, sin, pi, exp
from pathlib import Path
from time import monotonic

from pacing import Pacers, PACED

from burst import BURST, Burst

METHODS = ("grid", "phase", "logit", "boost", "clock") + PACED + tuple(BURST)
LIMITS = dict.fromkeys(METHODS, 10)
GUARD = .100
MODEL = Path(__file__).with_name("model.json")


def features(sent, cap, last, completed):
    """Order and units match the earlier 15-column offline comparator."""
    n = len(sent)
    now = sent[-1]
    interval = cap / 200
    age = now - last
    phase = age / interval
    pressure = (n - completed) / cap
    carried = (bisect_right(sent, last) - completed) / cap
    rate = (n - bisect_left(sent, now - 1)) / 200
    history = n - bisect_left(sent, now - interval)
    theta = 2 * pi * phase
    return (interval, phase, pressure, carried, rate, min(now - sent[-2], .05),
            age, age + 5 - 2 * interval, pressure * cap / max(1, history),
            phase * carried, age - interval, cos(theta), sin(theta),
            cos(2 * theta), sin(2 * theta))


def _sigmoid(z):
    if z < 0:
        e = exp(z)
        return e / (1 + e)
    return 1 / (1 + exp(-z))


def score(x, m):
    phase = 24 * int(x[0] < 5) + min(max(int(20 * x[1]), 0), 23)
    grid = 5 * phase + bisect_right((.75, .9, 1., 1.1), x[2])
    v = [max(a, min(b, z)) for z, a, b in zip(x, m["lo"], m["hi"], strict=True)]
    z = m["intercept"]
    for val, mu, sigma, weight in zip(v, m["means"], m["scales"], m["weights"], strict=True):
        z += ((val - mu) / sigma) * weight
    raw = m["offset"]
    for tree in m["trees"]:
        i = 0
        while len(node := tree[i]) > 1:
            i = node[2] if v[node[0]] <= node[1] else node[3]
        raw += node[0]
    return {"grid": m["grid"][grid], "phase": m["phase"][phase],
            "logit": round(_sigmoid(z), 12), "boost": round(_sigmoid(raw), 12)}


def spend(i, total, previous, limit, high):
    """One credit on every tenth eligible pair, including the final pair.

    Spend when the score qualifies, immediately before a credit would
    overflow, or when every remaining pair must be reviewed to reach 10%.
    The number of planned pairs is known. Future scores are never observed.
    """
    balance = previous + int(i % 10 == 0)
    if not 0 <= balance <= limit:
        raise RuntimeError("credit invariant failed")
    future = total // 10 - i // 10
    remaining = total - i + 1
    if balance + future > remaining:
        raise RuntimeError("remaining budget exceeds remaining pairs")
    full = balance == limit and i % 10 == 9
    forced = balance + future == remaining
    alert = bool(balance and (high or full or forced))
    return alert, balance - int(alert)


class Policy:
    """Create a fresh instance for each measurement, before traffic begins."""
    def __init__(self, cap, rate, duration=30, model=None):
        self.cap = cap
        self.warmup = 10 * rate
        self.total = (duration - 10) * rate // 2
        if cap not in (900, 1000) or not self.total > 0 or (duration - 10) * rate % 20:
            raise ValueError("unknown arm or incomplete review quota")
        self.sent = []
        self.credits = dict.fromkeys(METHODS, 0)
        self.model = model if model is not None else json.loads(MODEL.read_text())
        self.thresholds = self.model["thresholds"][str(cap)].copy()
        self.thresholds.update(dict.fromkeys(PACED + tuple(BURST), .5))
        self.pacers = Pacers(cap, rate, self.total)
        self.burst = Burst(cap, rate, self.total)
        self.frames = []
        self.cursor = 0
        self.visible = 0.
        self.completed = 0

    def observe(self, sent, ledgers):
        """After every dispatch, pass its timestamp and append-only decoded frames.

        No outcome, transaction key or assigned delay enters a score.
        The only payment traffic after setup is the measured send stream.
        """
        begin = monotonic()
        if self.sent and self.sent[-1] >= sent:
            raise ValueError("dispatch times must increase")
        self.sent.append(sent)
        n = len(self.sent)
        if n > self.warmup + 2 * self.total:
            raise ValueError("dispatch after planned end")
        if n <= self.warmup or n % 2:
            return None
        i = (n - self.warmup) // 2
        available = len(ledgers)
        while self.cursor < available:
            frame = ledgers[self.cursor]
            if frame["t"] >= sent - GUARD:
                break
            self.cursor += 1
            if frame["t"] >= self.sent[0] and len(frame["txs"]):
                # Expose aggregate counts and clock stamps only. No transaction data.
                self.frames.append({"t": frame["t"], "ready": frame["ready"],
                                    "txs": range(len(frame["txs"]))})
                self.visible = frame["t"]
                self.completed += len(frame["txs"])
        if self.completed > n:
            raise RuntimeError("observer includes traffic outside the measurement")
        last = self.visible or self.sent[0]
        x = features(self.sent, self.cap, last, self.completed)
        scores = score(x, self.model)
        scores.update(clock=float(i % 10 == 0))
        scores.update(self.pacers.step(i, x, scores, self.credits))
        scores.update(self.burst.step(i, x, scores, self.credits, self.sent,
                                      self.frames, len(self.frames)))
        alerts = {}
        for name in METHODS:
            alerts[name], self.credits[name] = spend(i, self.total, self.credits[name],
                LIMITS[name], scores[name] >= self.thresholds[name])
        return dict(index=n-1, sent=sent, begin=begin, end=monotonic(), frame_t=last,
                    visible=self.visible, completed=self.completed, scores=scores,
                    alerts=alerts, credits=self.credits.copy())
