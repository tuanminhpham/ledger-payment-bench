"""Causal policy input and isolated evaluator labels. Clocks use seconds."""
from bisect import bisect_left
from collections import deque
from traffic8 import CELLS, RATES, service, treatment


def slots(r):
    """At ticks, expose just the prefix, aggregate counts and ack count.

    Per-pair close projections, pressure and recent rate freeze at second entry.
    The updated ack count discloses neither the affected gate nor the late leg.
    """
    cap=CELLS[r['arm']][1]
    warm=RATES[r['mode']]*5
    pending=deque()
    cursor=0
    entries=[]
    for hz,tick in zip(service(r['seed'],r['mode']),r['ticks'],strict=True):
        while cursor<len(r['pairs']) and r['pairs'][cursor][5]<=tick:
            p=r['pairs'][cursor]
            b=p[5]
            entries.extend((p[0],b))
            if cursor>=warm and b>tick-1.:
                frames=[(t,n) for t,ready,n in r['frames'] if t<b-.100 and ready<=b]
                lead=min((t+(len(frames)-k)*cap/200-b for k,(t,n) in enumerate(frames)),default=cap/200)
                pressure=(len(entries)-sum(n for t,n in frames))/cap
                rate=(len(entries)-bisect_left(entries,b-.2))/.2
                pending.append((cursor,b,lead,pressure,rate))
            cursor+=1
        while pending and pending[0][1]<=tick-1.:
            pending.popleft()
        pool=[(i,tick-b,int(r['pairs'][i][3]<=tick)+int(r['pairs'][i][8]<=tick),lead,pressure,rate)
              for i,b,lead,pressure,rate in pending]
        yield hz,tick,pool


def receipts(r):
    numbers=sorted({p[j] for p in r['pairs'] for j in (4,9)})
    return dict(zip(numbers,(x[0] for x in r['frames']),strict=True))


def labels(r):
    """Training labels and scoring only. Never passed to a selector."""
    observed=receipts(r)
    result={}
    warm=RATES[r['mode']]*5
    for i,(p,(leg,stage,_)) in enumerate(zip(r['pairs'],treatment(r['seed'],r['mode']),strict=True)):
        if i<warm:
            continue
        a,b=observed[p[4]],observed[p[9]]
        late=[a>p[0]+5,b>p[5]+5]
        positive=bool(stage and late[leg] and not late[1-leg])
        when=p[5*leg+stage-1]+.2 if positive else float('inf')
        result[i]=(positive,min(a,b),when)
    return result
