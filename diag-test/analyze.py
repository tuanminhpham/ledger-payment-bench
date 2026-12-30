"""Build the replay results and explorer from verified numeric records.

Run with assertions enabled. The separate check8 implementation recalculates
the decisions, traces, matching and statistical tests from scratch.
"""
import json
import sys
from collections import Counter
from statistics import mean, median
import numpy as np
from scipy import stats
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import maximum_bipartite_matching
from budget import BASE, PACK, METHODS, MISSING, code, spans, flags, within, GUARD
from traffic8 import RATES, TEST, service, treatment, per_second, schedule
from export import verify
sys.path.insert(0, str(BASE.parent/'tools'))
from diag_example import example


def score(r, logs):
    seed, mode = r['seed'], r['mode']
    arrivals = verify(r)
    warm = RATES[mode]*5
    rates = per_second(seed,mode)
    planned = schedule(seed,mode)[3]
    trials = treatment(seed,mode)
    pairs = r['pairs']
    info = {}
    count = Counter()
    edges = []
    for i in range(warm,len(pairs)):
        p = pairs[i]
        side, gate, delay = trials[i]
        x, y = arrivals[p[4]], arrivals[p[9]]
        late = (x>p[0]+5, y>p[5]+5)
        discordant = late[0]!=late[1]
        positive = bool(gate and discordant and late[side])
        truth = 2*side+gate if gate else 0
        peak = rates[int(planned[2*i+1])] >= 240
        info[i] = positive, truth, min(x,y), discordant, peak
        count['sham'] += int(not gate)
        count['sham_events'] += int(not gate and discordant and late[side])
        count['sham_discordant'] += int(not gate and discordant)
        count['discordant'] += int(discordant)
        if positive:
            count['events'] += 1
            count['peak'] += int(peak)
            count['admission' if gate==1 else 'forwarding'] += 1
            edges.append([tick-1<p[5]<=tick and tick+GUARD<min(x,y) and
                          code(spans(p,tick+GUARD))==truth for tick in r['ticks']])
    assert count['events'] and count['sham'] and len(info)>count['sham']
    count['reachable'] = sum(any(row) for row in edges)
    bound = int((maximum_bipartite_matching(csr_matrix(edges),perm_type='column')>=0).sum())
    diag = {}
    detail = {'eligible':len(info),**count,'matched':bound,
              'effect':100*(count['events']/(len(info)-count['sham'])-count['sham_events']/count['sham'])}
    selected = None
    assert set(logs)==set(METHODS)|{'flags'}
    for name in (*METHODS,'flags'):
        entry = logs[name]
        raw = bytes.fromhex(entry['hex'])
        t = median(entry['cpu_ns'])/1e6
        u = median(entry['max_ns'])/1e6
        c = Counter(tight_hits=0,peak_hits=0)
        seen = set()
        line = []
        if name=='flags':
            assert raw==flags(r)[0]
            records = [(i,pairs[i][5]+.25,v.bit_length() if v and v&(v-1)==0 else 0)
                       for i,v in zip(info,raw)]
        else:
            records = [(i,stamp,code(pack[:4])) for i,stamp,*pack in PACK.iter_unpack(raw)]
            assert [i if i!=MISSING else -1 for i,stamp,call in records]==entry['picks']
        for j,(i,stamp,call) in enumerate(records):
            tight = name!='flags' and entry['elapsed_us'][j]<=25000
            c['tight_slots'] += tight
            if i==MISSING:
                line.append('0')
                continue
            assert i not in seen
            seen.add(i)
            target,truth,first,discordant,peak = info[i]
            mark = '6' if target else '1'
            c['selected_targets'] += target
            c['selected_disagreements'] += discordant
            if stamp<first:
                c['early_disagreements'] += discordant
                c['early_targets'] += target
                if call:
                    c['calls'] += 1
                    if not truth:
                        c['sham_calls'] += 1
                        if discordant:
                            mark='5'
                    elif call!=truth:
                        c['wrong_any'] += 1
                        if target:
                            mark='4'
                    else:
                        c['correct_hold'] += 1
                        if target:
                            c['peak_hits'] += peak
                            c['tight_hits'] += tight
                            mark='2' if call%2 else '3'
                            if name=='plan' and selected is None:
                                selected=example(r,i,stamp)
                elif target:
                    c['abstain_targets'] += 1
            elif target:
                c['late_targets'] += 1
            line.append(mark)
        correct = line.count('2')+line.count('3')
        assert name=='flags' or correct<=bound
        assert c['selected_targets']==correct+line.count('4')+line.count('6')
        out = dict(correct=correct,wrong=line.count('4'),false=line.count('5'),
                   ms=t,maxms=u,used=len(raw),timeline=''.join(line))
        detail[name] = {**c,**{k:v for k,v in out.items() if k!='timeline'},
                        'admission':line.count('2'),'forwarding':line.count('3'),
                        'violation':int(not within(entry)),'max_raw':max(entry['max_ns'])/1e6}
        if name=='flags':
            screen = dict(correct=correct,ms=t,used=len(raw))
        else:
            diag[name]=out
    js = dict(seed=seed,mode=mode,arm=r['arm'],variable=service(seed,mode)[0]!=5,
              events=count['events'],admission=count['admission'],forwarding=count['forwarding'],
              discordant=count['discordant'],matched=bound,screen=screen,example=selected,results=diag)
    return js,detail


def contrast(x):
    n=len(x)
    d=mean(x)
    lo,hi=stats.t.interval(.95,n-1,loc=d,scale=stats.sem(x))
    w=sum(v>0 for v in x)
    l=sum(v<0 for v in x)
    return dict(diff=d,ci=[float(lo),float(hi)],p=float(stats.ttest_1samp(x,0).pvalue),
                wins=w,losses=l,ties=n-w-l,sign=stats.binomtest(w,w+l).pvalue if w+l else 1.,
                loo=[(sum(x)-v)/(n-1) for v in (max(x),min(x))])


def analyze():
    from check8 import audit_all
    assert __debug__
    rows=[]
    dims=[]
    for seed in TEST:
        folder=BASE/'tables'/str(seed)
        logs=json.loads((folder/'cost.json').read_text())
        for r in json.loads((folder/'measurements.json').read_text()):
            js,c=score(r,logs[r['mode']])
            rows.append(js)
            dims.append(c)
    assert len(rows)==64
    stats_out={}
    for label,test in [('all',lambda r:True),('crest',lambda r:r['mode']=='crest'),
                       ('ramp',lambda r:r['mode']=='ramp'),('flat',lambda r:not r['variable']),
                       ('switch',lambda r:r['variable']),('A',lambda r:r['arm']=='A'),
                       ('C',lambda r:r['arm']=='C')]:
        byjob={}
        for js,c in zip(rows,dims):
            if test(js):
                byjob.setdefault(js['seed'],[]).append(c)
        group=sum(byjob.values(),[])
        assert len({len(q) for q in byjob.values()})==1
        def paired_means(fn):
            return [mean(fn(r) for r in job) for job in byjob.values()]
        info={k:sum(c.get(k,0) for c in group) for k in
              ('events','admission','forwarding','eligible','discordant','sham','sham_discordant',
               'sham_events','peak','matched','reachable')}
        info['effect']=contrast(paired_means(lambda r:r['effect']))
        info['individual']=mean(paired_means(lambda r:100*r['reachable']/r['events']))
        info['ceiling']=mean(paired_means(lambda r:100*r['matched']/r['events']))
        for m in (*METHODS,'flags'):
            z=Counter()
            for c in group:
                z.update(c[m])
            for field in ('ms','maxms','max_raw','used'):
                del z[field]
            z['mean_recall']=mean(paired_means(lambda r:100*r[m]['correct']/r['events']))
            z['median_ms']=median(c[m]['ms'] for c in group)
            z['largest_ms']=max(c[m]['ms'] for c in group)
            z['peak_ms']=max(c[m]['maxms'] for c in group)
            z['peak_raw_ms']=max(c[m]['max_raw'] for c in group)
            if m!='flags':
                z['tight']=mean(paired_means(lambda r:100*r[m]['tight_hits']/r['events']))
                if m!='plan':
                    z['contrast']=contrast(paired_means(lambda r:100*(r['plan']['correct']-r[m]['correct'])/r['events']))
            info[m]=dict(z)
        stats_out[label]=info
    # The original monitor timer ends after writing the flags. Supplement it
    # with a separate benchmark that also decodes a decision from each byte.
    import subprocess
    charge=BASE/'screen-cost.json'
    if not charge.exists():
        subprocess.run([sys.executable,str(BASE/'screen_check.py'),'--write',str(charge)],check=True)
    supplement=json.loads(charge.read_text())
    for row,observed in zip(rows,supplement['streams'],strict=True):
        assert row['seed']==observed['seed'] and row['mode']==observed['mode']
        row['screen']['ms']=observed['median_ns']/1e6
    numeric=audit_all(BASE/'tables',json.loads((BASE/'model.json').read_text()))
    for key,independent in numeric['groups'].items():
        s=stats_out[key]
        assert s['discordant']==independent['disagreements']
        for v in ('events','eligible','sham','sham_events','matched','ceiling'):
            assert np.isclose(s[v],independent[v],atol=1e-10,rtol=0)
        for m in METHODS:
            assert s[m]['correct']==independent['hits'][m]
            assert s[m]['tight_hits']==independent['tight']['hits'][m]
            assert s[m]['violation']==independent['violations'][m]
            assert abs(s[m]['mean_recall']-independent['coverage'][m])<1e-10
            for v in ('diff','ci','p','sign','loo','wins','losses','ties'):
                if m!='plan':
                    np.testing.assert_allclose(s[m]['contrast'][v],independent['contrasts'][m][v],atol=1e-10)
                np.testing.assert_allclose(s['effect'][v],independent['intervention'][v],atol=1e-10)
    output=dict(primary=numeric['primary'],holm=numeric['holm'],slices=stats_out)
    (BASE/'results.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    subprocess.run([sys.executable,str(BASE/'screen_check.py'),'--verify',str(charge),
                    '--results',str(BASE/'results.json')],check=True)
    data=dict(cpu=250,bytes=3200,methods=METHODS,rows=rows)
    (BASE.parent/'docs/diagnosis/data.js').write_text('window.DIAG = '+json.dumps(
        data,separators=(',',':'),allow_nan=False)+';\n')
    print(json.dumps(dict(primary=output['primary'],holm=output['holm'],all=stats_out['all']),indent=2))


if __name__=='__main__':
    analyze()
