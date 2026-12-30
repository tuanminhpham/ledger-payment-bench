"""Reproduce all service results and the interactive data from anonymous measurements."""
import argparse
from collections import Counter,defaultdict
import hashlib
import json
from math import sqrt
from pathlib import Path
from statistics import mean,stdev
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from scipy.stats import binomtest,t
from records import replay,verify_pairs
from service import METHODS
from trace_schedule import plan,SEEDS,RATES,schedule,per_second

BASE = Path(__file__).resolve().parent
TABLES = BASE/'tables'
DEMO = BASE.parent/'docs'/'trace'/'data.js'
FAMILY = [('flat','expiry'),('flat','static'),('switch','fixed'),('switch','expiry'),('switch','constant')]


def evaluate(events,windows):
    """Earliest expiring event first on contiguous windows. Cross-check by graph matching."""
    ids = sorted(events)
    matrix = np.zeros((len(ids), len(windows)), np.int8)
    for i,pair in enumerate(ids):
        allowed = [j for j,w in enumerate(windows) if pair in w]
        if allowed:
            assert len(allowed)==allowed[-1]-allowed[0]+1
            matrix[i,allowed]=1
    edges = {i:np.flatnonzero(row).tolist() for i,row in enumerate(matrix) if row.any()}
    unused = set(edges)
    for j in range(len(windows)):
        available = [i for i in unused if j in edges[i]]
        if available:
            unused.remove(min(available,key=lambda i:(edges[i][-1],i)))
    matched = len(edges)-len(unused)
    graph = maximum_bipartite_matching(csr_matrix(matrix),perm_type='column')
    assert matched == sum(x>=0 for x in graph)
    return len(edges),matched


def run(r,v):
    seed,mode,arm = r['seed'],r['mode'],r['arm']
    n = RATES[mode]*30
    warm = n//6
    assert r['accel']=='kvm' and min(r['links'])>=2 and r['agreement'][1]>r['agreement'][0]
    assert min(min(u) for u in r['traffic'])>0
    assert max(abs(a)+d/2 for a,d in r['clock'])<5e8
    assert r['diag']['seed']==seed and r['diag']['rate']==RATES[mode]
    assert all(r['diag'][k]==n for k in ('success','pending','attempts','included'))
    assert all(v[k]==n for k in ('sent','included','successful','unique_sources'))
    assert v['failed']==v['duplicates']==v['missing']==0
    assert replay(r)
    receipts = verify_pairs(r)
    times = schedule(seed,mode)[3]
    rates = per_second(seed,mode)
    end,events,high = {},set(),set()
    for i,(a,j,b,k) in enumerate(r['pairs']):
        if i<warm:
            continue
        end[i]=min(receipts[j],receipts[k])
        if (receipts[j]-a<=5) != (receipts[k]-b<=5):
            events.add(i)
            if rates[int(times[2*i+1])] >= 240:
                high.add(i)
    assert events, "No discordant pairs in stream"
    assert sum((receipts[j]-a<=5)+(receipts[k]-b<=5) for a,j,b,k in r['pairs'])==v['burst_within_5']+v['shuffle_within_5']
    counted = {m:Counter() for m in METHODS}
    timeline = {m:'' for m in METHODS}
    windows,selection,late,depth,occupied = [],[],[],[],0
    last = r['start']+10
    for rate,tick,pointer,snap,n0,n1,b0,b1,*picks in r['slots']:
        windows.append({i for i in events if i<=pointer and tick-1<r['pairs'][i][2]<=tick and snap<end[i]})
        selection.append((snap-tick)*1000)
        late.append((snap-last-1/rate)*1000)
        last=snap
        depth.append(b0+b1)
        occupied += int(b0+b1>0)
        for method,i in zip(METHODS,picks,strict=True):
            row=counted[method]
            timely = i>=0 and snap<end[i]
            hit = timely and i in events
            row['lost']+=int(i<0)
            row['stale']+=int(i>=0 and not timely)
            row['hit']+=int(hit)
            row['lead250']+=int(hit and end[i]-snap>=.250)
            row['high']+=int(hit and i in high)
            row['busy']+=int(hit and b0+b1>0)
            timeline[method]+=str(int(hit))
            if hit:
                assert i in windows[-1]
    eligible,matched = evaluate(events,windows)
    hits = {m:c['hit'] for m,c in counted.items()}
    assert max(hits.values())<=matched<=eligible<=len(events)
    return dict(seed=seed,mode=mode,arm=arm,events=len(events),eligible=eligible,matched=matched,
                hits=hits,timeline=timeline,high=len(high),counts=counted,occupied=occupied,
                payments=n,scored=n//3,span=last-r['start']-10,
                selection=selection,overhead=late,bytes=depth)


def diff(ds):
    n=len(ds)
    m=mean(ds)
    se=stdev(ds)/sqrt(n)
    width=float(t.ppf(.975,n-1))*se
    p=float(2*t.sf(abs(m)/se,n-1)) if se else (1. if m==0 else 0.)
    wins=sum(x>0 for x in ds)
    losses=sum(x<0 for x in ds)
    sign=float(binomtest(wins,wins+losses,.5).pvalue) if wins+losses else 1.
    return dict(diff=m,ci=[m-width,m+width],p=p,n=n,wins=wins,losses=losses,
                ties=n-wins-losses,sign=sign,loo=[(n*m-max(ds))/(n-1),(n*m-min(ds))/(n-1)])


def grouped(rows,field='hit',denom='events'):
    jobs = defaultdict(list)
    for r in rows:
        if r[denom]>0:
            jobs[r['seed']].append(r)
    assert jobs
    jobmeans = {m:[mean(100*r['counts'][m][field]/r[denom] for r in rr) for rr in jobs.values()]
                for m in METHODS}
    contrasts={m:diff([a-b for a,b in zip(jobmeans['learned'],jobmeans[m])]) for m in METHODS[1:]}
    return dict(jobs=len(jobs),runs=sum(map(len,jobs.values())),events=sum(r[denom] for r in rows),
                recall={m:mean(v) for m,v in jobmeans.items()},
                hits={m:sum(r['counts'][m][field] for r in rows) for m in METHODS},contrasts=contrasts)


def diagnostics(rows):
    out=grouped(rows)
    high=[]
    for seed in sorted(set(r['seed'] for r in rows)):
        both=[r for r in rows if r['seed']==seed]
        high.append(dict(seed=seed,high=sum(r['high'] for r in both),
                         counts={m:dict(high=sum(r['counts'][m]['high'] for r in both)) for m in METHODS}))
    out.update(peak=grouped(high,'high','high'),lead250=grouped(rows,'lead250'),busy=grouped(rows,'busy'),
        eligible=mean(100*r['eligible']/r['events'] for r in rows),
        ceiling=mean(100*r['matched']/r['events'] for r in rows),
        matched=sum(r['matched'] for r in rows),occupied=sum(r['occupied'] for r in rows),
        offered=len(rows)*100,
        duration=mean(r['span'] for r in rows),
        total={m:{key:sum(r['counts'][m][key] for r in rows) for key in rows[0]['counts'][m]} for m in METHODS},
        quantiles={k:np.percentile([v for r in rows for v in r[k]],[0,50,95,99,100]).tolist()
                   for k in ('bytes','selection','overhead')})
    return out


def summarize(rows):
    groups={m:grouped([r for r in rows if r['mode']==m]) for m in RATES}
    for name,var in [('flat',False),('switch',True)]:
        rr=[r for r in rows if r['mode'].endswith('var')==var]
        groups[name]=diagnostics(rr)
        for arm in 'AC':
            groups[name+arm]=grouped([r for r in rr if r['arm']==arm])
    primary=groups['flat']['contrasts']['fixed'].copy()
    primary['pass']=primary['ci'][0]>0 and primary['p']<.05 and all(groups[m]['contrasts']['fixed']['diff']>0 for m in ('spike','wave'))
    family={g+'-'+m:groups[g]['contrasts'][m] for g,m in FAMILY}
    adj=0.
    for rank,result in enumerate(sorted(family.values(),key=lambda q:q['p'])):
        adj=max(adj,min(1.,(5-rank)*result['p']))
        result.update(holm=adj,positive_adjusted=adj<.05 and result['diff']>0)
    return dict(primary=primary,holm=family,groups=groups)


def load(root):
    index = json.loads((root/'sources.json').read_text())
    assert [v['seed'] for v in index]==list(SEEDS)
    records=[]
    for meta in index:
        seed=meta['seed']
        folder=root/str(seed)
        assert set(meta['files'])=={'measurements.json','verified.jsonl'}
        for key,h in meta['files'].items():
            assert hashlib.sha256((folder/key).read_bytes()).hexdigest()==h
        runs=json.loads((folder/'measurements.json').read_text())
        checks={v['run']:v for v in map(json.loads,(folder/'verified.jsonl').read_text().splitlines())}
        assert len(checks)==len(runs)==4
        for r,(mode,arm) in zip(runs,plan(seed),strict=True):
            assert (r['mode'],r['arm'],r['seed'])==(mode,arm,seed)
            records.append(run(r,checks[f'trials/{seed}_{mode}_{arm}']))
    assert sum(r['payments'] for r in records)==672000
    assert sum(r['scored'] for r in records)==224000
    return records


def build(rows):
    fields='seed arm mode events hits timeline eligible matched'.split()
    page=dict(rows=[{k:r[k] for k in fields} for r in rows])
    return 'window.TRACE = '+json.dumps(page,allow_nan=False,separators=(',',':'))+';\n'


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--write',action='store_true',help='replace the generated results and demo data')
    opts=cli.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    rows=load(TABLES)
    info=summarize(rows)
    out=TABLES/'results.json'
    js=build(rows)
    if opts.write:
        out.write_text(json.dumps(info,allow_nan=False,indent=2)+'\n')
        DEMO.write_text(js)
    assert js==DEMO.read_text()
    def same(a,b):
        if isinstance(a,dict):
            assert a.keys()==b.keys()
            for k in a:
                same(a[k],b[k])
        elif isinstance(a,list):
            for x,y in zip(a,b,strict=True):
                same(x,y)
        elif type(a) is float:
            assert abs(a-b)<1e-9
        else:
            assert a==b
    same(info,json.loads(out.read_text()))
    print('Verified',len(rows),'runs,',len(rows)*100*len(METHODS),'online choices')
    print(json.dumps({k:info[k] for k in ('primary','holm')},indent=2))
