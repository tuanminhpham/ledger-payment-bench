"""Descriptive check of which online choices and hits actually changed."""
from collections import Counter
import json
from pathlib import Path
from records import verify_pairs
from trace_schedule import SEEDS
from service import METHODS

def count():
    out={}
    for seed in SEEDS:
        folder=Path(__file__).parent/'tables'/str(seed)
        for r in json.loads((folder/'measurements.json').read_text()):
            timing = verify_pairs(r)
            cases={i:min(timing[j],timing[k]) for i,(a,j,b,k) in enumerate(r['pairs'])
                   if (timing[j]-a<=5)!=(timing[k]-b<=5)}
            group='switch' if r['mode'].endswith('var') else 'flat'
            tally=out.setdefault(group,{m:Counter() for m in ('fixed','constant','pulse','expiry')})
            for rate,tick,pointer,stamp,*tail in r['slots']:
                picks=dict(zip(METHODS,tail[4:],strict=True))
                ai=picks['learned']
                for m,c in tally.items():
                    alt=picks[m]
                    c['slots']+=1
                    if ai!=alt:
                        c['changed']+=1
                        c[f'changed_at_{rate}']+=1
                        a=cases.get(ai,0)>stamp
                        b=cases.get(alt,0)>stamp
                        c['ai_only']+=int(a and not b)
                        c['control_only']+=int(b and not a)
                        c['both_hit']+=int(a and b)
                        c['neither_hit']+=int(not a and not b)
    return out

if __name__=='__main__':
    print(json.dumps(count(),indent=2))
