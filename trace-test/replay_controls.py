"""Additional descriptive replays with service times held fixed. See controls.md."""
from collections import deque
import json
from pathlib import Path
from statistics import mean
import sys
from rank import Rank
from trace_schedule import CELLS,RATES,SEEDS
from records import verify_pairs
from analyze import TABLES,diff

sys.path.append(str(Path(__file__).resolve().parents[1]/'burst-test'))
import burst
from online import spend


def compare(r):
    cap=CELLS[r['arm']][1]
    rank=Rank(cap)
    prevalence=rank.model['events']/rank.model['pairs']
    total=RATES[r['mode']]*10
    warm=total//2
    receipts=verify_pairs(r)
    labels=set()
    first={}
    old=deque()
    coef=json.loads(burst.FILE.read_text())['shift']
    credits=0
    scores={}
    for i,(a,j,b,k) in enumerate(r['pairs']):
        visible=[f for f in r['frames'] if f[0]<b-.100 and f[1]<=b]
        current=rank.add(a,b,visible)
        if i<warm:
            continue
        first[i]=min(receipts[j],receipts[k])
        if (receipts[j]-a<=5)!=(receipts[k]-b<=5):
            labels.add(i)
        scores[i]=dict(current,learned=prevalence)
        n=i-warm+1
        request=False
        if visible:
            features=burst.inputs(rank.history.sent,[(u,q) for u,_,q in visible],cap)
            request=burst.request(features,coef,dict.fromkeys(burst.BURST,credits),n)['burst']>.5
        alert,credits=spend(n,total,credits,10,request)
        if alert:
            old.append(i)
    assert len(old)==total//10 and credits==0
    hits=dict.fromkeys(('learned','fixed','prior','fifo'),0)
    stale=hits.copy()
    used=set()
    for rate,tick,pointer,snap,_,_,_,_,ai,fixed,*rest in r['slots']:
        fifo=old.popleft() if old and old[0]<=pointer else -1
        best=(-float('inf'),-1)
        for i in range(pointer,warm-1,-1):
            age=tick-r['pairs'][i][2]
            if age>=1:
                break
            if i in used:
                continue
            best=max(best,(rank.at(scores[i],age,rate)['learned'],i))
        used.add(best[1])
        for m,k in zip(hits,(ai,fixed,best[1],fifo)):
            if k>=0:
                hits[m]+=int(k in labels and snap<first[k])
                stale[m]+=int(snap>=first[k])
    return dict(hits=hits,events=len(labels),unserved=len(old),stale=stale)


def analyze():
    groups={}
    for variable in (False,True):
        jobs=[]
        for seed in SEEDS:
            cases=json.loads((TABLES/str(seed)/'measurements.json').read_text())
            pair=[compare(r) for r in cases if r['mode'].endswith('var')==variable]
            assert len(pair)==2
            jobs.append(pair)
        names=jobs[0][0]['hits']
        recalls={m:[mean(100*r['hits'][m]/r['events'] for r in j) for j in jobs] for m in names}
        groups['switch' if variable else 'flat']=dict(
            recall={k:mean(x) for k,x in recalls.items()},
            unserved=sum(r['unserved'] for j in jobs for r in j),
            stale={m:sum(r['stale'][m] for j in jobs for r in j) for m in names},
            hits={m:sum(r['hits'][m] for j in jobs for r in j) for m in names},
            contrasts={f'{a}-{b}':diff([x-y for x,y in zip(recalls[a],recalls[b])])
                       for a,b in [('learned','prior'),('learned','fifo'),('fixed','fifo')]})
    return groups


if __name__=='__main__':
    assert __debug__
    result=analyze()
    path=TABLES/'controls.json'
    if sys.argv[1:]==['--write']:
        path.write_text(json.dumps(result,indent=2)+'\n')
    ref=json.loads(path.read_text())
    for g,case in result.items():
        for k in ('stale','hits','unserved'):
            assert ref[g][k]==case[k]
        for k,v in case['contrasts'].items():
            assert abs(ref[g]['contrasts'][k]['diff']-v['diff'])<1e-9
            for a,b in zip(v['ci'],ref[g]['contrasts'][k]['ci']):
                assert abs(a-b)<1e-9
        print(g,case['recall'],case['hits'])
