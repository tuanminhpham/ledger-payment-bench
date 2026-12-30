"""Recompute matched differences using every payment pair, then average within rotations and schedules."""
from collections import defaultdict
import zipfile, csv, io, statistics as st, math, json, sys
from pathlib import Path

def summarize(f,older=False):
    rows=defaultdict(list)
    with zipfile.ZipFile(f) as z:
        with z.open(z.namelist()[0]) as src,io.TextIOWrapper(src,encoding='utf-8',newline='') as csv_file:
            for x in csv.DictReader(csv_file):
                if x['rate']=='190':
                    rows[int(x['seed']),int(x['ms']),int(x.get('reversed',0))].append(x)
    runs=[]
    for (seed,ms,reverse),r in sorted(rows.items()):
        r.sort(key=lambda x:int(x['index']))
        assert len(r)==8550
        assert all(q['result']=='0' and q['status']=='PENDING' for q in r)
        assert all(int(q['hit'])==(float(q['observed'])-float(q['sent'])<=5) for q in r)
        def tally(offset):
            pairs=list(zip(r[offset::2],r[1+offset::2]))
            assert len(pairs)==4275-offset
            b_late=s_late=0
            separation=[]
            for a,b in pairs:
                assert a['path']!=b['path'] and int(b['index'])==int(a['index'])+1
                separation.append((float(b['sent'])-float(a['sent']))*1000)
                assert separation[-1]>0
                diff=(int(a['ledger'])-int(b['ledger']))*(1 if a['path']=='burst' else -1)
                b_late+=int(diff>0);s_late+=int(diff<0)
            return b_late,s_late,len(pairs),st.median(separation)
        bl,sl,n,median=tally(0); bb,ss,nn,_=tally(1)
        assert all(q['path']==r[0]['path'] for q in r[::2])
        runs.append(dict(seed=seed,ms=ms,reverse=reverse,first=r[0]['path'],n=n,burst_later=bl,shuffle_later=sl,
                         ties=n-bl-sl,net_pp=100*(bl-sl)/n,offset_net_pp=100*(bb-ss)/nn,
                         on_time=sum(int(q['hit']) for q in r),planned_hits=sum(float(q['observed'])-float(q['planned'])<=5 for q in r),
                         burst_hits=sum(int(q['hit']) for q in r if q['path']=='burst'),
                         shuffle_hits=sum(int(q['hit']) for q in r if q['path']=='shuffle'),median_separation_ms=median))
    def calc(a):
        mean=st.mean
        seeds=sorted({k['seed'] for k in a})
        x={}
        for ms in (5000,4500):
            z=[q for q in a if q['ms']==ms]
            x[str(ms)]={k:sum(q[k] for q in z) for k in ('n','burst_later','shuffle_later','ties','on_time','planned_hits','burst_hits','shuffle_hits')}
            x[str(ms)].update({k:mean(q[k] for q in z) for k in ('net_pp','offset_net_pp','median_separation_ms')})
            for field in ('burst_hits','shuffle_hits','on_time','planned_hits'):
                x[str(ms)][field+'_pct']=100*x[str(ms)][field]/(x[str(ms)]['n']*(2 if field in ('on_time','planned_hits') else 1))
        def contrast(k):return x['4500'][k]-x['5000'][k]
        diff=[mean(q['net_pp'] for q in a if q['seed']==i and q['ms']==4500)-mean(q['net_pp'] for q in a if q['seed']==i and q['ms']==5000) for i in seeds]
        x['deltas']=diff;x['mean']=mean(diff)
        assert abs(x['mean']-contrast('net_pp'))<1e-9
        x['offset_mean']=contrast('offset_net_pp')
        x['deadline_gain']=contrast('on_time_pct');x['deadline_path_gap']=contrast('burst_hits_pct')-contrast('shuffle_hits_pct')
        x['planned_gain']=contrast('planned_hits_pct')
        if len(seeds)==4:
            hw=3.182446305284263*st.stdev(diff)/2
            x['ci']=[x['mean']-hw,x['mean']+hw]
            x['leave_one_out']=[mean(diff[:i]+diff[i+1:]) for i in range(4)]
        return x
    out={'all':calc(runs)}
    if not older:
        out.update({n:calc([k for k in runs if k[cat]==v]) for n,cat,v in [('original','reverse',0),('reversed','reverse',1),('burst_first','first','burst'),('burst_second','first','shuffle')]})
    return out,runs
if __name__=='__main__':
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else Path('tables')
    result,runs=summarize(folder/'attempts.csv.zip')
    with open(folder/'pairs.csv','w',newline='') as file:
        out=csv.DictWriter(file,list(runs[0]))
        out.writeheader();out.writerows(runs)
    (folder/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    for name,grp in result.items():
        print(name, 'by schedule',*[round(v,4) for v in grp['deltas']],'mean',round(grp['mean'],4),'CI',[round(v,3) for v in grp.get('ci',[])],'alt',round(grp['offset_mean'],3),'deadline_gain',round(grp['deadline_gain'],3))
