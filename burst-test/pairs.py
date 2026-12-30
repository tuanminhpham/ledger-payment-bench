"""Project verified measurements to numeric pairs. Recheck the full public experiment.

The public data do not expose transaction hashes. No raw payment archive is
needed to test the policies. The original hash audit remains a runner step.
"""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import analyze_results as a
from burst_schedule import schedule, plan, burst_entry, CELLS, RATES
import replay
import stress
import tuned_lead

original = a.read_groups
check = a.check
fields = ["first_sent_s","first_ledger","second_sent_s","second_ledger"]


def inputs(folder, seed):
    frames = {r["mode"]:r["frames"] for r in map(json.loads,(folder/"network.jsonl").read_text().splitlines())}
    for mode,arm in plan(seed):
        yield mode,arm,frames[mode]


def reduce(folder,seed):
    raw = original(folder,"attempts.csv")
    info = {}
    out = io.StringIO()
    writer = csv.writer(out,lineterminator="\n")
    writer.writerow(fields)
    for mode,arm,frames in inputs(folder,seed):
        rows = raw[seed,mode,arm]
        times = schedule(seed,mode)[3]
        check(len(rows)==len(times)==RATES[mode]*30,"missing raw data")
        start = float(rows[0]["planned"])-times[0]
        mapping = {}
        for j,r in enumerate(rows):
            check(j==int(r["index"]) and r["status"]=="PENDING" and int(r["result"])==0,
                  "incomplete payment")
            check(abs(start+times[j]-float(r["planned"]))<1e-7,"schedule mismatch")
            ledger = int(r["ledger"])
            check(mapping.setdefault(ledger,float(r["observed"]))==float(r["observed"]),"receipt")
            if j%2:
                prev=rows[j-1]
                writer.writerow((float(prev["sent"]),int(prev["ledger"]),float(r["sent"]),ledger))
        check([mapping[k] for k in sorted(mapping)]==[f[0] for f in frames],"frame mismatch")
        info[mode]=dict(start=start,count=len(rows),pending=len(rows),successful=len(rows))
    (folder/"pairs.csv").write_text(out.getvalue())
    (folder/"streams.json").write_text(json.dumps(info,indent=2)+"\n")


def projection(folder):
    seed=int(folder.name)
    info=json.loads((folder/"streams.json").read_text())
    out={}
    with (folder/"pairs.csv").open() as fp:
        pairs=csv.reader(fp)
        check(next(pairs)==fields,"pair schema")
        for mode,arm,frames in inputs(folder,seed):
            meta=info[mode]
            ms,cap=CELLS[arm]
            _,_,slot,times,_=schedule(seed,mode)
            n=RATES[mode]*30
            check(meta["count"]==meta["pending"]==meta["successful"]==n,
                  "requires complete measurements")
            rows=[]
            for j in range(n//2):
                x,y,z,t=next(pairs)
                for sent,ledger in [(float(x),int(y)),(float(z),int(t))]:
                    i=len(rows)
                    rows.append(dict(seed=seed,mode=mode,arm=arm,rate=RATES[mode],ms=ms,cap=cap,
                                     sent=sent,ledger=ledger,index=i,planned=meta["start"]+times[i],
                                     node=4+slot[i],path="burst" if slot[i]==burst_entry(seed) else "shuffle"))
            counts=Counter(r["ledger"] for r in rows)
            receipt={}
            for ledger,(stamp,_,size) in zip(sorted(counts),frames,strict=True):
                check(counts[ledger]==size,"frame size differs")
                receipt[ledger]=stamp
            for r in rows:
                t=receipt[r["ledger"]]
                lag=t-r["sent"]
                r.update(hit=int(lag<=5),observed=t,latency=lag,result="0",status="PENDING")
            out[seed,mode,arm]=rows
        check(next(pairs,None) is None,"unexpected pairs")
    return out


def reader(folder,name):
    return projection(folder) if name=="attempts.csv" else original(folder,name)


def assessed(key,attempts,decisions,seen):
    # The locked assessment API expects a unique key for each measurement.
    # Use a digest of a time measurement in memory, never as a transaction ID.
    # Independent verification of transaction identity requires the raw records.
    for r in attempts:
        record=(key,r["index"],r["sent"],r["observed"],r["ledger"])
        r["txhash"]=hashlib.sha256(repr(record).encode()).hexdigest()
    return raw_assess(key,attempts,decisions,seen)


raw_assess = a.assess


def verify():
    for seed in a.SEEDS:
        folder=a.TABLES/str(seed)
        payments=projection(folder)
        q={r["run"]:r for r in map(json.loads,(folder/"verified.jsonl").read_text().splitlines())}
        evidence={r["mode"]:r for r in map(json.loads,(folder/"network.jsonl").read_text().splitlines())}
        for (_,mode,arm),rows in payments.items():
            r=q[f"trials/{seed}_{mode}_{arm}"]
            check(r["sent"]==r["included"]==r["successful"]==r["unique_sources"]==len(rows),"XDR totals")
            check(not any(r[k] for k in ("failed","missing","duplicates")),"execution failure")
            for path in ("burst","shuffle"):
                check(r[path+"_within_5"]==sum(z["hit"] for z in rows if z["path"]==path),"deadline check")
            for phase in ("pre","post"):
                vote=evidence[mode][phase]
                check(vote["nodes"]==7 and vote["remote"],"network evidence")
    a.read_groups=replay.read_groups=stress.read_groups=tuned_lead.read_groups=reader
    a.assess=assessed
    a.write_or_verify(a.analyze(),False)
    print("All 108 run summaries, hypotheses, intervals and adjusted tests match.")
    check(stress.analyze()==json.loads((a.TABLES/"stress.json").read_text()),"stress analysis")
    print("High seconds, low seconds, review overlaps and trace starts match.")
    target=json.loads((a.TABLES/"tuned.json").read_text())
    check(tuned_lead.replay(target["selected_ms"])==target["exploratory"],"lead analysis")
    print("Tuned lead and counterfactual control match.")
    for seed in a.SEEDS:
        replay.replay_folder(a.TABLES/str(seed),seed)
    print("Matched 176,400 decisions per rule with the recorded frame readiness times.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--project",nargs="+",type=int,choices=a.SEEDS,help="Runner only. Needs the raw archives.")
    args=cli.parse_args()
    if args.project:
        for seed in args.project:
            folder=a.TABLES/str(seed)
            reduce(folder,seed)
            originals=original(folder,"attempts.csv")
            for key,rows in projection(folder).items():
                for left,right in zip(rows,originals[key],strict=True):
                    for field in ("sent","ledger","latency","hit","observed","node","result"):
                        check(float(left[field])==float(right[field]),"measurement changed")
                    check(left["path"]==right["path"],"path changed")
            print(seed,"verified numeric projection")
    else:
        verify()
