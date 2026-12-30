"""Online shadow policies. Use the unchanged pacing-test models with nearest nominal rate."""
import json
from pathlib import Path

INPUTS = {"pace": "boost", "pacegrid": "grid", "pacephase": "phase"}
PACED = ("pace", "rule", "pacegrid", "pacephase", "slope")
FILE = Path(__file__).with_name("pacing.json")


def margin(values, model):
    z = model["base"]
    for tree in model["trees"]:
        j = 0
        while len(node := tree[j]) > 1:
            j = node[2] if values[node[0]] <= node[1] else node[3]
        z += node[0]
    return z


class Pacers:
    def __init__(self, cap, rate, total):
        self.total = total
        self.models = json.loads(FILE.read_bytes())
        # 140 is exactly between the historical rates. Resolve ties downwards.
        rate = min((100, 180), key=lambda known: abs(known - rate))
        self.controls = {k: self.models[k][f"{cap}/{rate}"] for k in ("rule", "slope")}

    def step(self, i, x, scores, credits):
        """Return 0/1 requests. The caller enforces expiry, final drain and quota."""
        add = int(i % 10 == 0)
        # This comparator sees the same frozen boosted score and its own balance.
        out = {k: float(scores["boost"] >= cut + slope * (5 - credits[k] - add))
               for k, (cut, slope) in self.controls.items()}
        for name, col in INPUTS.items():
            balance = credits[name] + add
            values = tuple(x[:5]) + (scores[col], balance, i % 10, min(self.total - i, 100))
            out[name] = float(balance > 0 and margin(values, self.models[name]) >= 0.)
        return out
