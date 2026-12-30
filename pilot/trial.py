"""Private seven-process Core trial. Uses only local synthetic assets."""
import random, sys, json
from network import Net, now, sleep
from load import new_sources, rotating_sources, make_payment, send, wait
from bridge import Bridge
from statistics import median


def run(path, base, target, seed, rate=10, duration=45, control=False):
    n = Net(path, base, target, True)
    b = Bridge(n)
    rnd = random.Random(seed)
    try:
        n.start()
        acct = new_sources(n, rate * duration) if rate >= 100 else rotating_sources(n, 200 if rate > 6 else 100)
        print('peers', b.opened, b.closed, n.state(), flush=True)
        assert all((n.info(p)['peers']['authenticated_count'] == 1 for p in [4, 5]))
        burst = seed % 2
        count = duration * rate
        assert count % 2 == 0 and duration % 9 == 0
        tr = ([0.12] * 18 + [0.02] * 72) * (duration // 9)
        off = rnd.randrange(90)
        tr = tr[off:] + tr[:off]
        shuf = tr.copy()
        if not control:
            rnd.shuffle(shuf)
        b.traces = {burst: tr, 1 - burst: shuf}
        step = 1 / rate
        todo = []
        flip = rnd.randrange(2)
        phase = rnd.uniform(0.2, 4.2)
        for j in range(count):
            idx = (j + flip) % 2
            source = idx + 2 * (j // 2 % (len(acct) // 2))
            tx = make_payment(n, acct[source])
            todo.append((tx, dict(
                index=j,
                node=idx + 4,
                path='burst' if idx == burst else 'shuffle',
                scheduled=(j + rnd.uniform(0.12, 0.88)) * step,
                hash=tx.hash_hex(),
                account=source,
            )))
        assert all((s[3] == 'Synced!' for s in n.state()))
        peers = {k: json.loads(n.get(k, 'peers')) for k in range(7)}
        (n.dir / 'peers.json').write_text(json.dumps(peers))
        prev = n.ledgers[-1]['seq']
        wait(n, lambda: n.ledgers[-1]['seq'] > prev)
        ref = n.ledgers[-1]
        t0 = ref['t'] + phase
        b.end = t0 + duration + 10
        b.start = t0
        cfg = dict(
            base=base,
            target=target,
            seed=seed,
            rate=rate,
            duration=duration,
            control=control,
            start=t0,
            phase=phase,
            ref=ref,
            burst=burst,
            traces=b.traces,
        )
        (n.dir / 'settings.json').write_text(json.dumps(cfg))
        print('trial', path, t0, phase, idx, flush=True)
        with (n.dir / 'sent.jsonl').open('w') as f:
            for tx, rec in todo:
                delay = t0 + rec['scheduled'] - now()
                if delay > 0:
                    sleep(delay)
                rec['sent'] = now()
                rec['status'] = send(n, rec['node'], tx)
                rec['ack'] = now()
                f.write(json.dumps(rec) + '\n')
                f.flush()
        wait(n, lambda: n.ledgers[-1]['t'] > t0 + duration + (15 if rate >= 100 else 5), timeout=32)
        end = dict(state=n.state(), opened=b.opened, closed=b.closed)
        (n.dir / 'end.json').write_text(json.dumps(end))
        b.log.flush()
        assert all((n.info(p)['peers']['authenticated_count'] == 1 for p in [4, 5]))
        res = {h: (z['t'], v) for z in n.ledgers for h, v in z['txs'].items()}
        print('END', end)
        for group in ['burst', 'shuffle']:
            group_events = [r for _, r in todo if r['path'] == group]
            lats = [res[r['hash']][0] - r['sent'] for r in group_events if r['hash'] in res and res[r['hash']][1] == 0]
            print('RESULT', path, group, len(group_events), len(lats), sum((v <= 5 for v in lats)), median(lats) if lats else '-')
    finally:
        n.close()


if __name__ == '__main__':
    run(sys.argv[1], *[int(v) for v in sys.argv[2:]])
