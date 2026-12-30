"""Two asynchronous synthetic gateway stages upstream of Core HTTP.

Server-side HTTP service remains synchronous. Gateway holds are timed
independently of other payments. Record actual times, including overshoot.
"""
from heapq import heapify, heappop, heappush
from threading import Thread
from time import monotonic, sleep

DWELL = .002


def waits(index, assignment):
    leg, stage, hold = assignment
    assert leg in (0,1) and stage in (0,1,2)
    assert hold >= 0 and ((stage == 0) == (hold == 0))
    return tuple(DWELL + (hold if index % 2 == leg and stage == k else 0.)
                 for k in (1,2))


def wait_until(due, clock=monotonic, pause=sleep):
    while (remaining := due-clock()) > 0:
        pause(remaining)
    return clock()


def gateway(todo, start, assignments, submit, clock=monotonic, pause=sleep):
    """Entry is the start of the payment deadline. Keep logs in entry order."""
    assert len(todo) == 2*len(assignments)
    events = [(start+row["scheduled"], i, 0) for i,(_,row) in enumerate(todo)]
    heapify(events)
    while events:
        due, i, event = heappop(events)
        tx, row = todo[i]
        a, b = waits(i, assignments[i//2])
        stamp = wait_until(due,clock,pause)
        if event == 0:
            row["sent"] = stamp
            heappush(events,(stamp+a,i,1))
        elif event == 1:
            row["middle"] = stamp
            heappush(events,(stamp+b,i,2))
        else:
            row["http"] = stamp
            row["status"] = submit(row["node"], tx)
            row["ack"] = clock()


class Opportunities:
    """A separate service clock, with no catch-up after missed time."""
    def __init__(self, start, rates):
        self.ticks = []
        self.rates = tuple(rates)
        self.thread = Thread(target=self.run, args=(start,), daemon=True)
        self.thread.start()

    def run(self, last):
        for rate in self.rates:
            last = wait_until(last+1/rate)
            self.ticks.append(last)

    def finish(self):
        self.thread.join(timeout=10)
        if len(self.ticks) != len(self.rates):
            raise RuntimeError("incomplete service clock")
        return self.ticks
