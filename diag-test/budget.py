"""Charge the decision path independently of outcome scoring.

Wall time on the private ledger is not a replay CPU measurement. Only the
current candidate can be traced. The four dwell measurements are clipped at
capture, then decoded from a fixed-size byte buffer without the injector log.
"""
from pathlib import Path
from time import thread_time_ns
from random import Random
from statistics import median
from struct import Struct
import gc
import json
import os
import platform
from feed import slots
from selector import Picker, METHODS,load
from traffic8 import CELLS,TEST, RATES

PACK=Struct('<Id4II')
LIMIT_NS=250_000_000
STEP_NS=10_000_000
GUARD=STEP_NS/1e9
WIDTH=3200
MIN_US=200000
MISSING=2**32-1
BASE=Path(__file__).resolve().parent


def spans(p,stamp):
    return tuple(int(max(0.,min(stamp,p[k+1])-p[k])*1e6) for k in (0,1,5,6))


def code(us):
    v=max(us)
    return 1+us.index(v) if v>=MIN_US else 0


def once(r,name,model):
    """An executable 32-byte retained record per opportunity, one call per recording."""
    begin=thread_time_ns()
    picker=Picker(name,CELLS[r['arm']][1],model)
    used=set()
    store=bytearray(WIDTH)
    decisions=[]
    finish=[]
    maximum=0
    previous=begin
    for j,(hz,tick,available) in enumerate(slots(r)):
        pool=[x for x in available if x[0] not in used]
        i=picker.pick(pool,hz)
        stamp=tick+GUARD
        if i!=-1:
            assert i not in used and any(x[0]==i for x in pool)
            used.add(i)
            p=r['pairs'][i]
            times=spans(p,stamp)
            ack=int(p[3]<=tick)+int(p[8]<=tick)
        else:
            assert not pool
            times,ack=(0,0,0,0),0
        PACK.pack_into(store,32*j,i if i>=0 else MISSING,stamp,*times,ack)
        # Decode from retained evidence without the treatment log or outcome.
        rec=PACK.unpack_from(store,32*j)
        decisions.append((i,code(rec[2:6])))
        stop=thread_time_ns()
        maximum=max(maximum,stop-previous)
        previous=stop
        finish.append((stop-begin+999)//1000)
    duration=thread_time_ns()-begin
    return store,decisions,duration,maximum,finish


def flags(r):
    """A deliberately different, low-fidelity screen for the two known gates.

    Read each pair once at a fixed age. A byte at its index stores only a
    threshold flag per stage. This is not a timed full-record comparator.
    """
    start=thread_time_ns()
    store=bytearray(WIDTH)
    warm=RATES[r['mode']]*5
    for i in range(warm,len(r['pairs'])):
        p=r['pairs'][i]
        store[i-warm]=sum(1<<k for k,u in enumerate(spans(p,p[5]+.25)) if u>=MIN_US)
    return store,thread_time_ns()-start


def measure(r):
    model=load()
    group={}
    rng=Random(11471+r['seed']*3+int(r['mode']=='crest'))
    for k in range(3):
        methods=list(METHODS)+['flags']
        rng.shuffle(methods)
        for name in methods:
            if name=='flags':
                store,total=flags(r)
                choices=[]
                max_ns=0
                elapsed=[]
            else:
                store,choices,total,max_ns,elapsed=once(r,name,model)
            assert len(store)==WIDTH
            fields=dict(picks=[i for i,v in choices],hex=store.hex())
            out=group.setdefault(name,dict(**fields,cpu_ns=[],max_ns=[]))
            assert fields['picks']==out['picks'] and fields['hex']==out['hex']
            out['cpu_ns'].append(total)
            out['max_ns'].append(max_ns)
            out.setdefault('history',[]).append(elapsed)
    for info in group.values():
        info['elapsed_us']=info.pop('history')[info['cpu_ns'].index(median(info['cpu_ns']))]
    return group


def within(out):
    return (median(out['cpu_ns'])<=LIMIT_NS and median(out['max_ns'])<=STEP_NS
            and len(bytes.fromhex(out['hex']))==WIDTH)


def collect(seeds,path):
    assert __debug__
    cpu=None
    if hasattr(os,'sched_getaffinity'):
        cpu=min(os.sched_getaffinity(0))
        os.sched_setaffinity(0,{cpu})
    load()
    data={}
    print(platform.python_version(),platform.machine(), 'single logical CPU',cpu,flush=True)
    for seed in seeds:
        runs=json.loads((BASE/f'tables/{seed}/measurements.json').read_bytes())
        group={}
        for r in runs:
            gc.collect()
            gc.disable()
            try:
                group[r['mode']]=measure(r)
            finally:
                gc.enable()
        data[str(seed)]=group
        print(seed,'verified 3 repetitions',flush=True)
    path.mkdir(parents=True)
    for key,rows in data.items():
        d=path/key
        d.mkdir()
        (d/'cost.json').write_text(json.dumps(rows,separators=(',',':'))+'\n')


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.exists():
        raise FileExistsError('Select a fresh timing file')
    collect(TEST,args.output)
