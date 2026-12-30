"""Check all streaming actions independently. Use python3 -B audit.py.

Reads only the tabular archives and frozen parameters. No imports from the
benchmark package. Rebuilds score vectors, quota, timings and paired tests.
"""
import csv
import io
import json
import sys
import zipfile
from itertools import product
from pathlib import Path

import numpy as np
from scipy.special import expit
from scipy.stats import binomtest, sem, t

if not __debug__:
    raise RuntimeError("Run with assertions enabled.")
base = Path(__file__).resolve().parent
tables = base / "tables"
params = json.loads((base / "model.json").read_bytes())
seeds = list(range(7100, 7112))
profiles = ("steady", "surge")
methods = ["phase", "grid", "logit", "boost", "clock", "boost100", "grid100"]
methods.extend(["pace","pacephase","pacegrid","slope","rule"])
policies=json.loads((base/"pacing.json").read_bytes())
m_has = {m:i for i,m in enumerate(methods)}
labels = list(product(seeds, profiles, "AC"))
n_checks = 0


def eq(a, b, label=None):
    global n_checks
    n_checks += 1
    if isinstance(a, dict):
        for k,v in a.items():
            eq(v, b[k], k)
    elif a is None or b is None:
        assert a is b, (label,a,b)
    elif isinstance(a, (np.ndarray, np.number, tuple, list, int, float)):
        assert np.allclose(a, b, atol=1e-8, rtol=1e-11), (label,a,b)
    else:
        assert a == b, (label,a,b)


def read_csv(folder):
    with zipfile.ZipFile(folder/"attempts.csv.zip") as archive:
        return list(csv.DictReader(io.StringIO(archive.read("attempts.csv").decode("utf-8"))))


def quant(v):
    # Nearest-rank, independent NumPy routine.
    a,b,c = np.percentile(v,[50,95,99],method="inverted_cdf")
    return dict(p50=a,p95=b,p99=c)


def contrast(d, ids):
    d = np.asarray(d,dtype=float)
    n = d.size
    positive = np.count_nonzero(d>1e-12)
    negative = np.count_nonzero(d< -1e-12)
    used = positive + negative
    sig = binomtest(positive, used, .5, alternative='two-sided').pvalue if used else (1. if n else None)
    ci = None
    if n>1:
        q = t.ppf([.025,.975], n-1)
        ci = d.mean()+q*sem(d)
    return dict(mean=d.mean() if n else None, ci=ci, deltas=d, seeds=ids,
                sign_p=sig, wins=positive, losses=negative, ties=n-used)


def reconstruct(sent, measures, frame_records, cap):
    # At each dispatch, how large is the prefix of complete, decoded frames?
    t_observed, ready, counts = np.array(frame_records).T
    assert np.all(np.diff(t_observed)>0) and np.all(np.diff(ready)>=0) and np.all(ready>=t_observed)
    inds = np.asarray([d['index'] for d in measures])
    dispatch = sent[inds]
    eligible = (t_observed < dispatch[:,None] - .1) & (ready <= dispatch[:,None])
    complete = eligible.astype(int) @ counts
    recorded = np.asarray([d["completed"] for d in measures])
    np.testing.assert_array_equal(complete,recorded)
    visible = (eligible*t_observed).max(axis=1)
    last = np.maximum(sent[0],visible)
    np.testing.assert_array_equal(last,[d["frame_t"] for d in measures])
    np.testing.assert_array_equal(visible,[d["visible"] for d in measures])
    lag = dispatch-last
    period = cap/200
    phi = lag/period
    backlog = (inds+1-complete)/cap
    inherited = (sent.searchsorted(last,side='right')-complete)/cap
    angle = 2*np.pi*phi
    X = np.stack((
        np.full(len(inds),period),phi,backlog,inherited,
        (inds+1-sent.searchsorted(dispatch-1))/200,
        np.minimum(dispatch-sent[inds-1],.05),lag,lag+5-2*period,
        backlog*cap/np.maximum(1,inds+1-sent.searchsorted(dispatch-period)),
        phi*inherited,lag-period,np.cos(angle),np.sin(angle),np.cos(angle*2),np.sin(angle*2)
    ),axis=1)
    phase_id=np.floor(phi*20).astype(int).clip(0,23)+int(cap==900)*24
    grid_id=5*phase_id+np.searchsorted([.75,.9,1,1.1],backlog,side="right")
    table=np.asarray(params["grid"])[grid_id]
    phase=np.asarray(params["phase"])[phase_id]
    F=np.clip(X,params["lo"],params["hi"])
    logits=expit(params['intercept']+((F-params['means'])/params['scales'])@params['weights'])
    def predict(tree,node):
        vals=tree[node]
        if len(vals)==1:
            return vals[0]
        var,cut,left,right=vals
        return np.where(F[:,var]>cut,predict(tree,right),predict(tree,left))
    boosted=expit(params['offset']+sum(predict(tree,0) for tree in params["trees"]))
    periodic=(np.arange(1,len(inds)+1)%10==0).astype(float)
    predicted = np.array([phase,table,logits,boosted,periodic,boosted,table])
    scores = np.array([[d["scores"][k] for d in measures] for k in methods])
    N=len(inds)
    j=np.arange(1,N+1)
    spent=np.asarray([[d['alerts'][k] for d in measures] for k in methods],dtype=int)
    before=j//10-np.cumsum(spent,axis=1)+spent
    cal=f"{cap}/{N//10}"
    def decision(name):
        b=before[m_has[name]]
        if name in ("slope","rule"):
            c,decline=policies[name][cal]
            return np.round(boosted,12)>=c+decline*(5-b)
        src={"pace":np.round(boosted,12),"pacegrid":table,"pacephase":phase}[name]
        V=np.column_stack([X[:,:5],src,b,j%10,np.minimum(N-j,100)])
        def leaf(t,idx=0):
            v=t[idx]
            if len(v)==1:return v[0]
            k,d,l,r=v
            return np.where(V[:,int(k)]<=d,leaf(t,l),leaf(t,r))
        model=policies[name]
        p=model["base"]+sum(leaf(t) for t in model["trees"])
        return (p>=0)&(b>0)
    predicted=np.vstack([predicted]+[decision(m) for m in methods[7:]])
    np.testing.assert_allclose(predicted,scores,atol=1.1e-11,rtol=0)
    return scores


def verify_run(name, payments, decisions, net, summary):
    seed,profile,arm=name
    cap = {'A':1000,'C':900}[arm]
    n = {'steady':3000,'surge':5400}[profile]
    payments.sort(key=lambda r:int(r['index']))
    assert len(payments)==n and len(decisions)==n//3
    assert all(int(r['index'])==i and int(r["ms"])==cap*5 and int(r["cap"])==cap
               and r["result"]=="0" and r["status"]=="PENDING" for i,r in enumerate(payments))
    # Index decisions by planned second dispatch for each eligible pair.
    planned=np.asarray([float(r['planned']) for r in payments])
    assert np.all(np.diff(planned)>0)
    first_second=planned[0]
    trigger=np.arange(n//3+1,n,2)
    # Exactly 10 planned seconds omitted, not 10 s of wall time.
    assert 9.96 < planned[n//3]-first_second < 10.04
    assert list(trigger)==[d["index"] for d in decisions]
    dispatch=np.asarray([float(r["sent"]) for r in payments])
    assert np.all(dispatch>=planned-1e-7) and np.all(dispatch[1:]>dispatch[:-1])
    np.testing.assert_array_equal(dispatch[trigger],[r['sent'] for r in decisions])
    receipt=np.asarray([float(r["observed"]) for r in payments])
    assert np.all(receipt>dispatch)
    frame_ts,counts=np.unique(receipt,return_counts=True)
    np.testing.assert_array_equal(frame_ts,[row[0] for row in net["frames"]])
    np.testing.assert_array_equal(counts,[row[2] for row in net["frames"]])
    assert counts.max()<=cap
    scores=reconstruct(dispatch,decisions,net['frames'],cap)
    ledger=np.asarray([int(x["ledger"]) for x in payments])
    assert np.all(ledger>net['pre']['seq']) and np.all(ledger<=net['post']['seq'])
    assert (np.unique(ledger).size==frame_ts.size)
    on_time=receipt<=dispatch+5.
    np.testing.assert_array_equal(on_time,[int(r['hit']) for r in payments])
    status=on_time.reshape(-1,2).sum(axis=1)
    split=(ledger[::2]!=ledger[1::2])
    mismatched=(status==1)
    events=mismatched[-len(trigger):]
    assert np.array_equal(events,on_time[trigger-1]^on_time[trigger])
    closes=(status==0)
    both_on=(status==2)
    received_min=receipt.reshape(-1,2).min(axis=1)[-len(trigger):]
    begin=np.asarray([d['begin'] for d in decisions])
    end=np.asarray([d['end'] for d in decisions])
    assert np.all(begin>=dispatch[trigger]) and np.all(end>=begin)
    assert np.all(end[:-1]<=dispatch[trigger[:-1]+1])
    lead=1000*(received_min-end)
    timings=dict(lead=lead,dispatch_to_decision=1000*(end-dispatch[trigger]),
                 compute=1000*(end-begin))
    r=dict(attempts=n,pairs=n//2,on_time=on_time.sum(),splits=split.sum(),
           both_late=closes.sum(),discordant=mismatched.sum(),both_timely=both_on.sum(),
           on_time_pct=on_time.mean()*100,split_pct=split.mean()*100,both_late_pct=100*closes.mean(),
           discordant_pct=100*mismatched.mean(),both_timely_pct=100*both_on.mean(),
           scored=len(events),events=events.sum(),before_receipt=np.count_nonzero(lead>0),
           before_receipt_pct=100*(lead>0).mean())
    eq(r,summary)
    eq({k:quant(v) for k,v in timings.items()},summary['timing_ms'])
    assert set(summary['methods'])==set(methods)
    # Vectorized prefix limits, spend eligibility, and threshold matrix.
    flags=np.asarray([[d["alerts"][k] for d in decisions] for k in methods],dtype=bool)
    credits=np.asarray([[d["credits"][k] for d in decisions] for k in methods])
    j=np.arange(1,len(trigger)+1)
    earned=j//10
    used=np.cumsum(flags,axis=1)
    prior=earned-used+flags
    caps=np.asarray([10,10,10,10,10,100,100,10,10,10,10,10])[:,None]
    expect=earned-used
    assert np.all(credits==expect) and np.all(credits>=0) and np.all(prior<=caps)
    assert np.all(credits[:,-1]==0) and np.all(flags.sum(axis=1)==len(events)//10)
    assert np.all(flags[4]==(j%10==0))
    thresholds=np.array([params['thresholds'][str(cap)].get(m,.5) for m in methods])[:,None]
    high=scores>=thresholds
    at_end=(len(events)-j < len(events)//10 - used+flags)
    expiry=(prior==caps)&((j+1)%10==0)
    np.testing.assert_array_equal(flags,(prior>0)&(high|expiry|at_end))
    out={}
    leads={}
    for i,k in enumerate(methods):
        selected=flags[i]
        below=selected&(~high[i])
        positive=selected&events
        alerts=selected.sum()
        leads[k]=lead[selected]
        actual=dict(alerts=alerts,tp=positive.sum(),fp=(selected&~events).sum(),
                    fn=(events&~selected).sum(),before_receipt=(lead[selected]>0).sum(),
                    tp_before=(lead[positive]>0).sum(), forced=below.sum(),
                    forced_expiry=(below&expiry[i]).sum(),forced_drain=(below&~expiry[i]).sum(),
                    forced_tp=(below&events).sum())
        eq(actual,summary['methods'][k])
        actual['recall_pct']=100*selected[events].mean() if events.any() else None
        actual['early_recall_pct']=100*(selected&(lead>0))[events].mean() if events.any() else None
        actual['precision_pct']=100*events[selected].mean()
        eq({**actual,'forced_pct':100*below[selected].mean(),
            'lead_ms':quant(leads[k]),'before_receipt_pct':100*(leads[k]>0).mean()},
            summary['methods'][k])
        out[k]=actual
    return r,out,timings,leads


def check_group(scope,names,raw,est,report):
    rows=[name for name in names if scope=='all' or scope in name]
    good=[s for s in seeds if all(raw[name]['events']>0 for name in rows if name[0]==s)]
    events=sum(raw[name]['events'] for name in rows)
    eq(dict(seeds=seeds,valid_seeds=good,scored=sum(raw[x]['scored'] for x in rows),events=events),report)
    pooled={}
    for k in methods:
        metrics=[est[x][k] for x in rows]
        counts={key:sum(r[key] for r in metrics) for key in metrics[0] if not key.endswith("pct")}
        recalls=[est[x][k]["recall_pct"] for x in rows if x[0] in good]
        block=(np.asarray(recalls).reshape(len(good),-1).mean(axis=1) if good else np.array([]))
        pooled[k]=np.array([est[x][k]["early_recall_pct"] for x in rows if x[0] in good]).reshape(len(good),-1).mean(axis=1)
        eq({**counts,
            "recall_pct":block.mean() if good else None,
            "precision_pct":np.mean([m['precision_pct'] for m in metrics]),
            "pooled_recall_pct":100*counts['tp']/events if events else None,
            "pooled_precision_pct":100*counts['tp']/counts['alerts'],
            "early_recall_pct":pooled[k].mean(),"pooled_early_recall_pct":100*counts['tp_before']/events if events else None,
            "forced_pct":100*counts['forced']/counts['alerts'],
            "before_receipt_pct":100*counts['before_receipt']/counts['alerts']},report['methods'][k])
    compare={}
    for comparator in [m for m in methods if m!="pace"]:
        diff=pooled["pace"]-pooled[comparator]
        compare[comparator]=contrast(diff,good)
    eq(compare,report['comparisons'])
    for key,a,b in [('secondary_comparison','boost100','grid100'),
                    ('boost_capacity_change','boost100','boost'),
                    ('grid_capacity_change','grid100','grid')]:
        eq(contrast(pooled[a]-pooled[b],good),report[key])
    return compare


def main():
    summary=json.loads((tables/'summary.json').read_bytes())
    runs={(r['seed'],r['mode'],r['arm']):r for r in summary['runs']}
    assert len(summary['runs'])==len(runs)==48 and sorted(runs)==labels
    hashes=set()
    bootsets=set()
    raw,est,timing,leads={},{},{},{}
    for seed in seeds:
        folder=tables/str(seed)
        payments=read_csv(folder)
        with zipfile.ZipFile(folder/'decisions.jsonl.zip') as archive:
            decisions=list(map(json.loads,archive.read('decisions.jsonl').splitlines()))
        assert len(payments)==16800 and len(decisions)==5600
        hashes.update(row['txhash'] for row in payments)
        network=list(map(json.loads,(folder/'network.jsonl').read_bytes().splitlines()))
        assert len(network)==4 and len({tuple(n['boots']) for n in network})==1
        for n in network:
            assert n['seed']==seed and len(set(n['boots']))==3
            assert n['acceleration'] in ('tcg','kvm') and np.min(n['traffic'])>0
            assert n['pre']['hash']!=n['post']['hash'] and n['pre']['seq']<n['post']['seq']
            for x in ('pre','post'):
                stage=n[x]
                assert stage['nodes']==7 and stage['hash'] and len(stage['remote'])>=2
                assert all(i%2!=j%2 and 0<=i<=3 and 0<=j<=3 for i,j in stage['remote'])
            bootsets.update(n['boots'])
            name=seed,n['mode'],n['arm']
            assert name in runs and name not in raw
            matches=lambda x:(int(x['seed']),x['mode'],x['arm'])==name
            batch=list(filter(matches,payments))
            online=list(filter(matches,decisions))
            raw[name],est[name],timing[name],leads[name]=verify_run(name,batch,online,n,runs[name])
    assert len(hashes)==201600 and len(bootsets)==36
    assert sorted(raw)==labels
    print("Verified 48 runs, 36 distinct boot digests, 201600 hashes, 67200 decisions and 806400 alert choices.")
    totals={k:sum(x[k] for x in raw.values()) for k in next(iter(raw.values())) if not k.endswith('_pct')}
    totals['review_slots_per_method']=6720
    totals['before_receipt_pct']=100*totals['before_receipt']/totals['scored']
    eq(totals,summary['totals'])
    eq({k:quant(np.concatenate([timing[id][k] for id in labels]))
        for k in ('lead','compute','dispatch_to_decision')},summary['timing_ms'])
    eq({m:quant(np.concatenate([leads[id][m] for id in labels]))
        for m in methods},summary['alert_lead_ms'])
    for mode in profiles:
        a=[raw[s,mode,"A"] for s in seeds]
        c=[raw[s,mode,"C"] for s in seeds]
        diffs={metric:np.array([x[metric] for x in c])-np.array([x[metric] for x in a])
               for metric in ("on_time_pct","split_pct","discordant_pct","both_late_pct","both_timely_pct")}
        eq({key:contrast(v,seeds) for key,v in diffs.items()},summary['payments'][mode]['effects'])
        both=(diffs["discordant_pct"]>0)&(diffs["both_late_pct"]<0)
        eq(np.asarray(seeds)[both],summary["payments"][mode]["tradeoff_seeds"])
    differences={tag:check_group(tag,labels,raw,est,summary['groups'][tag])
                 for tag in ('all','steady','surge','A','C')}
    empty=[list(x) for x in labels if not raw[x]['events']]
    assert empty==summary['no_event_runs']
    gate=not empty and all(differences["all"][k]["ci"][0]>0 and
         all(differences[x][k]['mean']>0 for x in ("A","C","steady","surge"))
         for k in ("grid","phase","slope","rule","boost"))
    assert bool(gate)==summary['passed']
    print("Validated",67200*len(methods),"actions and",n_checks,"comparisons. Gate",gate)

if __name__ == "__main__":main()
