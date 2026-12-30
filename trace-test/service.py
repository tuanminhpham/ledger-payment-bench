"""Choose a fresh pair at service time. No outcome is available to the picker."""
from time import monotonic, sleep
from threading import Lock, Thread
from rank import Rank

METHODS = ('learned','fixed','pack','rule','pulse','newest','static','expiry','constant')
BASIS = dict(pack='learned', rule='fixed')


def choose(candidates, rate, tick, plan):
    """Rows are (priority, pair number, second dispatch).
    For packing, keep an optimal feasible set assuming the current speed holds
    and no new arrivals, then take the member with the least remaining time.
    """
    if not candidates:
        return -1
    if not plan:
        return max(candidates)[1]
    selected = []
    for _,i,t in sorted(candidates,reverse=True):
        trial = sorted(selected+[(t,i)])
        if all(tick + k/rate < u+1 for k,(u,j) in enumerate(trial)):
            selected = trial
            if len(selected) >= rate:
                break
    return selected[0][1]


class Buffer:
    def __init__(self, cap, warm, leads=None):
        self.rank = Rank(cap,leads)
        self.warm = warm
        self.used = {m:set() for m in METHODS}
        self.last = -1
        self.data = []

    def add(self,i,a,b,frames):
        assert i == self.last+1
        self.last = i
        scores = self.rank.add(a,b,frames)
        if i >= self.warm:
            self.data.append((i,b,scores))

    def take(self,tick,rate):
        self.data = [row for row in self.data if row[1] > tick-1]
        assert not self.data or self.data[-1][1] <= tick
        ranks = [(i,b,dict(self.rank.at(score,tick-b,rate),constant=self.rank.at(score,tick-b,5)['learned'])) for i,b,score in self.data]
        result = {}
        for m in METHODS:
            pool = [(b if m=='newest' else s[BASIS.get(m,m)],i,b)
                    for i,b,s in ranks if i not in self.used[m]]
            j = choose(pool,rate,tick,m in BASIS)
            if j >= 0:
                self.used[m].add(j)
            result[m] = j
        return result


class Worker:
    def __init__(self,cap,warm,start,rates,bridge,leads=None):
        self.buf = Buffer(cap,warm,leads)
        self.lock = Lock()
        self.samples = []
        self.worker = Thread(target=self.run,args=(start,rates,bridge),daemon=True)
        self.worker.start()

    def add(self,*args):
        with self.lock:
            self.buf.add(*args)

    def run(self,previous,rates,bridge):
        for hz in rates:
            due = previous + 1/hz
            while (left := due-monotonic()) > 0:
                sleep(left)
            with self.lock:
                tick = monotonic()
                picks = self.buf.take(tick,hz)
                snap = bridge.snapshot()
                previous = snap[0]
                self.samples.append([hz,tick,self.buf.last,*snap,*picks.values()])

    def finish(self):
        self.worker.join(timeout=10)
        if len(self.samples)!=100:
            raise RuntimeError("incomplete worker log")
        return self.samples
