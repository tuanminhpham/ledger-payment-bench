"""Launch isolated loopback networks. Only local synthetic transactions are accepted by this harness."""
import subprocess, requests, sys, json, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from stellar_sdk import Keypair, Network
from readmeta import read_ledgers
from time import monotonic as now, sleep


def parallel(f, nums):
    with ThreadPoolExecutor(max_workers=12) as ex:
        return list(ex.map(f, nums))


class Net:

    def __init__(self, path, base, ms, proxy=False):
        self.dir = Path(path)
        self.dir.mkdir(exist_ok=False, parents=True)
        self.http = base
        self.peer = base + 20
        self.ms = ms
        self.ps = []
        self.ledgers = []
        self.proxy = proxy
        self.passphrase = f'Private local ANET measurement {base} ; disposable assets'
        self.genesis = Keypair.from_raw_ed25519_seed(Network(self.passphrase).network_id())
        self.keys = [Keypair.random() for _ in range(7)]

    def setup(self, i):
        d = self.dir / str(i)
        d.mkdir()
        val = i < 4
        peers = [self.peer + j for j in range(i)] if val else [self.peer + 10 + i if self.proxy and i in [4, 5] else self.peer]
        topo = [j for j in range(4) if j != i] + ([4, 5, 6] if i == 0 else []) if val else [0]
        qset = [k.public_key for k in self.keys[:4]]
        cfg = dict(
            HTTP_PORT=self.http + i,
            PEER_PORT=self.peer + i,
            PUBLIC_HTTP_PORT=False,
            PARALLEL_LEDGER_APPLY=False,
            NETWORK_PASSPHRASE=self.passphrase,
            NODE_SEED=self.keys[i].secret,
            NODE_IS_VALIDATOR=val,
            DATABASE='sqlite3://stellar.db',
            FAILURE_SAFETY=0,
            UNSAFE_QUORUM=True,
            ALLOW_LOCALHOST_FOR_TESTING=True,
            ARTIFICIALLY_SET_CLOSE_TIME_FOR_TESTING=self.ms,
            WORKER_THREADS=2,
            TARGET_PEER_CONNECTIONS=3 if val else 1,
            MAX_ADDITIONAL_PEER_CONNECTIONS=12,
            PREFERRED_PEERS_ONLY=True,
            PREFERRED_PEER_KEYS=[self.keys[j].public_key for j in topo],
            PREFERRED_PEERS=[f'127.0.0.1:{p}' for p in peers],
            METADATA_DEBUG_LEDGERS=0,
        )
        if i == 6:
            cfg['METADATA_OUTPUT_STREAM'] = 'meta.xdr'
        (d / 'core.cfg').write_text(''.join((k + '=' + json.dumps(v) + '\n' for k, v in cfg.items())) + '\n[QUORUM_SET]\nTHRESHOLD_PERCENT=67\nVALIDATORS=' + json.dumps(qset) + '\n')
        with (d / 'core.cfg').open('a') as fp:
            print('[HISTORY.local]\nget="cp history/{0} {1}"', file=fp)
        self.run(i, 'new-db').check_returncode()

    def run(self, i, action):
        d = self.dir / str(i)
        with (d / (action + '.log')).open('wb') as log:
            args = ['stellar-core', action, '--conf', 'core.cfg']
            if action == 'new-db':
                return subprocess.run(args, cwd=d, stdout=log, stderr=subprocess.STDOUT)
            return subprocess.Popen(args, cwd=d, stdout=log, stderr=subprocess.STDOUT)

    def get(self, i, cmd, **params):
        r = requests.get(f'http://127.0.0.1:{self.http + i}/{cmd}', params=params, timeout=3)
        r.raise_for_status()
        return r.text

    def info(self, i):
        return json.loads(self.get(i, 'info'))['info']

    def reader(self):
        with (self.dir / 'ledgers.jsonl').open('w') as out:
            for rec in read_ledgers(self.dir / '6/meta.xdr'):
                self.ledgers.append(rec)
                out.write(json.dumps(rec) + '\n')
                out.flush()
                print(self.dir.name, rec['seq'], rec['protocol'], rec['close_ms'], len(rec['txs']), rec['t'], flush=True)

    def start(self):
        parallel(self.setup, range(7))
        threading.Thread(target=self.reader, daemon=True).start()
        for i in [0, 1, 2, 3, 4, 5, 6]:
            self.ps.append(self.run(i, 'run'))
        deadline = now() + 15
        while not self.ledgers and now() < deadline:
            sleep(0.05)
        sleep(0.2)
        for i in range(4):
            self.get(i, 'upgrades', mode='set', upgradetime='2024-01-01T00:00:00Z', maxtxsetsize=1000, protocolversion=30)

    def state(self):
        infos = parallel(self.info, range(7))
        return [(q['ledger']['num'], q['ledger']['version'], q['peers']['authenticated_count'], q['state']) for q in infos]

    def close(self):
        for p in self.ps:
            if p.poll() is None:
                p.terminate()
        for p in self.ps:
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == '__main__':
    n = Net(sys.argv[1], 14300, 4500)
    try:
        n.start()
        for i in range(12):
            print(n.state(), flush=True)
            sleep(3)
    finally:
        n.close()
