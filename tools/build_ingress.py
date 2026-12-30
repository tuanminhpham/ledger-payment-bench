"""Generate the separate-entry demo and independently check every pair count."""
import csv
import json
from io import TextIOWrapper
from pathlib import Path
from collections import defaultdict
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
TABLES=ROOT/'ingress-test'/'tables'

def build():
    if not __debug__:
        raise SystemExit('Run without -O.')
    records=json.loads((TABLES/'results.json').read_text())
    forecast=json.loads((TABLES/'forecast.json').read_text())
    with (TABLES/'forecast.csv').open(newline='') as src:
        scored={(int(r['seed']),r['mode'],r['arm']):r for r in csv.DictReader(src)}
    grouped=defaultdict(list)
    with ZipFile(TABLES/'attempts.csv.zip') as archive:
        with archive.open('attempts.csv') as raw,TextIOWrapper(raw,newline='') as data:
            for r in csv.DictReader(data):
                assert r['result']=='0'
                grouped[int(r['seed']),r['mode'],r['arm']].append(
                    (int(r['index']),r['path'],r['ledger'],
                     float(r['observed'])-float(r['sent'])<=5,
                     float(r['observed'])-float(r['planned'])<=5))
    assert len(scored)==len(grouped)==len(records['runs'])==16
    rows=[]
    for r in records['runs']:
        seed,mode,arm=int(r['seed']),r['mode'],r['arm']
        data=sorted(grouped.pop((seed,mode,arm)))
        audit=scored.pop((seed,mode,arm))
        assert len(data)==5700 and all(i==q[0] for i,q in enumerate(data))
        pairs=list(zip(data[::2],data[1::2],strict=True))
        assert all(a[1]!=b[1] for a,b in pairs)
        split=sum(a[2]!=b[2] for a,b in pairs)
        one=sum(a[3]!=b[3] for a,b in pairs)
        both=sum(a[3] and b[3] for a,b in pairs)
        late=sum(not(a[3] or b[3]) for a,b in pairs)
        assert split==r['split'] and one==r['discordant']==int(audit['all_one_on_time'])
        assert both==int(audit['all_both_on_time']) and late==int(audit['all_both_late'])
        assert both+late+one==2850 and 2*both+one==r['on_time']
        assert sum(v[4] for v in data)==r['planned_hits']
        rows.append(dict(seed=seed,arm=arm,mode=mode,n=len(data),split=split,discordant=one,
            hit=r['on_time'],planned_hit=r['planned_hits']))
    def encode(obj):return json.dumps(obj,separators=(',',':'),allow_nan=False)
    out="window.INGRESS_TEST = "+encode(rows)+";\nwindow.FORECAST_TEST = "+encode(forecast)+";\n"
    (ROOT/'docs'/'ingress-data.js').write_text(out,encoding='utf-8')
    print('Verified 45,600 pairs in 16 separate-entry runs.')

if __name__=='__main__':build()
