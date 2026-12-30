"""Supplemental screen replay and independent high-rate audit (standard library).

    python3 screen_check.py --write /tmp/screen-cost.json
    python3 screen_check.py --verify /tmp/screen-cost.json --results results.json

The fresh timings include constructing and decoding the indexed screen. They
do not replace the original cost records. Verification rechecks the recorded
bytes, counts, and timing summaries. It cannot reproduce historical CPU time.
"""
import argparse
from collections import Counter
import gc
import json
import os
from pathlib import Path
import platform
from random import Random
from statistics import mean, median
from struct import Struct
from time import thread_time_ns


TABLES = Path(__file__).resolve().parent / 'tables'
NAMES = ('plan', 'greedy', 'fixed', 'clockplan', 'oldest', 'newest', 'pending', 'flags')
COUNTS = ('selected_targets', 'selected_disagreements', 'early_targets', 'early_disagreements',
          'calls', 'sham_calls', 'false', 'wrong_any', 'wrong', 'correct_hold', 'correct',
          'abstain_targets', 'late_targets', 'peak_hits', 'admission', 'forwarding')
RECORD = Struct('<Id5I')
WIDTH = 3200
LIMIT = 250_000_000


def timed_screen(pairs, warm):
    """One pass through resident histories. Charge decoding from stored bytes."""
    start = thread_time_ns()
    store = bytearray(WIDTH)
    decisions = []
    for i in range(warm, len(pairs)):
        p = pairs[i]
        stamp = p[5] + .250
        us = tuple(int(max(0., min(stamp, p[k+1])-p[k])*1e6) for k in (0, 1, 5, 6))
        store[i-warm] = sum(1 << k for k, u in enumerate(us) if u >= 200_000)
        value = store[i-warm]
        decisions.append((i, value.bit_length() if value and value & (value-1) == 0 else 0))
    return store, decisions, thread_time_ns()-start


def high_rate(seed, mode):
    """Planned second of second entry. All per-second payment counts are even."""
    rng = Random(1913000+seed)
    peak = []
    for _ in range(6):
        if mode == 'crest':
            rates = [340, 240, 140, 100, 80]
            rng.shuffle(rates)
        else:
            base = [50, 100, 190, 300, 160]
            offset = rng.randrange(5)
            rates = [base[(offset+i) % 5] for i in range(5)]
        for rate in rates:
            peak.extend([rate >= 240] * (rate//2))
    assert sum(peak[len(peak)//3:]) == (1160 if mode == 'crest' else 600)
    return peak


def outcomes(r):
    seed, mode, pairs = r['seed'], r['mode'], r['pairs']
    high = high_rate(seed, mode)
    assert len(high) == len(pairs)
    hist = Counter(p[k] for p in pairs for k in (4, 9))
    receipts = {}
    last = r['start']
    for number, (stamp, ready, n) in zip(sorted(hist), r['frames'], strict=True):
        assert n == hist[number] and last < stamp <= ready
        receipts[number] = last = stamp
    rng = Random(3718000+2*seed+int(mode == 'ramp'))
    truth = {}
    for i, p in enumerate(pairs):
        side = rng.randrange(2)
        gate = max(0, rng.randrange(4)-1)
        delay = (.35, .85, 1.6)[rng.randrange(3)]
        location = 2*side+gate if gate else 0
        if location:
            k = (0, 1, 5, 6)[location-1]
            assert p[k+1] >= p[k]+(.002+delay)
        if i < len(pairs)//3:
            continue
        a, b = receipts[p[4]], receipts[p[9]]
        late = (a > p[0]+5., b > p[5]+5.)
        different = late[0] != late[1]
        target = bool(gate and different and late[side])
        truth[i] = (min(a, b), location, different, target, high[i])
    return truth


def evidence(p, stamp):
    us = []
    for k in (0, 1, 5, 6):
        end = p[k+1] if p[k+1] < stamp else stamp
        us.append(int((end-p[k])*1_000_000) if end > p[k] else 0)
    return tuple(us)


def records(r, name, log, warm):
    raw = bytes.fromhex(log['hex'])
    assert len(raw) == WIDTH
    pairs = r['pairs']
    if name == 'flags':
        assert not log['picks'] and not any(raw[len(pairs)-warm:])
        singles = {1: 1, 2: 2, 4: 3, 8: 4}
        for i in range(warm, len(pairs)):
            stamp = pairs[i][5]+.25
            mask = 0
            for bit, length in enumerate(evidence(pairs[i], stamp)):
                if length >= 200_000:
                    mask |= 1 << bit
            assert raw[i-warm] == mask
            yield i, stamp, singles.get(raw[i-warm], 0)
        return
    used = set()
    for tick, pick, rec in zip(r['ticks'], log['picks'], RECORD.iter_unpack(raw), strict=True):
        i, stamp = rec[:2]
        assert stamp == tick+.010
        if i == 0xffffffff:
            assert pick == -1 and not any(rec[2:])
            assert not any(j not in used and tick-1 < pairs[j][5] <= tick
                           for j in range(warm, len(pairs)))
            continue
        assert i == pick and warm <= i < len(pairs) and i not in used
        used.add(i)
        p = pairs[i]
        assert tick-1 < p[5] <= tick and rec[-1] == (p[3] <= tick)+(p[8] <= tick)
        assert rec[2:6] == evidence(p, stamp)
        dwell = rec[2:6]
        longest = max(dwell)
        yield i, stamp, (1+dwell.index(longest) if longest >= 200_000 else 0)


def count(truth, calls):
    c = Counter()
    for i, stamp, call in calls:
        first, location, different, target, high = truth[i]
        c['selected_targets'] += target
        c['selected_disagreements'] += different
        if stamp >= first:
            c['late_targets'] += target
            continue
        c['early_targets'] += target
        c['early_disagreements'] += different
        if not call:
            c['abstain_targets'] += target
            continue
        c['calls'] += 1
        if not location:
            c['sham_calls'] += 1
            c['false'] += different
        elif call != location:
            c['wrong_any'] += 1
            c['wrong'] += target
        else:
            c['correct_hold'] += 1
            if target:
                c['correct'] += 1
                c['peak_hits'] += high
                c['admission' if call in (1, 3) else 'forwarding'] += 1
    assert c['selected_targets'] == c['late_targets']+c['abstain_targets']+c['correct']+c['wrong']
    return c


def replay(r, logs, saved=None):
    assert set(logs) == set(NAMES)
    truth = outcomes(r)
    warm = len(r['pairs'])//3
    data = dict(seed=r['seed'], mode=r['mode'], eligible=len(truth),
                events=sum(x[3] for x in truth.values()),
                peak=sum(x[3] and x[4] for x in truth.values()))
    assert data['events'] > 0
    for name in NAMES[:-1]:
        data[name] = count(truth, records(r, name, logs[name], warm))
    calls = list(records(r, 'flags', logs['flags'], warm))
    data['flags'] = count(truth, calls)
    if saved is None:
        expected = [(i, v) for i, _, v in calls]
        raw = bytes.fromhex(logs['flags']['hex'])
        cpu = []
        for _ in range(3):
            gc.collect()
            gc.disable()
            try:
                screen, decoded, elapsed = timed_screen(r['pairs'], warm)
            finally:
                gc.enable()
            assert screen == raw and decoded == expected
            cpu.append(elapsed)
    else:
        cpu = saved['cpu_ns']
    assert len(cpu) == 3 and all(type(t) is int and t > 0 for t in cpu)
    data.update(cpu_ns=cpu, median_ns=median(cpu), violation=int(median(cpu) > LIMIT))
    if saved is not None:
        assert data == saved
    return data


def summarize(rows, results=None):
    summary = {}
    for label in ('all', 'crest', 'ramp', 'flat', 'switch', 'A', 'C'):
        group = []
        for r in rows:
            switch = (r['seed']//4) % 2 == int(r['mode'] == 'ramp')
            if label in ('all', r['mode'], 'AC'[r['seed'] % 2], 'switch' if switch else 'flat'):
                group.append(r)
        assert len(group) == (64 if label == 'all' else 32)
        totals = {k: sum(r[k] for r in group) for k in ('eligible', 'events', 'peak')}
        for name in NAMES:
            totals[name] = {k: sum(r[name][k] for r in group) for k in COUNTS}
            totals[name]['mean_recall'] = mean(100*r[name]['correct']/r['events'] for r in group)
        if results is not None:
            published = results['slices'][label]
            for k in ('eligible', 'events', 'peak'):
                assert totals[k] == published[k]
            for name in NAMES:
                for k in totals[name]:
                    assert abs(totals[name].get(k, 0)-published[name].get(k, 0)) < 1e-10, (label, name, k)
        summary[label] = totals
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group(required=True)
    opt.add_argument('--write', type=Path, help='new supplemental JSON file')
    opt.add_argument('--verify', type=Path, help='audit an existing supplemental JSON file without timing')
    parser.add_argument('--results', type=Path, help='also check all seven results.json slices')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Run with assertions enabled')
    saved = None
    if args.write:
        if args.write.exists():
            parser.error('Choose a fresh output path')
        cpu = min(os.sched_getaffinity(0))
        os.sched_setaffinity(0, {cpu})
        machine = dict(python=platform.python_version(), architecture=platform.machine(), cpu=cpu)
    else:
        saved = json.loads(args.verify.read_bytes())
        machine = saved['machine']
        assert len(saved['streams']) == 64 and type(machine['cpu']) is int and machine['cpu'] >= 0
    rows = []
    for seed in range(9600, 9632):
        path = TABLES / str(seed)
        logs = json.loads((path/'cost.json').read_bytes())
        runs = json.loads((path/'measurements.json').read_bytes())
        assert len(runs) == 2 and {r['mode'] for r in runs} == set(logs) == {'crest', 'ramp'}
        for r in runs:
            assert r['seed'] == seed and r['arm'] == 'AC'[seed % 2]
            previous = None if saved is None else saved['streams'][len(rows)]
            assert saved is None or isinstance(previous, dict)
            rows.append(replay(r, logs[r['mode']], previous))
    results = json.loads(args.results.read_bytes()) if args.results else None
    summary = summarize(rows, results)
    charges = [r['median_ns'] for r in rows]
    costs = dict(median_ms=median(charges)/1e6, largest_ms=max(charges)/1e6,
                 violations=sum(r['violation'] for r in rows))
    output = dict(machine=machine, retained_bytes=WIDTH, screen_limit_ns=LIMIT,
                  streams=rows, screen_cpu=costs, slices=summary)
    if args.write:
        with args.write.open('x') as out:
            json.dump(output, out, separators=(',', ':'), allow_nan=False)
            out.write('\n')
    else:
        assert output == saved
    print('Checked 64 screens and 44,800 full trace slots. Supplemental screen CPU', costs)
    print('Peak targets', summary['all']['peak'], 'hits',
          {name: summary['all'][name].get('peak_hits', 0) for name in NAMES})


if __name__ == '__main__':
    main()
