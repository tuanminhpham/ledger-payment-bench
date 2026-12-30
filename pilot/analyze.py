"""Rebuild paired results from submitted hashes and live observer receipt times. Python 3.10+, no dependencies."""
from collections import defaultdict
from pathlib import Path
import json, csv, math, sys, statistics as st


def pct(a, p):
    return sorted(a)[math.ceil(p * len(a)) - 1]


def lines(p):
    return [json.loads(z) for z in p.read_text().splitlines()]


def save(name, rows):
    with open(name, 'w', newline='') as out:
        w = csv.DictWriter(out, list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def stats(rr):
    lat = [z['latency'] for z in rr if z['latency'] != '']
    hits = sum((z['hit'] for z in rr))
    return dict(
        n=len(rr),
        success=len(lat),
        hits=hits,
        from_planned_pct=100 * sum((z['result'] == 0 and z['observed'] - z['planned'] <= 5 for z in rr)) / len(rr),
        percent=100 * hits / len(rr),
        median_s=st.median(lat),
        p95_s=pct(lat, 0.95),
        min_s=min(lat),
        max_s=max(lat),
        pct_4950=100 * sum((x <= 4.95 for x in lat)) / len(rr),
        pct_5050=100 * sum((x <= 5.05 for x in lat)) / len(rr),
        pct_4000=100 * sum((x <= 4 for x in lat)) / len(rr),
        pct_6000=100 * sum((x <= 6 for x in lat)) / len(rr),
    )


def audit(path):
    cfg = json.loads((path / 'settings.json').read_text())
    sent = lines(path / 'sent.jsonl')
    ledgers = lines(path / 'ledgers.jsonl')
    end = json.loads((path / 'end.json').read_text())
    t0 = cfg['start']
    t1 = t0 + cfg['duration']
    assert all((r[1] == 30 and r[3] == 'Synced!' for r in end['state'])), end
    assert [r['seq'] for r in ledgers] == list(range(ledgers[0]['seq'], ledgers[-1]['seq'] + 1))
    assert len(sent) == cfg['duration'] * cfg['rate'] == len(set((r['hash'] for r in sent)))
    assert [r['index'] for r in sent] == list(range(len(sent)))
    assert sorted(cfg['traces']['0']) == sorted(cfg['traces']['1'])
    assert cfg['traces']['0'] != cfg['traces']['1']
    assert ledgers[-1]['t'] > sent[-1]['sent'] + 5
    li = [z for z in ledgers if z['seq'] >= cfg['ref']['seq']]
    assert all((z['protocol'] == 30 and z['max_ops'] == 1000 and z['close_ms'] for z in li))
    assert all((x['t'] < y['t'] for x, y in zip(li, li[1:])))
    included = {h: (z['seq'], z['t'], v) for z in li for h, v in z['txs'].items()}
    assert len(included) == sum((len(z['txs']) for z in li))
    assert set(included) <= set((x['hash'] for x in sent))
    id = dict(rate=cfg['rate'], seed=cfg['seed'], ms=cfg['target'])
    rows = []
    for r in sent:
        num, t, code = included.get(r['hash'], ('', '', ''))
        lat = t - r['sent'] if code == 0 else ''
        if code == 0:
            assert lat > 0
        rows.append(dict(
            **id,
            path=r['path'],
            node=r['node'],
            index=r['index'],
            txhash=r['hash'],
            planned=t0 + r['scheduled'],
            sent=r['sent'],
            status=r['status']['status'],
            ledger=num,
            observed=t,
            result=code,
            latency=lat,
            hit=int(code == 0 and lat <= 5),
        ))
    periods = [y['close_ms'] - x['close_ms'] for x, y in zip(li, li[1:]) if t0 <= y['t'] < t1]
    monitor = [y['t'] - x['t'] for x, y in zip(li, li[1:]) if t0 <= y['t'] < t1]
    diag = dict(
        **id,
        attempts=len(sent),
        pending=sum((z['status'] == 'PENDING' for z in rows)),
        included=len(included),
        success=sum((z['result'] == 0 for z in rows)),
        periods=len(periods),
        close_median_ms=st.median(periods),
        close_min_ms=min(periods),
        close_max_ms=max(periods),
        obs_median_ms=st.median(monitor) * 1000,
        obs_max_ms=max(monitor) * 1000,
        p99_dispatch_lag_ms=1000 * pct([z['sent'] - z['planned'] for z in rows], 0.99),
        max_dispatch_lag_ms=1000 * max((z['sent'] - z['planned'] for z in rows)),
        last_send=sent[-1]['sent'] - t0,
    )
    trace = lines(path / 'relay.jsonl')
    for i in [0, 1]:
        # A single long-lived TCP connection carries the trial. Other entries can
        # be brief connection attempts or secondary peer handshakes.
        byconn = defaultdict(list)
        for node, direction, k, t, delay, w, nb, conn in trace:
            if node == i and t0 <= t < t1:
                assert delay == cfg['traces'][str(i)][k] and abs(int((t - t0) * 10) - k) == 0
                byconn[conn].append((t, w, nb))
        stream = max(byconn.values(), key=len)
        assert len(stream) > 100 and stream[0][0] - t0 < 1.5 and (t1 - stream[-1][0] < 1.5), (id, i, len(stream))
        tag = 'burst' if i == cfg['burst'] else 'shuffle'
        diag[tag + '_relay_writes'] = len(stream)
        diag[tag + '_write_delay_mean_ms'] = 1000 * st.mean((w - t for t, w, nb in stream))
        diag[tag + '_max_idle_s'] = max((y[0] - x[0] for x, y in zip(stream, stream[1:])))
        assert diag[tag + '_max_idle_s'] < 2.5
    return (rows, diag, (cfg['traces'], cfg['phase'], [(x['scheduled'], x['path'], x['node']) for x in sent]))


def analyze(root, partial=False, diagnostic=False):
    rows = []
    dgs = []
    by = defaultdict(dict)
    for group in ['isolated'] if diagnostic else ['runs', 'heavy']:
        for path in sorted((root / group).glob('*_*')):
            if not (path / 'end.json').exists():
                continue
            rr, dg, schedule = audit(path)
            rows.extend(rr)
            dgs.append(dg)
            by[dg['rate'], dg['seed']][dg['ms']] = schedule
    if not partial:
        assert (len(by), len(dgs)) == ((2, 4) if diagnostic else (8, 16))
    for val in by.values():
        if len(val) == 2:
            assert val[4500] == val[5000]
    assert len(set((x['txhash'] for x in rows))) == len(rows)
    scores = []
    pairs = []
    for rate in sorted(set((r['rate'] for r in rows))):
        for seed in ['all'] + sorted(set((r['seed'] for r in rows if r['rate'] == rate))):
            sub = [r for r in rows if r['rate'] == rate and (seed == 'all' or r['seed'] == seed)]
            gains = {}
            for path in ['both', 'burst', 'shuffle']:
                sub2 = [x for x in sub if path == 'both' or x['path'] == path]
                res = {}
                for ms in [5000, 4500]:
                    sub3 = [r for r in sub2 if r['ms'] == ms]
                    if not sub3:
                        continue
                    x = stats(sub3)
                    res[ms] = x
                    scores.append(dict(rate=rate, seed=seed, path=path, ms=ms, **x))
                if len(res) == 2:
                    gains[path] = res[4500]['percent'] - res[5000]['percent']
                    if seed == 'all':
                        print(rate, seed, path, [(ms, v['n'], v['success'], v['hits'], round(v['percent'], 3), round(v['median_s'], 3), round(v['p95_s'], 3)) for ms, v in res.items()])
            if len(gains) == 3:
                p = dict(rate=rate, seed=seed, **gains, gap=gains['burst'] - gains['shuffle'])
                pairs.append(p)
                print('gain pp', rate, seed, *[round(p[k], 3) for k in ('both', 'burst', 'shuffle', 'gap')])
    if not partial:
        for name, arr in [('payments', rows), ('runs', dgs), ('metrics', scores), ('paired', pairs)]:
            save(root / (('diagnostic_' if diagnostic else '') + name + '.csv'), arr)
    return (rows, dgs, scores, pairs)


if __name__ == '__main__':
    for diag in [False, True]:
        print('Separate decoder' if diag else 'Main pilot')
        analyze(Path(__file__).parent, '--partial' in sys.argv, diag)
