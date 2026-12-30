"""Extract only measurements from the private local run directories."""

from collections import defaultdict, Counter
from pathlib import Path
import json, csv, math, sys, itertools, statistics as st


def pct(a, p):
    return sorted(a)[math.ceil(p * len(a)) - 1]


def lines(p):
    return [json.loads(z) for z in p.read_text().splitlines()]


def save(name, rows):
    with open(name, "w", newline="") as out:
        w = csv.DictWriter(out, list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def audit(path):
    cfg = json.loads((path / "settings.json").read_text())
    sent = lines(path / "sent.jsonl")
    ledgers = lines(path / "ledgers.jsonl")
    end = json.loads((path / "end.json").read_text())
    t0 = cfg["start"]
    t1 = t0 + cfg["duration"]
    assert all(r[1] == 30 and r[3] == "Synced!" for r in end["state"]), end
    assert [r["seq"] for r in ledgers] == list(
        range(ledgers[0]["seq"], ledgers[-1]["seq"] + 1)
    )
    assert (
        len(sent) == cfg["duration"] * cfg["rate"] == len(set(r["hash"] for r in sent))
    )
    assert [r["index"] for r in sent] == list(range(len(sent)))
    assert sorted(cfg["traces"]["0"]) == sorted(cfg["traces"]["1"])
    assert (cfg["traces"]["0"] == cfg["traces"]["1"]) == (cfg["mode"] == "identical")
    assert ledgers[-1]["t"] > sent[-1]["sent"] + 5
    li = [z for z in ledgers if z["seq"] >= cfg["ref"]["seq"]]
    assert all(
        z["protocol"] == 30 and z["max_ops"] == cfg["cap"] and z["close_ms"] for z in li
    )
    assert all(x["t"] < y["t"] for x, y in zip(li, li[1:]))
    included = {h: (z["seq"], z["t"], v) for z in li for h, v in z["txs"].items()}
    assert len(included) == sum(len(z["txs"]) for z in li)
    assert set(included) <= set(x["hash"] for x in sent)
    id = dict(rate=cfg["rate"], seed=cfg["seed"], ms=cfg["target"])
    rows = []
    for r in sent:
        num, t, code = included.get(r["hash"], ("", "", ""))
        lat = t - r["sent"] if code == 0 else ""
        if code == 0:
            assert lat > 0
        rows.append(
            dict(
                **id,
                path=r["path"],
                node=r["node"],
                index=r["index"],
                txhash=r["hash"],
                planned=t0 + r["scheduled"],
                sent=r["sent"],
                status=r["status"]["status"],
                ledger=num,
                observed=t,
                result=code,
                latency=lat,
                hit=int(code == 0 and lat <= 5),
            )
        )
    periods = [
        y["close_ms"] - x["close_ms"] for x, y in zip(li, li[1:]) if t0 <= y["t"] < t1
    ]
    monitor = [y["t"] - x["t"] for x, y in zip(li, li[1:]) if t0 <= y["t"] < t1]
    diag = dict(
        **id,
        attempts=len(sent),
        pending=sum(z["status"] == "PENDING" for z in rows),
        included=len(included),
        success=sum(z["result"] == 0 for z in rows),
        periods=len(periods),
        close_median_ms=st.median(periods),
        close_min_ms=min(periods),
        close_max_ms=max(periods),
        obs_median_ms=st.median(monitor) * 1000,
        obs_max_ms=max(monitor) * 1000,
        p99_dispatch_lag_ms=1000 * pct([z["sent"] - z["planned"] for z in rows], 0.99),
        max_dispatch_lag_ms=1000 * max(z["sent"] - z["planned"] for z in rows),
        last_send=sent[-1]["sent"] - t0,
    )
    trace = lines(path / "relay.jsonl")
    for i in [0, 1]:
        # The long-lived TCP session carries the full trial. Other connections are occasional peer handshake attempts.
        byconn = defaultdict(list)
        for node, direction, k, t, delay, w, nb, conn in trace:
            if node == i and t0 <= t < t1:
                assert (
                    delay == cfg["traces"][str(i)][k]
                    and abs(int((t - t0) * 10) - k) == 0
                )
                byconn[conn].append((t, w, nb))
        stream = max(byconn.values(), key=len)
        assert (
            len(stream) > 100 and stream[0][0] - t0 < 1.5 and t1 - stream[-1][0] < 1.5
        ), (id, i, len(stream))
        tag = "burst" if i == cfg["burst"] else "shuffle"
        diag[tag + "_relay_writes"] = len(stream)
        diag[tag + "_write_delay_mean_ms"] = 1000 * st.mean(
            w - t for t, w, nb in stream
        )
        diag[tag + "_max_idle_s"] = max(y[0] - x[0] for x, y in zip(stream, stream[1:]))
        assert diag[tag + "_max_idle_s"] < 2.5
    return (
        rows,
        diag,
        (
            cfg["traces"],
            cfg["phase"],
            [(x["scheduled"], x["path"], x["node"]) for x in sent],
        ),
    )


from schedule import schedule, CELLS, SEEDS
import io, zipfile


def collect():
    out = Path("tables")
    out.mkdir(exist_ok=True)
    reports = []
    attempts = []
    for seed in SEEDS:
        if not all(
            (Path("trials") / f"{seed}_{arm}" / "end.json").exists() for arm in CELLS
        ):
            continue
        b, s, slots, times, phase = schedule(seed)
        for arm, (ms, cap) in CELLS.items():
            path = Path("trials") / f"{seed}_{arm}"
            cfg = json.loads((path / "settings.json").read_text())
            assert (
                cfg["seed"],
                cfg["arm"],
                cfg["cap"],
                cfg["target"],
                cfg["phase"],
            ) == (seed, arm, cap, ms, phase)
            assert cfg["burst"] == seed % 2
            assert cfg["traces"][str(seed % 2)] == b
            assert cfg["traces"][str(1 - seed % 2)] == s
            raw, summary, (_, _, planned) = audit(path)
            for j, (x, (t, p, k)) in enumerate(zip(raw, planned, strict=True)):
                assert t == times[j] and k == slots[j] + 4
                assert (p == "burst") == (slots[j] == seed % 2)
                x.update(arm=arm, cap=cap, mode=cfg["mode"])
                attempts.append(x)
            summary.update(arm=arm, cap=cap, mode=cfg["mode"], phase=phase)
            reports.append(summary)
    if not reports:
        raise SystemExit("No complete triplet")
    save(out / "runs.csv", reports)
    data = io.StringIO(newline="")
    writer = csv.DictWriter(data, fieldnames=attempts[0].keys())
    writer.writeheader()
    writer.writerows(attempts)
    with zipfile.ZipFile(out / "attempts.csv.zip", "w") as z:
        z.writestr(
            zipfile.ZipInfo("attempts.csv"),
            data.getvalue(),
            compress_type=zipfile.ZIP_DEFLATED,
            compresslevel=5,
        )
    print(len(attempts), "attempts in", len(reports), "runs")


if __name__ == "__main__":
    collect()
