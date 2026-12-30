"""Validate online choices and export numeric, synthetic timing records only."""
from collections import Counter
import json
from pathlib import Path
from trace_schedule import schedule, CELLS, RATES, plan, SEEDS, burst_entry, service
from service import Buffer, METHODS


def verify_pairs(r):
    n = RATES[r['mode']]*30
    assert len(r['pairs'])*2 == n
    counts = Counter()
    previous = 0.
    for a,j,b,k in r['pairs']:
        assert previous < a < b
        previous = b
        counts.update([j,k])
    receipts = {}
    for j,(t,ready,size) in zip(sorted(counts),r['frames'],strict=True):
        assert t <= ready and size == counts[j]
        receipts[j] = t
    assert list(receipts.values()) == sorted(set(receipts.values()))
    for a,j,b,k in r['pairs']:
        assert a < receipts[j] and b < receipts[k]
    return receipts


def replay(r,leads=None):
    """Replay decisions from dispatch timestamps, decoded frame times and worker ticks."""
    assert __debug__
    cap = CELLS[r['arm']][1]
    buf = Buffer(cap,RATES[r['mode']]*5,leads)
    previous = r['start']+10
    verify_pairs(r)
    for hz,slot in zip(service(r['seed'],r['mode']),r['slots'],strict=True):
        rate,tick,last,snap,n0,n1,b0,b1,*picked = slot
        assert rate == hz and previous+1/hz <= tick <= snap
        assert all(isinstance(q,int) and q>=0 for q in (n0,n1,b0,b1))
        assert (n0==0)==(b0==0) and (n1==0)==(b1==0)
        assert buf.last <= last < len(r['pairs'])
        previous = snap
        for i in range(buf.last+1,last+1):
            a,_,b,_ = r['pairs'][i]
            assert b <= tick
            visible = [tuple(f) for f in r['frames'] if f[0] < b-.100 and f[1] <= b]
            buf.add(i,a,b,visible)
        assert list(buf.take(tick,hz).values()) == picked
    return True


def record(path,summary,leads=None):
    from collect import audit
    path = Path(path)
    cfg = json.loads((path/'settings.json').read_text())
    slots = json.loads((path/'slots.json').read_text())
    seed,arm,mode = (cfg[k] for k in ('seed','arm','mode'))
    assert (seed,arm,mode) == tuple(summary[k] for k in ('seed','arm','mode'))
    assert (cfg['target'],cfg['cap']) == CELLS[arm]
    assert cfg['rate'] == RATES[mode] and cfg['duration']==30
    burst,shuffle,nodes,times,phase = schedule(seed,mode)
    assert cfg['phase']==phase and cfg['burst']==burst_entry(seed)
    assert cfg['traces'][str(cfg['burst'])]==burst
    assert cfg['traces'][str(1-cfg['burst'])]==shuffle
    rows,diag = audit(path)
    pairs = []
    for i,(x,node,t) in enumerate(zip(rows,nodes,times,strict=True)):
        assert x['node']==4+node and x['planned']==cfg['start']+t
        assert x['result']==0 and x['status']=='PENDING'
        if i%2:
            y=rows[i-1]
            pairs.append([y['sent'],y['ledger'],x['sent'],x['ledger']])
    r = dict(seed=seed,arm=arm,mode=mode,start=cfg['start'],pairs=pairs,slots=slots,
             frames=summary['frames'],diag=diag)
    receipts = verify_pairs(r)
    assert all(receipts[x['ledger']]==x['observed'] for x in rows)
    replay(r,leads)
    return r


def export(seed):
    from distributed import VMROOT
    assert seed in SEEDS and __debug__
    roots = set()
    data = []
    for i,(mode,arm) in enumerate(plan(seed)):
        p = Path("trials")/f"{seed}_{mode}_{arm}"
        cfg = json.loads((p/'settings.json').read_text())
        assert cfg['base']==16000+400*(seed-SEEDS[0])+100*i
        summary = json.loads((p/'network.json').read_text())
        assert len(set(summary['boots']))==3
        roots.add(tuple(summary['boots']))
        assert all(t['nodes']==7 and len(t['remote'])>=2 for t in [summary['pre'],summary['post']])
        assert summary['post']['seq']>summary['pre']['seq']
        assert all(min(t)>0 for t in summary['traffic'])
        assert all(abs(a)+b/2<500000000 for a,b in summary['clock'])
        r = record(p,summary)
        r.update(accel=(VMROOT/'ACCEL').read_text().strip(),
                 agreement=[summary[k]['seq'] for k in ('pre','post')],
                 links=[len(summary[k]['remote']) for k in ('pre','post')],
                 traffic=summary['traffic'],clock=summary['clock'])
        data.append(r)
    assert len(roots)==1
    Path("export/measurements.json").write_text(json.dumps(data,separators=(',',':'))+'\n')


if __name__=='__main__':
    import sys
    export(int(sys.argv[1]))
