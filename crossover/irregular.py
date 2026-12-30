"""Generate matched traces once, with no replay during the 45 s load or 10 s tail."""
from random import Random
def traces(seed):
    rng=Random(612000+seed)
    # Five variable bursts separated by random gaps. Total high time fixed at 9 s.
    while True:
        lengths=[rng.randint(9,27) for i in range(4)]
        lengths.append(90-sum(lengths))
        if 9<=lengths[-1]<=27 and len(set(lengths))>=4:break
    while True:
        points=sorted(rng.sample(range(1,360),5))
        gaps=[b-a for a,b in zip([0]+points,points+[360])]
        if min(gaps)>=12 and max(gaps)<=107:break
    b=[.02]*gaps[0]
    for length,gap in zip(lengths,gaps[1:]):
        b.extend([.12]*length+[.02]*gap)
    assert len(b)==450 and b.count(.12)==90 and all(b[:-p]!=b[p:] for p in range(1,226))
    # Preserve the prior randomly permuted comparison path for this schedule.
    source=Random(seed)
    v=([.12]*18+[.02]*72)*5
    off=source.randrange(90)
    s=v[off:]+v[:off]
    source.shuffle(s)
    assert sorted(b)==sorted(s)
    off2=rng.randint(4,72)
    tail=[.02]*off2+[.12]*20+[.02]*(80-off2)
    sh=tail.copy();rng.shuffle(sh)
    return b+tail,s+sh,lengths,gaps
