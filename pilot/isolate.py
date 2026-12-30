"""Diagnostic repeat. Keep the protocol identical and decode metadata in a separate Python process."""
from pathlib import Path
import json, sys, subprocess, time
from readmeta import read_ledgers


def monitor(path):
    with (path / 'ledgers.jsonl').open('w') as f:
        for record in read_ledgers(path / '6/meta.xdr'):
            f.write(json.dumps(record) + '\n')
            f.flush()


def repeat(args):
    from trial import Net, run

    def reader(self):
        self.mon = subprocess.Popen([sys.executable, __file__, 'monitor', str(self.dir)])
        src = self.dir / 'ledgers.jsonl'
        while not src.exists():
            time.sleep(0.005)
        with src.open('r') as f:
            while self.mon.poll() is None:
                prev = f.tell()
                line = f.readline()
                if not line.endswith('\n'):
                    f.seek(prev)
                    time.sleep(0.002)
                    continue
                r = json.loads(line)
                self.ledgers.append(r)
                print(self.dir.name, r['seq'], r['protocol'], r['close_ms'], len(r['txs']), r['t'], flush=True)
    close = Net.close

    def stop(self):
        if hasattr(self, 'mon'):
            self.mon.terminate()
            self.mon.wait()
        close(self)
    Net.reader = reader
    Net.close = stop
    run(args[0], *[int(x) for x in args[1:]])


if __name__ == '__main__':
    if sys.argv[1] == 'monitor':
        monitor(Path(sys.argv[2]))
    else:
        repeat(sys.argv[1:])
