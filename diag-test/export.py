"""Export numeric payment spans after schedule, observer and agreement audits."""
from collections import Counter
import json
from pathlib import Path
import sys

from traffic8 import (service, CELLS, RATES, DURATION, schedule, burst_entry,
                      plan, SEEDS, treatment)
from field import waits


def verify(record):
    """Validate timing and receipt structure without consulting any policy."""
    seed, mode, arm = (record[k] for k in ('seed','mode','arm'))
    assert (mode, arm) in plan(seed)
    pairs = record['pairs']
    assert len(pairs)*2 == RATES[mode]*DURATION
    previous = record['start']
    hist = Counter()
    _,_,_,times,_ = schedule(seed,mode)
    for i,(row,assignment) in enumerate(zip(pairs,treatment(seed,mode),strict=True)):
        assert len(row)==10
        for side in range(2):
            idx=2*i+side
            entry,mid,http,ack,ledger = row[5*side:5*side+5]
            stage1,stage2=waits(idx,assignment)
            assert entry>previous and entry>=record['start']+times[idx]
            assert mid>=entry+stage1 and http>=mid+stage2 and ack>=http
            hist[ledger]+=1
            previous=entry
    last=record['start']+10
    assert len(record['ticks'])==100
    for rate,t in zip(service(seed,mode),record['ticks'],strict=True):
        assert t >= last+1/rate
        last=t
    receipts={}
    last=record['start']
    for seq,(time,ready,count) in zip(sorted(hist),record['frames'],strict=True):
        assert last<time<=ready and count==hist[seq] and count<=CELLS[arm][1]
        receipts[seq]=time
        last=time
    for row in pairs:
        assert row[2]<receipts[row[4]] and row[7]<receipts[row[9]]
    return receipts


def record(path,summary):
    from collect import audit, lines
    cfg=json.loads((path/'settings.json').read_text())
    seed, mode, arm = (cfg[k] for k in ('seed','mode','arm'))
    assert (seed,mode,arm)==tuple(summary[k] for k in ('seed','mode','arm'))
    assert (cfg['target'],cfg['cap'])==CELLS[arm]
    assert cfg['rate']==RATES[mode] and cfg['duration']==DURATION
    burst,shuffle,nodes,times,phase=schedule(seed,mode)
    assert cfg['phase']==phase and cfg['burst']==burst_entry(seed)
    assert cfg['traces'][str(cfg['burst'])]==burst
    assert cfg['traces'][str(1-cfg['burst'])]==shuffle
    rows,diag=audit(path)
    spans=lines(path/'sent.jsonl')
    pairs=[]
    for i,(r,raw,node,t) in enumerate(zip(rows,spans,nodes,times,strict=True)):
        assert r['node']==4+node and r['planned']==cfg['start']+t
        assert raw['hash']==r['txhash'] and raw['index']==i and r['sent']==raw['sent']
        assert r['result']==0 and r['status']=='PENDING'
        if i%2==0:
            pairs.append([])
        pairs[-1].extend((r['sent'],raw['middle'],raw['http'],raw['ack'],r['ledger']))
    out=dict(seed=seed,mode=mode,arm=arm,start=cfg['start'],frames=summary['frames'],
             pairs=pairs,ticks=json.loads((path/'ticks.json').read_text()),diag=diag)
    receipts=verify(out)
    assert all(receipts[r['ledger']]==r['observed'] for r in rows)
    return out


def export(seed):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trace-test"))
    from distributed import VMROOT
    assert seed in SEEDS and __debug__
    roots=set()
    data=[]
    reports={r['run']:r for r in map(json.loads,Path('export/verified.jsonl').read_text().splitlines())}
    assert len(reports)==len(plan(seed))
    for i,(mode,arm) in enumerate(plan(seed)):
        p=Path("trials")/f"{seed}_{mode}_{arm}"
        cfg=json.loads((p/'settings.json').read_text())
        assert cfg['base']==16000+400*(seed%100)+100*i
        assert cfg['seed']==seed and cfg['mode']==mode and cfg['arm']==arm
        ref=reports[str(p)]
        assert ref['sent']==ref['included']==ref['successful']==ref['unique_sources']==RATES[mode]*DURATION
        assert ref['failed']==ref['duplicates']==ref['missing']==0
        s=json.loads((p/'network.json').read_text())
        assert len(set(s['boots']))==3
        roots.add(tuple(s['boots']))
        assert all(t['nodes']==7 and len(t['remote'])>=2 for t in [s['pre'],s['post']])
        assert s['post']['seq']>s['pre']['seq']
        assert all(min(t)>0 for t in s['traffic'])
        assert all(abs(a)+b/2<500000000 for a,b in s['clock'])
        r=record(p,s)
        r.update(accel=(VMROOT/'ACCEL').read_text().strip(),
                 agreement=[s[k]['seq'] for k in ('pre','post')],
                 links=[len(s[k]['remote']) for k in ('pre','post')],
                 traffic=s['traffic'],clock=s['clock'])
        assert r['accel']=='kvm'
        data.append(r)
    assert len(roots)==1
    Path('export/measurements.json').write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')


if __name__=='__main__':
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    export(int(sys.argv[1]))
