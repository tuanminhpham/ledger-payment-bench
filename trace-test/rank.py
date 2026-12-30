"""Causal per-pair scores for service-time selection. Runtime uses the standard library."""
from bisect import bisect_left
from pathlib import Path
import json

MODEL = Path(__file__).with_name("weights.json")


class History:
    def __init__(self, cap):
        if cap not in (900, 1000):
            raise ValueError("unknown ledger configuration")
        self.cap = cap
        self.sent = []

    def add(self, first, second, frames):
        if not first < second or (self.sent and self.sent[-1] >= first):
            raise ValueError("non-increasing dispatch times")
        if any(t >= second - .100 or r > second for t, r, _ in frames):
            raise ValueError("unavailable frame")
        self.sent.extend((first, second))
        if not frames:
            return None
        target = self.cap / 200
        latest = frames[-1][0]
        nominal = min(t + (len(frames) - k) * target for k, (t, _, _) in enumerate(frames))
        lead = nominal - second
        pressure = (len(self.sent) - sum(n for _, _, n in frames)) / self.cap
        fast = len(self.sent) - bisect_left(self.sent, second - .2)
        slow = len(self.sent) - bisect_left(self.sent, second - 1.)
        return (lead, latest + target - second, self.cap, pressure, fast, slow,
                second - first)


def probability(row, model):
    """Logistic tree ensemble. Each tree is a nested [variable, cut, low, high]."""
    from math import exp
    z = model["offset"]
    for node in model["trees"]:
        while isinstance(node, list):
            node = node[2] if row[node[0]] <= node[1] else node[3]
        z += node
    return 1 / (1 + exp(-z))


class Rank:
    def __init__(self, cap, leads=None):
        self.history = History(cap)
        self.model = json.loads(MODEL.read_bytes())
        self.fixed = (self.model["leads"] if leads is None else leads)[str(cap)]

    def add(self, first_sent, second_sent, frames):
        """The return value is an opaque handle until the worker requests scores."""
        row = self.history.add(first_sent, second_sent, frames)
        if row is None:
            return dict(learned=-999., fixed=-999., pulse=-999., _lead=None)
        lead = row[0]
        return dict(learned=probability(row, self.model), fixed=-abs(lead - self.fixed),
                    pulse=-abs(lead - .730), _lead=lead)

    @staticmethod
    def at(scores, age, rate=5):
        """Rescore at service. Discounts are soft because projections can run early."""
        if age < 0 or rate <= 0:
            raise ValueError("invalid service arguments")
        fixed = scores["fixed"]
        pulse = scores["pulse"]
        if scores["_lead"] is None:
            return dict.fromkeys(("learned", "fixed", "pulse", "static", "expiry"), -999.)
        probability_now = scores["learned"]
        slack = scores["_lead"] - age
        # Allow 5 ms of jitter. Taper from full to 10% confidence over 120 ms.
        survival = .1 + .9 * min(1., max(0., 1 + (slack + .005) / .120))
        # A large gap to the next opportunity reduces the timing regularizer.
        weight = .80 * min(1., (rate / 5) ** .5)
        prior = weight * fixed
        return dict(learned=probability_now * survival + prior,
                    fixed=fixed, pulse=pulse, static=probability_now + .80 * fixed,
                    expiry=fixed - (1 - survival))
