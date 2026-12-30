"""Check the evaluation without importing the acquisition, selection or analysis code.

Use python3 check8.py --json for the complete audit report. The recorded CPU
times are measurements. This replay checks them against the caps, but cannot
recreate those original timings or replace the independent runner XDR audit.
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from fractions import Fraction as F
import json
from math import comb, exp, sqrt
from pathlib import Path
from random import Random
from statistics import median
from struct import Struct

from scipy.special import betainc, stdtrit

BASE = Path(__file__).resolve().parent
DATA = BASE/'tables'
NAMES = ('plan','greedy','fixed','clockplan','oldest','newest','pending')
ENTRY = Struct('<Id4II')
assert ENTRY.size == 32


def assigned(seed, mode, size):
    generator = Random(seed*2 + 3718000 + (mode == 'ramp'))
    for _ in range(size):
        side = generator.randrange(2)
        gate = (0,0,1,2)[generator.randrange(4)]
        lag = (.35,.85,1.60)[generator.randrange(3)]
        yield side,gate,lag if gate else 0.


def expected_service(seed, mode):
    if (seed//4)%2 != int(mode == 'ramp'):
        return [5]*100
    low = [2]*10
    high = [8]*40
    return (low+high if seed < 9616 else high+low)*2


def check_field(r, audit):
    seed,mode = r['seed'],r['mode']
    assert seed in range(9600,9632) and mode in ('crest','ramp')
    n = {'crest':5400,'ramp':4800}[mode]
    assert r['arm'] == ('A','C')[seed%2] and r['accel']=='kvm'
    assert min(r['links'])>=2 and r['agreement'][0]<r['agreement'][1]
    assert len(r['traffic'])==len(r['clock'])==2
    assert min(min(row) for row in r['traffic'])>0
    assert all(abs(x)+y/2<500000000 for x,y in r['clock'])
    assert r['diag']['seed']==seed and r['diag']['rate']==n//30
    assert all(r['diag'][k]==n for k in ('attempts','success','included','pending'))
    assert all(audit[k]==n for k in ('sent','included','successful','unique_sources'))
    assert audit['failed']==audit['duplicates']==audit['missing']==0
    assert audit['fee_stroops']==100 and audit['payment_stroops']==10000
    assert len(r['pairs'])==n//2
    counts = Counter(p[j] for p in r['pairs'] for j in (4,9))
    times = {}
    last=r['start']
    for seq,(t,d,k) in zip(sorted(counts),r['frames'],strict=True):
        assert last<t<=d and k==counts[seq] and k<=1000-100*(seed%2)
        last=times[seq]=t
    truth={}
    timely=0
    previous=r['start']
    labels=assigned(seed,mode,n//2)
    for i,(row,(side,gate,lag)) in enumerate(zip(r['pairs'],labels,strict=True)):
        assert len(row)==10
        exits=[]
        late=[]
        for branch in (0,1):
            a,m,b,d,l=row[branch*5:(branch+1)*5]
            assert previous<a and b<=d and b<times[l]
            assert m>=a+(.002+(lag if branch==side and gate==1 else 0.))
            assert b>=m+(.002+(lag if branch==side and gate==2 else 0.))
            previous=a
            exits.append(times[l])
            late.append(times[l]>a+5.)
            timely+=int(times[l]-a<=5.)
        if i>=n//6:
            positive=gate!=0 and late[side] and not late[1-side]
            truth[i]=(positive,min(exits),2*side+gate-1 if gate else -1,
                      late[0]!=late[1],late[side] and not late[1-side])
    assert timely==audit['burst_within_5']+audit['shuffle_within_5']
    assert len(truth)==n//3 and any(v[0] for v in truth.values())
    last=r['start']+10
    for tick,rate in zip(r['ticks'],expected_service(seed,mode),strict=True):
        assert tick>=last+1/rate
        last=tick
    return truth


def signal(row, tick, history, cap):
    """Reconstruct both ranks using the second entry's truncated history."""
    entries,frames,params=history
    first,_,_,ack1,_,b,_,_,ack2,_=row
    count=bisect_right(entries,b)
    recent=(count-bisect_left(entries,b-.2))/.2
    past=[(t,n) for t,d,n in frames if t<b-.1 and d<=b]
    lead=min((t+j*cap/200-b for j,(t,_) in enumerate(reversed(past),1)),default=cap/200)
    pressure=(count-sum(n for _,n in past))/cap
    a=tick-b
    replies=int(ack1<=tick)+int(ack2<=tick)
    x=(a,replies,lead,lead-a,pressure,recent,cap)
    logit=params['offset']
    for tree in params['trees']:
        while isinstance(tree,list):
            feature,cut,left,right=tree
            tree=right if x[feature]>cut else left
        logit+=tree
    c,slope=params['clock'][str(cap)]
    gap=lead-c-slope*(a-.5)
    clock=(1. if replies==1 else .01)/(1.+4.*gap*gap)
    return (a,replies,lead,1./(1.+exp(-logit)),clock)


def best_three(candidates, hz, errors, column):
    """Enumerate every first pick. Resolve conflicts separately for its two successors.

    For each possible first choice, each future slot needs only its best two
    remaining options since the other future slot can consume at most one.
    """
    now=[]
    future=[[(0.,-2)],[(0.,-3)]]
    for i,s in candidates.items():
        age,_,lead=s[:3]
        priority=s[column]
        now.append((priority,i))
        off=age-lead+.010
        base=len(errors)-bisect_right(errors,off)
        if base:
            for k in (1,2):
                delay=k*(1./hz)
                if age+delay<1.:
                    left=len(errors)-bisect_right(errors,off+delay)
                    if left:
                        future[k-1].append((priority*(left/base),i))
    tomorrow,later=[sorted(items,reverse=True)[:3] for items in future]
    best=None
    for value,i in now:
        a=[v for v in tomorrow if v[1]!=i][:2]
        b=[v for v in later if v[1]!=i][:2]
        optimum=max((value+u+w,value,i) for u,j in a for w,k in b if j!=k)
        if best is None or optimum>best:
            best=optimum
    return best[2]


def choose(name, legal, hz, errors):
    if not legal:
        return -1
    mature={i:s for i,s in legal.items() if s[0]>=.21}
    if not mature or name=='oldest':
        return min(legal)
    if name=='newest':
        return max(mature)
    if name=='pending':
        return max(mature,key=lambda i:(mature[i][1]==1,mature[i][0],i))
    column=4 if name in ('fixed','clockplan') else 3
    if name in ('plan','clockplan'):
        return best_three(mature,hz,errors,column)
    return max(mature,key=lambda i:(mature[i][column],i))


def check_log(info):
    trace=bytes.fromhex(info['hex'])
    assert len(trace)==3200 and len(info['picks'])==100
    assert len(info['cpu_ns'])==len(info['max_ns'])==3
    for total,peak in zip(info['cpu_ns'],info['max_ns'],strict=True):
        assert type(total)==type(peak)==int and 0<peak<=total
    prefix=info['elapsed_us']
    assert len(prefix)==100 and all(type(x)==int and x>0 for x in prefix)
    assert prefix==sorted(prefix) and prefix[-1]<=(median(info['cpu_ns'])+999)//1000
    compliant=(median(info['cpu_ns'])<=250_000_000 and median(info['max_ns'])<=10_000_000)
    return list(ENTRY.iter_unpack(trace)),compliant


def decode(p,stamp):
    observed=tuple(int(1e6*max(0.,min(stamp,p[k+1])-p[k])) for k in (0,1,5,6))
    return observed,(observed.index(max(observed)) if max(observed)>=200_000 else -1)


def ceiling(edges):
    """Maximum matching by repeated augmenting paths, independent of policy scores."""
    owners={}
    def acquire(slot,visited):
        for candidate in edges[slot]:
            if candidate in visited:
                continue
            visited.add(candidate)
            if candidate not in owners or acquire(owners[candidate],visited):
                owners[candidate]=slot
                return True
        return False
    for j in range(len(edges)):
        acquire(j,set())
    return len(owners)


def check_run(r, audit, logs, params):
    truth=check_field(r,audit)
    cap=1000 if r['arm']=='A' else 900
    errors=params['residuals'][str(cap)]
    assert sorted(errors)==errors and len(errors)==200
    entries=[p[j] for p in r['pairs'] for j in (0,5)]
    timing=entries[1::2]
    history=entries,r['frames'],params
    metrics={m:Counter() for m in NAMES}
    used={m:set() for m in NAMES}
    packed={}
    for name in NAMES:
        packed[name],ok=check_log(logs[name])
        metrics[name]['violations']=int(not ok)
    edges=[]
    rates=expected_service(r['seed'],r['mode'])
    for step,(tick,hz) in enumerate(zip(r['ticks'],rates,strict=True)):
        left=max(bisect_right(timing,tick-1),len(timing)//3)
        right=bisect_right(timing,tick)
        active={i:signal(r['pairs'][i],tick,history,cap) for i in range(left,right)}
        edges.append([i for i in active if truth[i][0] and tick+.010<truth[i][1]
                      and decode(r['pairs'][i],tick+.010)[1]==truth[i][2]])
        for m in NAMES:
            stats=metrics[m]
            pool={i:s for i,s in active.items() if i not in used[m]}
            ix=choose(m,pool,hz,errors)
            assert ix==logs[m]['picks'][step],(r['seed'],r['mode'],step,m,ix,logs[m]['picks'][step])
            record=packed[m][step]
            tight=logs[m]['elapsed_us'][step]<=25_000
            stats['tight_slots']+=int(tight)
            stamp=tick+.010
            if ix<0:
                assert record==(2**32-1,stamp,0,0,0,0,0)
                stats['idle']+=1
                continue
            used[m].add(ix)
            p=r['pairs'][ix]
            durations,choice=decode(p,stamp)
            assert record==(ix,stamp,*durations,active[ix][1]),(r['seed'],step,m,record)
            target,deadline,location,discordant,_=truth[ix]
            if not stamp<deadline:
                stats['stale']+=1
                continue
            stats['early']+=1
            if choice<0:
                stats['abstain']+=1
                continue
            stats['calls']+=1
            if location<0:
                stats['sham']+=1
                stats['discordant_sham']+=int(discordant)
            elif choice!=location:
                stats['wrong']+=1
            elif target:
                stats['hits']+=1
                stats['admission' if location%2==0 else 'forwarding']+=1
                stats['tight_hits']+=int(tight)
                stats['lead250']+=int(deadline-stamp>=.25)
            else:
                stats['other']+=1
    target_count=sum(v[0] for v in truth.values())
    sham=sum(v[2]<0 for v in truth.values())
    sham_events=sum(v[4] and v[2]<0 for v in truth.values())
    matched=ceiling(edges)
    assert all(v['hits']<=matched for v in metrics.values())
    return dict(events=target_count,discordant=sum(v[3] for v in truth.values()),
                sham=sham,eligible=len(truth),metrics=metrics,matched=matched,
                sham_events=sham_events,treated_risk=F(100*target_count,len(truth)-sham),
                sham_risk=F(100*sham_events,sham))


def average(seq):
    x=tuple(seq)
    return sum(x,F(0))/len(x)


def paired(x):
    n=len(x)
    m=average(x)
    s=sqrt(float(sum((z-m)**2 for z in x)/(n*(n-1))))
    margin=float(stdtrit(n-1,.975))*s
    if s:
        observed=float(m)/s
        p=float(betainc((n-1)/2,.5,(n-1)/(n-1+observed*observed)))
    else:
        p=1. if m==0 else 0.
    w=sum(z>0 for z in x)
    l=sum(z<0 for z in x)
    sign=min(1.,2.*sum(comb(w+l,i) for i in range(min(w,l)+1))/2**(w+l))
    return dict(diff=float(m),ci=[float(m)-margin,float(m)+margin],
                p=p,wins=w,losses=l,ties=n-w-l,sign=sign,
                loo=[float((n*m-v)/(n-1)) for v in (max(x),min(x))])


def estimate(rows):
    """Take exact averages of within-stream percentages before converting to floats."""
    totals={m:sum((r['metrics'][m] for r in rows.values()),Counter()) for m in NAMES}
    grouped={}
    for (seed,mode),row in rows.items():
        grouped.setdefault(seed,[]).append(row)
    rates={m:[average(F(100*r['metrics'][m]['hits'],r['events']) for r in runs)
              for runs in grouped.values()] for m in NAMES}
    contrast={m:paired([x-y for x,y in zip(rates['plan'],rates[m])]) for m in NAMES[1:]}
    limited={m:[average(F(100*r['metrics'][m]['tight_hits'],r['events']) for r in runs)
                for runs in grouped.values()] for m in NAMES}
    tight=dict(hits={m:totals[m]['tight_hits'] for m in NAMES},
               slots={m:totals[m]['tight_slots'] for m in NAMES},
               coverage={m:float(average(limited[m])) for m in NAMES},
               contrasts={m:paired([x-y for x,y in zip(limited['plan'],limited[m])]) for m in NAMES[1:]})
    intervention=paired([average(r['treated_risk']-r['sham_risk'] for r in runs)
                         for runs in grouped.values()])
    return dict(schedules=len(grouped),runs=len(rows),tight=tight,
                intervention=intervention,sham_events=sum(r['sham_events'] for r in rows.values()),
                matched=sum(r['matched'] for r in rows.values()),
                ceiling=float(average(F(100*r['matched'],r['events']) for r in rows.values())),
                eligible=sum(r['eligible'] for r in rows.values()),
                events=sum(r['events'] for r in rows.values()),
                disagreements=sum(r['discordant'] for r in rows.values()),
                sham=sum(r['sham'] for r in rows.values()),
                coverage={m:float(average(rates[m])) for m in NAMES},
                hits={m:totals[m]['hits'] for m in NAMES},
                violations={m:totals[m]['violations'] for m in NAMES},
                counts=totals,contrasts=contrast)


def aggregate(rows):
    groups={'all':estimate(rows)}
    for profile in ('crest','ramp'):
        groups[profile]=estimate({k:v for k,v in rows.items() if k[1]==profile})
    for rate,steady in (('flat',True),('switch',False)):
        groups[rate]=estimate({k:v for k,v in rows.items() if (expected_service(*k)[0]==5)==steady})
    assert groups['all']['eligible']==108800
    effects=groups['all']['contrasts']
    primary=dict(effects['fixed'])
    primary['statistical']=primary['p']<.05 and primary['ci'][0]>0 and all(
        groups[k]['contrasts']['fixed']['diff']>0 for k in ('crest','ramp'))
    primary['within_budget']=not any(groups['all']['violations'].values())
    primary['positive_by_rate']=all(groups[k]['contrasts']['fixed']['diff']>0
                                    for k in ('flat','switch'))
    primary['pass']=all(primary[k] for k in ('statistical','within_budget','positive_by_rate'))
    family={k:dict(effects[k]) for k in ('greedy','clockplan','pending')}
    maximum=0.
    for rank,k in enumerate(sorted(family,key=lambda t:family[t]['p'])):
        maximum=max(maximum,min(1.,(len(family)-rank)*family[k]['p']))
        family[k]['holm']=maximum
        family[k]['positive_adjusted']=maximum<.05 and family[k]['diff']>0
    return dict(primary=primary,holm=family,groups=groups)


def audit_all(folder,params):
    seeds=range(9600,9632)
    allrows={}
    for seed in seeds:
        path=folder/str(seed)
        logs=json.loads((path/'cost.json').read_text())
        assert set(logs)=={'crest','ramp'}
        runs=json.loads((path/'measurements.json').read_text())
        xdr={z['run']:z for z in map(json.loads,(path/'verified.jsonl').read_text().splitlines())}
        assert len(xdr)==len(runs)==2
        order=['crest','ramp'] if seed%4<2 else ['ramp','crest']
        assert [r['mode'] for r in runs]==order
        for r in runs:
            assert r['seed']==seed
            mode,arm=r['mode'],r['arm']
            obs=xdr[f'trials/{seed}_{mode}_{arm}']
            allrows[seed,mode]=check_run(r,obs,logs[mode],params)
    return aggregate(allrows)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--json',action='store_true',help='output the complete numeric report')
    args=cli.parse_args()
    if not __debug__:
        raise SystemExit('Enable assertions for verification')
    info=audit_all(DATA,json.loads((BASE/'model.json').read_text()))
    if args.json:
        print(json.dumps(info,indent=2,allow_nan=False))
    else:
        print('Checked 64 evaluation runs, 6400 service ticks and 44800 retained decisions')
        for label,g in info['groups'].items():
            print(label,g['events'],'targets',g['hits'],'coverage (%)',g['coverage'])
        print('Primary',info['primary'])
        for key,val in info['holm'].items():
            print('Secondary',key,val)
