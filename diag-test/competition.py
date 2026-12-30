"""Post-design descriptive checks. No refit or candidate selection.

1. Holding the planner's remaining pool fixed, what would the greedy rule do?
2. Under the measured CPU consumed by the tuned clock, how many decisions
   fit without skipping ahead? The common envelope is known retrospectively.
"""
from collections import Counter
from statistics import mean
import json
from budget import BASE, METHODS, PACK, code, spans, GUARD
from feed import slots, receipts
from selector import Picker
from traffic8 import CELLS, RATES, TEST, treatment


def process(r,logs):
    choices=logs['plan']['picks']
    lookup={ix:j for j,ix in enumerate(choices) if ix>=0}
    c=Counter()
    when=receipts(r)
    trial=treatment(r['seed'],r['mode'])
    targets={}
    for i in range(RATES[r['mode']]*5,len(r['pairs'])):
        x=r['pairs'][i]
        leg,stage,_=trial[i]
        late=(when[x[4]]-x[0]>5,when[x[9]]-x[5]>5)
        if stage and late[leg] and not late[1-leg]:
            targets[i]=(leg*2+stage,min(when[x[4]],when[x[9]]))
    def hit(i,j):
        if i not in targets:
            return False
        value,first=targets[i]
        t=r['ticks'][j]+GUARD
        return t<first and code(spans(r['pairs'][i],t))==value
    c['targets']=len(targets)
    greedy=Picker('greedy',CELLS[r['arm']][1])
    used=set()
    deferred=set()
    for j,(hz,tick,available) in enumerate(slots(r)):
        pool=[v for v in available if v[0] not in used]
        c['ticks']+=1
        c['competition']+=int(len(pool)>1)
        c['candidates']+=len(pool)
        pick=choices[j]
        local=greedy.pick(pool,hz)
        if pick!=local:
            c['changed']+=1
            deferred.add(local)
            c['planner_now']+=hit(pick,j)
            c['greedy_now']+=hit(local,j)
            c['later_selections']+=local in lookup
            c['later_hits']+=local in lookup and hit(local,lookup[local])
        used.add(pick)
    c['unique_deferred']=len(deferred)
    c['unique_served']=len(deferred.intersection(lookup))
    c['unique_hits']=sum(hit(k,lookup[k]) for k in deferred.intersection(lookup))
    budget=logs['fixed']['elapsed_us'][-1]
    series={}
    for name in METHODS:
        o=logs[name]
        hits=[i for j,i in enumerate(o['picks']) if hit(i,j)]
        series[name]=set(hits)
        assert len(hits)==len(series[name])
        slots_left=sum(x<=budget for x in o['elapsed_us'])
        c[name+'_slots']=slots_left
        c[name+'_prefix']=sum(hit(i,j) for j,i in enumerate(o['picks'][:slots_left]))
    for name in ('fixed','greedy','clockplan'):
        c[name+'_plan_only']=len(series['plan']-series[name])
        c[name+'_other_only']=len(series[name]-series['plan'])
        c[name+'_both']=len(series[name]&series['plan'])
    return c


if __name__=='__main__':
    assert __debug__
    per=[]
    for seed in TEST:
        p=BASE/'tables'/str(seed)
        raw=json.loads((p/'measurements.json').read_text())
        logs=json.loads((p/'cost.json').read_text())
        for r in raw:
            per.append(process(r,logs[r['mode']]))
    assert len(per)==64
    out=sum(per,Counter())
    for m in METHODS:
        out[m+'_pct']=mean(100*c[m+'_prefix']/c['targets'] for c in per)
    aggregate=json.loads((BASE/'results.json').read_text())['slices']['all']
    assert aggregate['events']==out['targets']
    for m in ('fixed','greedy','clockplan'):
        assert aggregate['plan']['correct']==out[m+'_plan_only']+out[m+'_both']
        assert aggregate[m]['correct']==out[m+'_other_only']+out[m+'_both']
    assert out['fixed_slots']==6400
    data=json.dumps(dict(out),indent=2,sort_keys=True)
    (BASE/'competition.json').write_text(data+'\n')
    print(data)
