"""Causal pair selection at a metered trace worker. Runtime needs only Python.

One row = (pair id, age in seconds, acknowledgement count, projected lead
at entry, outstanding share, recent entry rate). No stage logs are inputs.
"""
from bisect import bisect_right
from functools import lru_cache
from math import exp
from pathlib import Path
import json

MODEL = Path(__file__).with_name('model.json')
METHODS = ('plan', 'greedy', 'fixed', 'clockplan', 'oldest', 'newest', 'pending')
MIN_AGE = .21


@lru_cache(maxsize=1)
def load():
    """Read once per benchmark process. No stream-specific state is retained."""
    return json.loads(MODEL.read_bytes())


def features(row, cap):
    _,age,nack,lead,pressure,rate = row
    # Two projections measure time to a close at entry and at selection.
    return (age,nack,lead,lead-age,pressure,rate,cap)


def probability(x, model):
    raw = model['offset']
    for tree in model['trees']:
        node = tree
        while isinstance(node,list):
            node = node[2] if x[node[0]] <= node[1] else node[3]
        raw += node
    return 1./(1.+exp(-raw))


def clock(row, tuning):
    """Clock-only peak and optional linear correction by elapsed age."""
    _,age,nack,lead,_,_ = row
    target,slope = tuning
    delta = lead-target-slope*(age-.5)
    return (1. if nack == 1 else .01) / (1. + 4.*delta*delta)


def assignment(columns):
    """Exact three-slot matching. Tuples in each column are (value, id).

    An assigned pair outside the leading three would leave a higher ranked
    alternative unused, because only two other slots exist. Keep three
    candidates per column. Break objective ties by immediate reward and id.
    """
    a,b,c = (sorted(col, reverse=True)[:3] for col in columns)
    # Different negative ids allow independent vacancies in the future.
    b.append((0., -2))
    c.append((0., -3))
    if not a:
        return -1
    return max((v+w+x, v, i) for v,i in a for w,j in b if i!=j
                for x,k in c if k!=i and k!=j)[2]


def staged(ranked, hz, residuals):
    """Weight delayed capture by estimated chance the first receipt is still ahead."""
    columns = [[], [], []]
    period = 1./hz
    size = len(residuals)
    for score,i,age,lead in ranked:
        columns[0].append((score,i))
        if age+period >= 1.:
            continue
        offset = age-lead+.010
        alive = size-bisect_right(residuals,offset)
        if not alive:
            continue
        for k in (1,2):
            lag = k*period
            if age+lag >= 1.:
                break
            surviving = size-bisect_right(residuals,offset+lag)
            if not surviving:
                break
            columns[k].append((score * (surviving/alive), i))
    return assignment(columns)


class Picker:
    """The caller removes past picks from the pool separately for each method."""
    def __init__(self,name,cap,model=None):
        if name not in METHODS or cap not in (900,1000):
            raise ValueError("unknown method or ledger cap")
        self.name=name
        self.cap=cap
        self.model=load() if model is None else model
        self.tuning=self.model['clock'][str(cap)]
        self.residuals=self.model['residuals'][str(cap)]

    def pick(self,pool,hz):
        if not pool:
            return -1
        # All methods allow time to observe a 200 ms dwell. Take the oldest
        # pair when none has matured. Ties elsewhere favor the larger index.
        ready = [x for x in pool if x[1] >= MIN_AGE]
        if not ready or self.name=='oldest':
            return min(x[0] for x in pool)
        if self.name=='newest':
            return max(x[0] for x in ready)
        if self.name=='pending':
            return max((int(x[2]==1),x[1],x[0]) for x in ready)[2]
        if self.name in ('fixed','clockplan'):
            ranked=[(clock(x,self.tuning),x[0],x[1],x[3]) for x in ready]
        else:
            ranked=[(probability(features(x,self.cap),self.model),x[0],x[1],x[3])
                    for x in ready]
        if self.name in ('plan','clockplan'):
            return staged(ranked,hz,self.residuals)
        return max(ranked)[1]
