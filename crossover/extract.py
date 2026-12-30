"""Extract one row per attempt and validate matched schedules, relays, nodes and the observer time series."""
from pathlib import Path
from analyze import audit, lines
from irregular import traces
import json, itertools, csv, zipfile, io, sys

ROOT=Path('trials')
def dump_csv(p,rows):
    with open(p,'w',newline='') as f:
        out=csv.DictWriter(f,list(rows[0]))
        out.writeheader()
        out.writerows(rows)

def extract(out,seeds,check_reference=False):
    out.mkdir(exist_ok=True,parents=True)
    stats=[]; settings=[]; hashes=set()
    with zipfile.ZipFile(out/'attempts.csv.zip','w',zipfile.ZIP_DEFLATED,compresslevel=5) as arc:
        with arc.open('attempts.csv','w') as data, io.TextIOWrapper(data,encoding='utf-8',newline='') as csv_out:
            writer=None
            for seed in seeds:
                b,s,burst,lo=traces(seed)
                record=None
                for ms,rev in itertools.product([5000,4500],[0,1]):
                    folder=ROOT/f'{seed}_{ms}_{rev}'
                    cfg=json.loads((folder/'settings.json').read_text())
                    assert (cfg['target'],cfg['seed'],cfg['reverse'])==(ms,seed,rev)
                    assert cfg['traces'][str(cfg['burst'])]==b and cfg['traces'][str(1-cfg['burst'])]==s
                    assert cfg['burst']==seed%2
                    assert len(s)==len(b)==550 and sorted(s[:450])==sorted(b[:450])
                    assert b[:450].count(.12)==90
                    rr,dg,(trace,phase,planned)=audit(folder)
                    assert all(q['path']==(cfg['firstpath'] if j%2==0 else 'shuffle' if cfg['firstpath']=='burst' else 'burst') for j,q in enumerate(rr))
                    if record is None:
                        record=phase,trace,planned
                    assert record[0]==phase and record[1]==trace
                    for (p1,k1,n1),(p2,k2,n2) in zip(planned,record[2],strict=True):
                        assert p1==p2 and (k1!=k2)==bool(rev) and (n1!=n2)==bool(rev)
                    if check_reference:
                        ref=Path('../pilot/heavy')/f'{seed}_{ms}'
                        old=json.loads((ref/'settings.json').read_text())
                        assert old['phase']==phase and old['traces'][str(1-seed%2)]==s[:450]
                        for x,y in zip(planned,lines(ref/'sent.jsonl'),strict=True):
                            assert x[0]==y['scheduled'] and (x[1]!=y['path'])==bool(rev)
                    dg.update(reversed=rev,first=cfg['firstpath'],phase=phase)
                    stats.append(dg)
                    for x in rr:
                        assert x['txhash'] not in hashes
                        hashes.add(x['txhash'])
                        x['reversed']=rev
                        if writer is None:
                            writer=csv.DictWriter(csv_out,list(x))
                            writer.writeheader()
                        writer.writerow(x)
                settings.append(dict(seed=seed,high_bins=burst,low_bins=lo,phase_seconds=phase,bursty_slot=seed%2+4,
                                  burst_ms=[int(1000*x) for x in b],shuffle_ms=[int(1000*x) for x in s]))
    dump_csv(out/'runs.csv',stats)
    (out/'traces.json').write_text(json.dumps(settings,indent=1)+'\n')
    print('Unique hashes',len(hashes),'across',len(stats),'runs. Success',sum(r['success'] for r in stats))
    for x in stats:print(x['seed'],x['ms'],x['first'],x['attempts'],x['success'],x['close_median_ms'],round(x['p99_dispatch_lag_ms'],1))

if __name__=='__main__':
    seeds=range(1300,int(sys.argv[1])+1 if len(sys.argv)>1 else 1304)
    extract(Path('tables'),seeds,check_reference=Path('../pilot/heavy').is_dir())
