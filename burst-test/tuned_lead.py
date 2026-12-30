"""Exploratory sensitivity to a fixed lead tuned on two older surge series.

Run without arguments to reproduce selection without opening any new tables.
Add --replay to compare the selected lead on all three prospective streams.
"""
import argparse
import json
import math
import statistics as st
from pathlib import Path

from analyze_results import SEEDS, SURGES, RATES, cells, check, critical, read_groups
from burst import inputs
from online import GUARD, spend

HERE = Path(__file__).resolve().parent
LEADS = tuple(range(500, 901, 10))
ORIGINAL = 700


def streams(folder, seed, historical):
    attempts = read_groups(folder, "attempts.csv")
    choices = read_groups(folder, "decisions.jsonl")
    network = {}
    for row in map(json.loads, (folder / "network.jsonl").read_text().splitlines()):
        key = (row["seed"], row["mode"], row["arm"])
        check(key not in network, "Duplicate frame record")
        network[key] = row["frames"]
    modes = (("surge", "A"), ("surge", "C")) if historical else cells(seed)
    for mode, arm in modes:
        key = seed, mode, arm
        rate = 180 if historical else RATES[mode]
        a = sorted(attempts[key], key=lambda t: int(t["index"]))
        decisions = choices[key]
        check(len(a) == 30 * rate and len(decisions) == 10 * rate, f"Incomplete {key}")
        cap = 1000 if arm == "A" else 900
        sent = [float(t["sent"]) for t in a]
        rows = []
        for i, c in enumerate(decisions, 1):
            j = c["index"]
            check(j == 10*rate + 2*i - 1 and sent[j] == c["sent"], f"Bad index {key}")
            now = sent[j]
            prior = [(t, size) for t, ready, size in network[key]
                     if ready <= now and sent[0] <= t < now - GUARD and size]
            check((prior[-1][0] if prior else 0.) == c["visible"]
                  and sum(size for _, size in prior) == c["completed"], f"Bad prefix {key}")
            if prior:
                d, _, _, _, pair_rate = inputs(sent[:j+1], prior, cap)
            else:
                d, pair_rate = math.inf, 40.
            first = min(float(t["observed"]) for t in a[j-1:j+1])
            event = int(a[j]["hit"] != a[j-1]["hit"])
            rows.append((d, pair_rate, event, int(event and c["end"] < first), c))
        yield mode, rows


def fixed(rows, lead, verify=False):
    """The only change from pulse is the offset of its reference peak."""
    offset = (lead - ORIGINAL)/1000
    hits = balance = paid = 0
    for i, (d, rate, _, target, recorded) in enumerate(rows, 1):
        b = balance + int(i % 10 == 0)
        request = b > 0 and -.55*b/rate <= d + offset < .45
        use, balance = spend(i, len(rows), balance, 10, request)
        if verify:
            check(lead == ORIGINAL and use == recorded["alerts"]["pulse"]
                  and float(request) == recorded["scores"]["pulse"]
                  and balance == recorded["credits"]["pulse"],
                  f"Pulse mismatch {recorded['seed']} {recorded['mode']} pair {i}")
        paid += int(use)
        hits += target * use
    check(balance == 0 and paid == len(rows)//10, "Review quota changed")
    return hits


def select():
    recall = {lead: [] for lead in LEADS}
    for series, start in (("live-test", 6100), ("pacing-test", 7100)):
        for seed in range(start, start + 12):
            folder = HERE.parent / series / "tables" / str(seed)
            for _, rows in streams(folder, seed, True):
                positives = sum(r[2] for r in rows)
                check(positives > 0, "Undefined historical recall")
                for lead in LEADS:
                    recall[lead].append(100 * fixed(rows, lead) / positives)
    check(all(len(r) == 48 for r in recall.values()), "Missing historical runs")
    averages = {lead: st.mean(vals) for lead, vals in recall.items()}
    lead = max(LEADS, key=lambda t: (averages[t], -t))
    return dict(selected_ms=lead, historical_runs=48, historical_recall_pct=averages)


def describe(samples):
    names = ("burst", "pulse", "tuned")
    means = {name: st.mean(row[name] for row in samples) for name in names}
    result = {"jobs": len(samples), "recall_pct": means}
    differences = {}
    for lhs, rhs in (("burst", "tuned"), ("tuned", "pulse"), ("burst", "pulse")):
        values = [r[lhs] - r[rhs] for r in samples]
        mean = st.mean(values)
        half = critical(len(values)) * st.stdev(values) / math.sqrt(len(values))
        differences[f"{lhs}_minus_{rhs}"] = dict(mean=mean, descriptive_95=[mean-half, mean+half])
    result["difference_pp"] = differences
    return result


def replay(lead):
    data = {mode: [] for mode in RATES}
    shocks = []
    verified = 0
    for seed in SEEDS:
        for mode, rows in streams(HERE / "tables" / str(seed), seed, False):
            positives = sum(r[2] for r in rows)
            check(positives > 0, f"Undefined recall {seed} {mode}")
            hits = dict(burst=sum(target * c["alerts"]["burst"] for _, _, _, target, c in rows),
                        pulse=fixed(rows, ORIGINAL, verify=True), tuned=fixed(rows, lead))
            data[mode].append({name: 100*h/positives for name, h in hits.items()})
            verified += len(rows)
        shocks.append({name: st.mean(data[m][-1][name] for m in SURGES)
                       for name in ("burst", "pulse", "tuned")})
    check(verified == len(SEEDS) * sum(RATES.values()) * 10, "Incomplete pulse audit")
    return dict(verified_pulse_decisions=verified, surge_mean=describe(shocks),
                profiles={m: describe(r) for m, r in data.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="Also open the new trial tables")
    opts = parser.parse_args()
    result = select()
    if opts.replay:
        result["exploratory"] = replay(result["selected_ms"])
    print(json.dumps(result, indent=2))
