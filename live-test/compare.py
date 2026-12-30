"""Exploratory paired changes in the ranking advantage on identical pairs.

The interactions were chosen after seeing the live results. They do not
replace the primary comparison. Rebuild the other files first, if needed.
"""
import argparse
import csv
import json
from statistics import mean
from analyze import TABLES, SEEDS, CELLS, contrast


def estimate():
    with (TABLES/"limits.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 4 * len(SEEDS)
    assert {(int(r["seed"]),r["mode"],r["arm"]) for r in rows} == {
        (s,m,a) for s in SEEDS for m,a in CELLS}
    main = json.loads((TABLES/"summary.json").read_text())
    assert not main["no_event_runs"]
    def diff(s, name):
        return mean(float(r["boost_"+name])-float(r["grid_"+name])
                    for r in rows if int(r["seed"])==s)
    stats = {}
    for name in ("retro", "cap10_fit10", "cap100_fit10", "cap10_fit100", "cap100_fit100"):
        stats[name] = {s: diff(s, name) for s in SEEDS}
    for test, other in (("cap10_fit10","retro"), ("cap100_fit100","cap10_fit10"),
                        ("cap100_fit10","cap10_fit10"), ("cap100_fit100","cap100_fit10")):
        stats[test+"_minus_"+other] = {s: stats[test][s]-stats[other][s] for s in SEEDS}
    out = {k:contrast(vals) for k,vals in stats.items()}
    for key, expected in (("cap10_fit10",main["groups"]["all"]["comparisons"]["grid"]),
                          ("cap100_fit100",main["groups"]["all"]["secondary_comparison"])):
        assert all(abs(x-y) < 1e-10 for x,y in zip(out[key]["deltas"], expected["deltas"],strict=True))
    return out


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write",action="store_true")
    output = TABLES/"paired.json"
    result = estimate()
    contents = (json.dumps(result, indent=2,allow_nan=False)+"\n").encode()
    if cli.parse_args().write:
        output.write_bytes(contents)
    else:
        assert output.read_bytes()==contents
    for key,res in result.items():
        print(key,round(res["mean"],3),res["ci"],res["wins"],res["losses"])
