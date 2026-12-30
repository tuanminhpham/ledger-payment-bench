"""Exploratory cost comparisons on the same decisions under a compiled picker."""
import json
import sys
from statistics import median,mean
from fast import METHODS,summary
from budget import BASE
from analyze import contrast


def compute(path):
    timings=json.loads(path.read_bytes())
    data=(BASE.parent/'docs/diagnosis/data.js').read_text()
    rows=json.loads(data.removeprefix('window.DIAG = ').strip().removesuffix(';'))['rows']
    streams=timings['streams']
    assert len(rows)==len(streams)==64
    result={}
    ratios={}
    for m in METHODS:
        info=summary(streams,m)
        assert info==timings['summary'][m]
        for measure in ['prefix25','prefix_fixed']:
            recalls=[]
            hits=0
            for row,t in zip(rows,streams,strict=True):
                assert (row['seed'],row['mode'])==(t['seed'],t['mode'])
                v=t[m]
                bound=25000 if measure=='prefix25' else (median(t['fixed']['cpu_ns'])+999)//1000
                assert v['elapsed_us']==sorted(v['elapsed_us']) and len(v['elapsed_us'])==100
                assert v[measure]==sum(x<=bound for x in v['elapsed_us'])
                sequence=row['results'][m]['timeline']
                good=sum(x in '23' for x in sequence[:v[measure]])
                hits+=good
                recalls.append(100*good/row['events'])
            ratios[m,measure]=recalls
            info[measure+'_recall']=mean(recalls)
            info[measure+'_hits']=hits
        info['raw_max_ms']=max(max(v[m]['cpu_ns']) for v in streams)/1e6
        info['raw_tick_ms']=max(max(v[m]['max_ns']) for v in streams)/1e6
        result[m]=info
    assert all(rows[k]['seed']==rows[k+1]['seed']==9600+k//2 for k in range(0,64,2))
    for m in ('greedy','plan','clockplan'):
        x=[v-u for v,u in zip(ratios[m,'prefix_fixed'],ratios['fixed','prefix_fixed'])]
        result[m]['difference_at_clock_cost']=contrast([mean(x[k:k+2]) for k in range(0,64,2)])
    return result


if __name__=='__main__':
    from pathlib import Path
    print(json.dumps(compute(Path(sys.argv[1]) if sys.argv[1:] else BASE/'optimized.json'),indent=2))
