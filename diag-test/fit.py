"""Fit the service-time model and optimize its clock-only comparison on prior jobs."""
from pathlib import Path
from collections import Counter
import argparse
import json
import os
os.environ['OMP_NUM_THREADS'] = os.environ['OPENBLAS_NUM_THREADS'] = '1'

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from selector import MIN_AGE, MODEL, Picker, features, probability
from feed import slots, labels
from traffic8 import DEV, CELLS, plan

TABLES=Path(__file__).resolve().parent/'tables'
GRID=[(ms/1000.,slope) for ms in range(100,2501,20) for slope in (0.,-.5,.5)]


def read():
    """Never enumerate directories or fit on outside jobs."""
    for seed in DEV:
        data=json.loads((TABLES/str(seed)/'measurements.json').read_text())
        for run,(mode,arm) in zip(data,plan(seed),strict=True):
            assert (run['seed'],run['mode'],run['arm'])==(seed,mode,arm)
            yield samples(run)


def samples(run):
    events=labels(run)
    n=sum(pos for pos,_,_ in events.values())
    if not n:
        raise ValueError('empty denominator in development')
    streams=[]
    for rate,tick,pool in slots(run):
        truth={i for i,*_ in pool if events[i][0] and events[i][2]<=tick+.010<events[i][1]}
        streams.append((rate,tick,pool,truth))
    return run['seed'],CELLS[run['arm']][1],events,n,streams


def sweep(sample, grid=GRID):
    """Replay all fixed rules independently. Each sees only its unused candidates."""
    _,_,events,n,streams=sample
    count=len(grid)
    center,slope=np.asarray(grid,dtype=float).T[:,:,None]
    correct=np.zeros(count,dtype=int)
    used=np.zeros((count,max(events)+1),dtype=bool)
    rows=np.arange(count)
    for _,_,pool,truth in streams:
        if not pool:
            continue
        ids,age,nack,lead,_,_=np.array(pool,dtype=float)[::-1].T
        ids=ids.astype(int)
        delta=lead-center-slope*(age-.5)
        score=np.where(nack==1,1.,.01)/(1.+4.*delta*delta)
        immature=age<MIN_AGE
        # With no mature pair, the oldest available index beats the others.
        score[:,immature]=-1.-ids[immature]
        score[used[:,ids]]=-np.inf
        choice=ids[np.argmax(score,axis=1)]
        if np.any(used[rows,choice]):
            raise ValueError('every pair used in one development pool')
        used[rows,choice]=True
        correct+=np.fromiter((i in truth for i in choice),bool,count)
    return correct/n


def tune(samples):
    result={}
    for cap in (900,1000):
        curves=[sweep(s) for s in samples if s[1]==cap]
        avg=np.mean(curves,axis=0)
        chosen=int(np.argmax(avg))
        result[str(cap)]=list(GRID[chosen])
        print('Clock',cap,'lead and age slope',GRID[chosen],'mean training recall',avg[chosen])
    return result


def prepare(samples):
    rows=[]
    truth=[]
    residuals={'900':[],'1000':[]}
    for _,cap,events,_,stream in samples:
        seen=set()
        for _,tick,pool,positive in stream:
            for row in pool:
                i,age,_,lead,_,_=row
                if age<MIN_AGE:
                    continue
                rows.append(features(row,cap))
                truth.append(int(i in positive))
                if i in positive and i not in seen:
                    # Conditional first-receipt timing relative to the projected close.
                    residuals[str(cap)].append(events[i][1]-(tick+lead-age))
                    seen.add(i)
    return np.asarray(rows,dtype=float),np.asarray(truth,dtype=int),residuals


def export_tree(nodes,i=0):
    d=nodes[i]
    if d['is_leaf']:
        return float(d['value'])
    return [int(d['feature_idx']),float(d['num_threshold']),
            export_tree(nodes,d['left']),export_tree(nodes,d['right'])]


def train(samples, clock, check=True, variant="full"):
    x,y,times=prepare(samples)
    # Holding a feature constant makes it unavailable to the tree splitter.
    assert variant in ('timing','full')
    if variant=='timing':
        x[:,4:6]=0.
    model=HistGradientBoostingClassifier(max_iter=32,max_leaf_nodes=12,min_samples_leaf=150,
          max_depth=5,learning_rate=.14,l2_regularization=3,random_state=8,early_stopping=False)
    model.fit(x,y)
    residuals={}
    for k,v in times.items():
        ordered=sorted(v)
        residuals[k]=[ordered[int(len(v)*(j+.5)/200)] for j in range(200)]
    data=dict(variant=variant,trees=[export_tree(p[0].nodes) for p in model._predictors],
              offset=model._baseline_prediction.item(),clock=clock,residuals=residuals,
              streams=len(samples),pairs=sum(len(s[2]) for s in samples),
              events=sum(s[3] for s in samples),opportunities=int(len(y)),positive=int(y.sum()))
    if check:
        # Compare every training prediction with its portable representation.
        checkp=np.asarray([probability(xi,data) for xi in x])
        np.testing.assert_allclose(checkp,model.predict_proba(x)[:,1],atol=1e-12,rtol=1e-12)
        for s in samples:
            assert abs(replay(s,'fixed',data)-sweep(s,[clock[str(s[1])]])[0])<1e-12
    return data


def replay(s,method,data):
    _,cap,_,n,stream=s
    worker=Picker(method,cap,data)
    used=set()
    hits=0
    for rate,_,pool,positive in stream:
        legal=[r for r in pool if r[0] not in used]
        choice=worker.pick(legal,rate)
        if choice>=0:
            assert choice not in used
            hits+=choice in positive
            used.add(choice)
    return hits/n


def choose(samples):
    # Both streams of a development job stay in one fold. Do not use any
    # full-data tuning constant in the scoring or construction of a fold.
    dev_scores={}
    for variant in ('timing','full'):
        scores=[]
        for block in range(3):
            held=set(DEV[block*4:(block+1)*4])
            trainset=[s for s in samples if s[0] not in held]
            valset=[s for s in samples if s[0] in held]
            assert len(trainset)==16 and len(valset)==8
            # Picker('plan') does not use clock-only scores.
            fitted=train(trainset,{'900':[0.,0.],'1000':[0.,0.]},False,variant)
            scores.extend(replay(s,'plan',fitted) for s in valset)
        # Integer parts per billion give a deterministic tie rule.
        dev_scores[variant]=round(float(np.mean(scores))*1e9)
    print('Grouped validation, diagnostic recall x 1e9',dev_scores)
    return max(dev_scores,key=dev_scores.get),dev_scores


def final(samples):
    variant,details=choose(samples)
    model=train(samples,tune(samples),variant=variant)
    model['validation_ppb']=details
    return model


if __name__=='__main__':
    assert __debug__
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true',help='replace the fitted model')
    args=p.parse_args()
    data=list(read())
    assert Counter(s[0] for s in data)==dict.fromkeys(DEV,2)
    model=final(data)
    if args.write:
        MODEL.write_text(json.dumps(model,sort_keys=True,separators=(',',':'))+'\n')
    assert model==json.loads(MODEL.read_text())
    print('Exact fit reproduced', {k:v for k,v in model.items() if type(v)==int})
