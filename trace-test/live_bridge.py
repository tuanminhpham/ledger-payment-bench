"""A FIFO delay bridge to the two private validator VMs. Each direction has its own queue."""

import asyncio, time, threading, json
from time import monotonic as now


class Bridge:
    def __init__(self, net):
        self.net = net
        self.guard = threading.Lock()
        self.chunks = [0, 0]
        self.nbytes = [0, 0]
        self.start = None
        self.end = None
        self.traces = {}
        self.ready = threading.Event()
        self.opened = [0, 0]
        self.closed = [0, 0]
        self.log = (net.dir / "relay.jsonl").open("w")
        threading.Thread(target=asyncio.run, args=(self.serve(),), daemon=True).start()
        if not self.ready.wait(3):
            raise RuntimeError("bridge startup")

    def snapshot(self):
        """Read outstanding upstream blocks, including a head blocked on delay."""
        with self.guard:
            return [now(), *self.chunks, *self.nbytes]

    async def serve(self):
        async def handle0(r, w):
            await self.handle(r, w, 0)

        async def handle1(r, w):
            await self.handle(r, w, 1)

        sv = [
            await asyncio.start_server(cb, "127.0.0.1", self.net.peer + 14 + i)
            for i, cb in enumerate([handle0, handle1])
        ]
        self.ready.set()
        await asyncio.gather(*[s.serve_forever() for s in sv])

    async def handle(self, r, w, index):
        a, b = await asyncio.open_connection(getattr(self.net, 'ingress', ('10.42.0.2', '10.42.0.3'))[index], self.net.peer + index)
        self.opened[index] += 1
        conn = self.opened[index]

        async def forward(r, w, direction):
            q = asyncio.Queue()

            async def recv():
                while True:
                    block = await r.read(65536)
                    if not block:
                        break
                    t = now()
                    k = -1
                    delay = 0
                    if self.start is not None and t >= self.start and t < self.end:
                        k = min(int((t - self.start) * 10), len(self.traces[index]) - 1)
                        delay = self.traces[index][k]
                    if direction == "up":
                        with self.guard:
                            self.chunks[index] += 1
                            self.nbytes[index] += len(block)
                    await q.put((t, k, delay, block))
                await q.put(None)

            async def push():
                while (item := await q.get()) is not None:
                    t, k, delay, block = item
                    if (wait := t + delay - now()) > 0:
                        await asyncio.sleep(wait)
                    w.write(block)
                    if direction == "up":
                        with self.guard:
                            self.chunks[index] -= 1
                            self.nbytes[index] -= len(block)
                    t1 = now()
                    await w.drain()
                    if k >= 0:
                        self.log.write(
                            json.dumps(
                                [index, direction, k, t, delay, t1, len(block), conn]
                            )
                            + "\n"
                        )
                w.close()

            await asyncio.gather(recv(), push())

        try:
            await asyncio.gather(forward(r, b, "up"), forward(a, w, "down"))
        finally:
            self.closed[index] += 1
            b.close()
            w.close()
