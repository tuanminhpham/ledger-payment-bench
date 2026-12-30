"""Check the sanitized tables offline. A fresh run is needed to independently re-decode XDR."""
from pathlib import Path
from score import summarize
from irregular import traces
import hashlib, json, csv, sys, zipfile, io
from collections import Counter

if not __debug__:
    raise SystemExit("Run without -O so that all checks execute.")

folder=Path('tables')
if Path('SHA256SUMS').exists():
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest,name=line.split('  ',1)
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest, name
# Check the original comparison from the adjacent snapshot when present.
baseline=Path('../pilot/payments.csv.zip')
if baseline.is_file() and Path('baseline.json').exists():
    reference, periodic=summarize(baseline,older=True)
    assert reference==json.loads(Path('baseline.json').read_text())
    with open('baseline_pairs.csv',newline='') as file:
        assert list(csv.DictReader(file))==[{k:str(v) for k,v in q.items()} for q in periodic]
    print("Periodic reference matches the original high-load records.")
expected=json.loads((folder/'results.json').read_text())
scored, runs=summarize(folder/'attempts.csv.zip')
assert expected==scored
assert len(runs)==16
limits={(row['seed'],row['ms'],row['reverse']):row for row in runs}
assert len(limits)==16
with open(folder/'pairs.csv',newline='') as f:
    assert list(csv.DictReader(f))==[{k:str(v) for k,v in q.items()} for q in runs]
with open(folder/'runs.csv',newline='') as f: diag=list(csv.DictReader(f))
audits=[json.loads(line) for line in (folder/'verified.jsonl').read_text().splitlines()]
assert len(audits)==len(diag)==16
assert {x['run'] for x in audits}=={'trials/%d_%d_%d'%k for k in limits}
for entry in audits:
    seed,ms,rev=map(int,entry['run'].split('/')[-1].split('_'))
    r=limits[seed,ms,rev]
    assert entry['sent']==entry['included']==entry['successful']==entry['unique_sources']==2*r['n']
    assert entry['burst_within_5']==r['burst_hits'] and entry['shuffle_within_5']==r['shuffle_hits']
    assert entry['duplicates']==entry['failed']==entry['missing']==0
trials={q['seed']:q for q in json.loads((folder/'traces.json').read_text())}
for seed in range(1300,1304):
    b,s,lengths,gaps=traces(seed)
    assert trials[seed]['burst_ms']==[round(1000*q) for q in b]
    assert trials[seed]['shuffle_ms']==[round(1000*q) for q in s]
    assert Counter(b[:450])==Counter(s[:450])=={0.02:360,0.12:90}
    assert trials[seed]['high_bins']==lengths and trials[seed]['low_bins']==gaps
    assert len(set(lengths))>=4
    assert all(b[:450-p]!=b[p:450] for p in range(1,226))
seen=set(); seen_schedule={};nodes={}
with zipfile.ZipFile(folder/'attempts.csv.zip') as z:
    with z.open('attempts.csv') as inp,io.TextIOWrapper(inp,encoding='utf-8',newline='') as csvfile:
        for q in csv.DictReader(csvfile):
            assert q['txhash'] not in seen
            seen.add(q['txhash'])
            assert int(q['hit'])==int(float(q['observed'])-float(q['sent'])<=5)
            assert float(q['observed'])-float(q['sent'])==float(q['latency'])
            s,m,r,i=map(lambda k:int(q[k]),('seed','ms','reversed','index'))
            stem=s,i
            first=seen_schedule.setdefault((s,m,r),float(q['planned']))
            rel=float(q['planned'])-first
            assert abs(seen_schedule.setdefault(stem,rel)-rel)<1e-7
            assert (q['path']=='burst')==(int(q['node'])==trials[s]['bursty_slot'])
            assert nodes.setdefault((s,i^r),q['node'])==q['node']
assert len(seen)==136800 and len(nodes)==34200
print('All 16 runs match. Verified 136,800 distinct attempts, four matched schedules, two targets, both orders.')
for name,r in scored.items():
    print('%-13s %+6.3f pp  [%+6.3f, %+6.3f]   5 s success change: %+6.3f pp'%(name,r['mean'],*r['ci'],r['deadline_gain']))
