"""Ex post feasible recall ceilings. See limits.md for scope and assumptions."""
import argparse
import csv
import io
import itertools
import json
import statistics as st

from analyze import TABLES, SEEDS, ARMS, RATES, CELLS, read_groups, contrast
from online import MODEL, spend


def best(events, cap, every=10):
    """Maximize correct alerts over paths ending at zero outstanding credits."""
    assert len(events) % every == 0 and cap > 0
    states = {0: 0}
    for i, value in enumerate(events, 1):
        nxt = {}
        for prior, total in states.items():
            b = prior + int(i % every == 0)
            if b > cap:
                continue
            nxt[b] = max(nxt.get(b, -1), total)
            if b:
                nxt[b-1] = max(nxt.get(b-1, -1), total + int(value))
        states = nxt
    return states[0]


def test():
    # Enumerate every event pattern and every schedule of three reviews in six slots.
    for cap in (1, 2, 3):
        for y in itertools.product([0, 1], repeat=6):
            opt = -1
            for chosen in itertools.combinations(range(6), 3):
                b = 0
                for i in range(6):
                    b += (i+1) % 2 == 0
                    if b > cap or (b == 0 and i in chosen):
                        break
                    b -= i in chosen
                else:
                    assert b == 0
                    opt = max(opt, sum(y[j] for j in chosen))
            assert best(y, cap, every=2) == opt
    assert best([1]*9 + [0], 10) == 0


def retro(y, scores):
    slots = len(y) // 10
    threshold = sorted(scores, reverse=True)[slots-1]
    above = [i for i, z in enumerate(scores) if z > threshold]
    tied = [i for i, z in enumerate(scores) if z == threshold]
    return (sum(y[i] for i in above) +
            (slots - len(above)) * sum(y[i] for i in tied) / len(tied))


def cell(key, attempts, decisions, thresholds):
    seed, mode, arm = key
    seq = sorted(attempts, key=lambda p: int(p["index"]))[10 * RATES[mode]:]
    y = [int(a["hit"] != b["hit"]) for a, b in zip(seq[::2], seq[1::2], strict=True)]
    n = len(y)
    events = sum(y)
    assert n == len(decisions) and n % 10 == 0
    ceiling = {c: best(y, c) for c in (10,100)}
    free = min(events, n // 10)
    assert 0 <= ceiling[10] <= ceiling[100] <= free
    hits = dict(upper10=ceiling[10], upper100=ceiling[100], free=free)
    for model in ("boost", "grid"):
        scores = [d["scores"][model] for d in decisions]
        hits[model+"_retro"] = retro(y, scores)
        for cap in (10, 100):
            for fit in (10, 100):
                method = model + ("100" if fit == 100 else "")
                cut = thresholds[str(ARMS[arm][1])][method]
                tp = slots = b = 0
                for i, (score, event, d) in enumerate(zip(scores,y,decisions, strict=True), 1):
                    flag, b = spend(i, n, b, cap, score >= cut)
                    if fit == cap:
                        assert d["alerts"][method] == flag and d["credits"][method] == b
                    slots += flag
                    tp += flag * event
                assert slots == n // 10 and b == 0 and tp <= ceiling[cap]
                hits[f"{model}_cap{cap}_fit{fit}"] = tp
    row = dict(seed=seed, mode=mode, arm=arm, events=events, slots=n//10)
    for k,v in hits.items():
        row[k+"_hits"] = v
        row[k] = 100 * v / events if events else None
    return row


def rebuild():
    test()
    cut = json.loads(MODEL.read_bytes())["thresholds"]
    rows = []
    for seed in SEEDS:
        folder = TABLES / str(seed)
        raw = read_groups(folder, "attempts.csv")
        choices = read_groups(folder, "decisions.jsonl")
        for mode,arm in CELLS:
            key = (seed,mode,arm)
            rows.append(cell(key,raw[key],choices[key],cut))
    keys = [k[:-5] for k in rows[0] if k.endswith("_hits")]
    groups = {}
    for group in ("all", *RATES, *ARMS):
        use = [r for r in rows if group in ("all",r["mode"],r["arm"])]
        valid = [s for s in SEEDS if all(r["events"] for r in use if r["seed"]==s)]
        by_seed = {k: {s:st.mean(r[k] for r in use if r["seed"]==s) for s in valid} for k in keys}
        pairs = [("upper100","upper10"),("free","upper100")]
        for name in ("grid","boost"):
            small, large = name+"_cap10_fit10", name+"_cap100_fit100"
            pairs.extend([("upper10",small),("upper100",large),(name+"_retro","upper10"),
                          (name+"_retro",small),(name+"_cap100_fit10",small),
                          (large,name+"_cap100_fit10"),(large,name+"_cap10_fit100")])
        groups[group] = dict(seeds=valid, recall_pct={k:st.mean(v.values()) if v else None
                                                       for k,v in by_seed.items()},
            differences={a+"_minus_"+b: contrast({s:by_seed[a][s]-by_seed[b][s] for s in valid})
                         for a,b in pairs},
            above_bound={m:sum(r[m+"_retro_hits"] > r["upper10_hits"]+1e-9 for r in use)
                         for m in ("grid","boost")})
    return rows, groups


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks must be enabled.")
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    args=cli.parse_args()
    rows, summary = rebuild()
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=list(rows[0]),lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    for path, content in [("limits.csv",buf.getvalue()),
                          ("limits.json",json.dumps(summary, allow_nan=False, indent=2)+"\n")]:
        dest = TABLES / path
        if args.write:
            dest.write_bytes(content.encode())
        else:
            assert dest.read_bytes() == content.encode()
    print(summary["all"]["recall_pct"])
