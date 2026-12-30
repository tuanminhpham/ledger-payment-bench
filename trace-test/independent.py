"""Independent audit. No imports from the implementation, simulation or analysis.
Use "python3 independent.py --deep" for an additional decision replay.
"""
import argparse
from bisect import bisect_left, insort
from collections import Counter
from fractions import Fraction as Q
from itertools import chain
from math import sqrt, exp, comb
from pathlib import Path
import json
from scipy.special import betainc, stdtrit

BASE = Path(__file__).resolve().parent
METHODS = ('learned','fixed','pack','rule','pulse','newest','static','expiry','constant')
MODES = ('spike','wave','spikevar','wavevar')
SEEDS = tuple(range(9300, 9332))


def replay_one(raw, warm, weights):
    cap = 900 if raw['arm'] == 'C' else 1000
    period = cap / 200
    target = {900:0.76,1000:0.68}[cap]
    assert weights['leads'][str(cap)] == target
    when = []
    cache = {}
    for idx,(a,j,b,k) in enumerate(raw['pairs']):
        when.extend((a,b))
        if idx < warm:
            continue
        past = [(t,n) for t,r,n in raw['frames'] if t < b-.100 and r <= b]
        if not past:
            cache[idx] = None
            continue
        lead = min(t + d*period for d,(t,_) in enumerate(past[::-1],1))-b
        v = [lead,past[-1][0]+period-b,cap,(len(when)-sum(n for t,n in past))/cap,
             len(when)-bisect_left(when,b-.2),len(when)-bisect_left(when,b-1),b-a]
        total = weights['offset']
        for tree in weights['trees']:
            leaf = tree
            while type(leaf) is list:
                feature,split,lo,hi=leaf
                leaf = hi if v[feature]>split else lo
            total += leaf
        cache[idx] = b,lead,1/(1+exp(-total))
    return cache, target


def replay_slot(slot, cache, target, pool):
    hz,tick,_,_,_,_,_,_,*picks = slot
    rank = {}
    for i in set().union(*pool.values()):
        if cache[i] is None:
            rank[i] = {m:-999. for m in METHODS}
            continue
        b,lead,p = cache[i]
        f = -abs(target-lead)
        age=tick-b
        s=.1+.9*max(0.,min(1.,1+(lead-age+.005)/.120))
        rank[i] = dict(learned=p*s+.8*min(1.,(hz/5)**.5)*f,
                       fixed=f, pulse=-abs(.730-lead), static=p+.80*f,
                       expiry=f-(1-s), constant=p*s+.8*f)
    for m,got in zip(METHODS,picks,strict=True):
        if not pool[m]:
            assert got == -1
            continue
        if m=='newest':
            assert got==max(pool[m])
            continue
        key={'pack':'learned','rule':'fixed'}.get(m,m)
        ordered = sorted(pool[m], key=lambda i:(rank[i][key],i),reverse=True)
        if m not in ('pack','rule'):
            assert got==ordered[0], (m,hz,tick,got,ordered[0])
            continue
        # Feasibility via prefix constraints for the ordered unit-time deadlines.
        chosen=[]
        for i in ordered:
            candidate=chosen.copy()
            insort(candidate,i)
            if all(tick+step/hz < pool[m][n]+1 for step,n in enumerate(candidate)):
                chosen=candidate
            if len(chosen)==hz:
                break
        assert chosen[0]==got


def one(raw,seed,mode,weights):
    assert raw['mode']==mode and raw['seed']==seed
    assert raw['arm']==('C' if seed%2 else 'A')
    assert raw['accel']=='kvm',raw['accel']
    assert min(raw['links'])>=2 and raw['agreement'][1]>raw['agreement'][0]
    assert min(chain(*raw['traffic']))>0
    assert max(abs(shift)+rt/2 for shift,rt in raw['clock'])<5e8
    n=5400 if mode.startswith('spike') else 5100
    warm=n//6
    diag=raw['diag']
    assert diag['attempts']==diag['success']==diag['included']==diag['pending']==n
    assert len(raw['pairs'])*2==n
    sequence=Counter()
    last=-1.
    for a,j,b,k in raw['pairs']:
        assert last<a<b
        last=b
        sequence[j]+=1
        sequence[k]+=1
    times={}
    last=-1.
    for j,(receipt,ready,size) in zip(sorted(sequence),raw['frames'],strict=True):
        assert last<receipt<=ready and size==sequence[j]
        times[j]=last=receipt
    events=set()
    end=[]
    for i,(a,j,b,k) in enumerate(raw['pairs']):
        assert times[j]>a and times[k]>b
        if i>=warm and (times[j]-a<=5)^(times[k]-b<=5):
            events.add(i)
        end.append(min(times[j],times[k]))
    assert events,(seed,mode,'No events')
    if weights:
        cache,lead=replay_one(raw,warm,weights)
    durations=[5]*100
    if mode.endswith('var'):
        cyc=[2]*10+[8]*40
        if ((seed-9300)//4)%2:
            cyc=cyc[10:]+cyc[:10]
        durations=cyc*2
    prior=raw['start']+10
    cursor=-1
    used={m:set() for m in METHODS}
    counts={m:Counter() for m in METHODS}
    snapshots=0
    for slot,hz in zip(raw['slots'],durations,strict=True):
        r,tick,pointer,start,n0,n1,b0,b1,*picks=slot
        assert r==hz and tick>=prior+1/r and start>=tick
        assert min(n0,n1,b0,b1)>=0 and bool(n0)==bool(b0) and bool(n1)==bool(b1)
        assert cursor<=pointer<len(end)
        assert pointer<0 or raw['pairs'][pointer][2]<=tick
        assert pointer+2>=len(end) or raw['pairs'][pointer+2][2]>=tick
        prior=start
        cursor=pointer
        candidates={}
        for i in range(cursor,warm-1,-1):
            b=raw['pairs'][i][2]
            if b<=tick-1:
                break
            candidates[i]=b
        pool={m:{i:b for i,b in candidates.items() if i not in used[m]} for m in METHODS}
        if weights:
            replay_slot(slot,cache,lead,pool)
        if hz==5:
            assert picks[0]==picks[8]
        snapshots+=int((b0+b1)>0)
        for m,i in zip(METHODS,picks,strict=True):
            if i==-1:
                assert not pool[m]
                counts[m]['lost']+=1
                continue
            assert i in pool[m]
            used[m].add(i)
            counts[m]['choices']+=1
            if start>=end[i]:
                counts[m]['stale']+=1
            elif i in events:
                counts[m]['hits']+=1
                counts[m]['lead250']+=int(end[i]-start>=.250)
    return dict(n=n,eligible=n//3,events=len(events),snapshots=snapshots,metrics=counts,
                recall={m:Q(100*counts[m]['hits'],len(events)) for m in METHODS})


def mean(vals):
    a=list(vals)
    return sum(a,Q(0))/len(a)


def paired(values):
    n=len(values)
    avg=mean(values)
    sem=sqrt(float(sum((x-avg)**2 for x in values))/(n*(n-1)))
    half=float(stdtrit(n-1,.975))*sem
    if sem>0:
        tsq=(float(avg)/sem)**2
        p=float(betainc((n-1)/2,.5,(n-1)/(n-1+tsq)))
    else:
        p=float(avg==0)
    w=sum(x>0 for x in values)
    l=sum(x<0 for x in values)
    sign=min(1.,float(Q(sum(comb(w+l,k) for k in range(min(w,l)+1))*2,2**(w+l))))
    return dict(diff=float(avg),ci=[float(avg)-half,float(avg)+half],p=p,
                leave_one_out=[float((n*avg-x)/(n-1)) for x in (max(values),min(values))],
                wins=w,losses=l,ties=n-w-l,sign=sign)


def aggregate(data):
    primary=('5','fixed')
    family=[('5','expiry'),('5','static'),('switch','fixed'),('switch','expiry'),('switch','constant')]
    summary={}
    blocks={m:[m] for m in MODES}
    blocks.update({'5':MODES[:2],'switch':MODES[2:],'all':MODES})
    jobs={}
    for group,modes in blocks.items():
        rows=[data[s,m] for s in SEEDS for m in modes]
        average={}
        totals={}
        for method in METHODS:
            jobs[group,method]=[mean(data[s,m]['recall'][method] for m in modes) for s in SEEDS]
            average[method]=float(mean(jobs[group,method]))
            counts=sum((r['metrics'][method] for r in rows),Counter())
            totals[method]={k:counts[k] for k in ('choices','lost','hits','stale','lead250')}
        summary[group]=dict(payments=sum(r['n'] for r in rows), scored=sum(r['eligible'] for r in rows),
                            events=sum(r['events'] for r in rows), queue_nonempty=sum(r['snapshots'] for r in rows),
                            mean_recall_pct=average,totals=totals)
    comp={}
    for group in blocks:
        for baseline in METHODS[1:]:
            comp[group,baseline]=paired([a-b for a,b in zip(jobs[group,'learned'],jobs[group,baseline],strict=True)])
    adj=0.
    for rank,k in enumerate(sorted(family,key=lambda k:comp[k]['p'])):
        adj=max(adj,min(1.,(5-rank)*comp[k]['p']))
        comp[k]['holm']=adj
        comp[k]['positive_adjusted']=bool(adj<.05 and comp[k]['diff']>0)
    result=comp[primary]
    result['pass']=bool(result['ci'][0]>0 and result['p']<.05 and
                        all(comp[m,'fixed']['diff']>0 for m in MODES[:2]))
    return dict(primary=result,holm={'-'.join(k):comp[k] for k in family},groups=summary,
                contrasts={'-'.join(k):v for k,v in comp.items()})


def main():
    args=argparse.ArgumentParser()
    args.add_argument('--deep',action='store_true',help='reproduce all nine policies using independent scoring code')
    args.add_argument('--root',type=Path,default=BASE/'tables')
    args.add_argument('--json',action='store_true',help='full JSON to stdout')
    opts=args.parse_args()
    assert __debug__
    weights=json.loads((BASE/'weights.json').read_text()) if opts.deep else None
    data={}
    for seed in SEEDS:
        folder=opts.root/str(seed)
        rows=json.loads((folder/'measurements.json').read_text())
        assert sorted(r['mode'] for r in rows)==sorted(MODES)
        ids=[0,1,3,2]
        offset=((seed-9300)//2)%4
        assert [r['mode'] for r in rows]==[MODES[(n+offset)%4] for n in ids]
        if (folder/'verified.jsonl').exists():
            audits=list(map(json.loads,(folder/'verified.jsonl').read_text().splitlines()))
            assert len(audits)==4
            for v in audits:
                label=v['run'].split('/')[-1]
                target=next(r for r in rows if label==f"{seed}_{r['mode']}_{r['arm']}")
                assert v['sent']==v['included']==v['successful']==v['unique_sources']==len(target['pairs'])*2
                assert v['missing']==v['failed']==v['duplicates']==0
        for raw in rows:
            mode=raw['mode']
            data[seed,mode]=one(raw,seed,mode,weights)
    report=aggregate(data)
    assert report['groups']['all']['payments']==672000 and report['groups']['all']['scored']==224000
    if opts.json:
        print(json.dumps(report,indent=2))
        return
    print('primary',report['primary'])
    for k,v in report['holm'].items():
        print(k,v)
    print('Recall % and hits in the order',*METHODS)
    for k,g in report['groups'].items():
        print(k,g['payments'],'payments',g['events'],'events',
              [round(z,5) for z in g['mean_recall_pct'].values()],
              [z['hits'] for z in g['totals'].values()])
    print('Decision replay', 'checked all slots' if opts.deep else 'not requested')


if __name__=='__main__':
    main()
