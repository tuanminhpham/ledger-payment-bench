"""Initialize disposable source accounts and build one-operation payments."""
import json, sys
from network import Net, now, sleep
from stellar_sdk import Keypair, Account, Asset, TransactionBuilder


def send(n, i, tx):
    r = n.get(i, 'tx', blob=tx.to_xdr())
    try:
        return json.loads(r)
    except Exception:
        raise RuntimeError(r[:250])


def wait(n, condition, timeout=23):
    t = now()
    while now() - t < timeout:
        if condition():
            return
        sleep(0.02)
    raise RuntimeError(str(n.state()))


def rotating_sources(n, amount):
    wait(n, lambda: n.ledgers and n.ledgers[-1]['protocol'] == 30)
    print('setup', n.state(), flush=True)
    keys = [Keypair.random() for _ in range(amount)]
    accounts = []
    src = Account(n.genesis.public_key, 0)
    for offset in range(0, amount, 100):
        tx = TransactionBuilder(src, n.passphrase, 100)
        for k in keys[offset:offset + 100]:
            tx.append_create_account_op(k.public_key, '200')
        tx = tx.add_time_bounds(0, 0).build()
        tx.sign(n.genesis)
        h = tx.hash_hex()
        r = send(n, 0, tx)
        print(n.dir, 'setup', h, r, flush=True)
        assert r['status'] == 'PENDING', r
        wait(n, lambda: any((h in z['txs'] for z in n.ledgers)))
        l = next((z for z in n.ledgers if h in z['txs']))
        assert l['txs'][h] == 0
        for k in keys[offset:offset + 100]:
            accounts.append((k, Account(k.public_key, l['seq'] << 32)))
    return accounts


def make_payment(n, a):
    k, src = a
    tx = TransactionBuilder(src, n.passphrase, 100).append_payment_op(n.genesis.public_key, Asset.native(), '0.001').add_time_bounds(0, 0).build()
    tx.sign(k)
    return tx


def new_sources(n, total):
    """9 groups of 100 accounts per setup ledger. No reuse of any measured source."""
    wait(n, lambda: n.ledgers and n.ledgers[-1]['protocol'] == 30)
    masters = [Keypair.random() for _ in range(9)]
    t = TransactionBuilder(Account(n.genesis.public_key, 0), n.passphrase, 100)
    for m in masters:
        t.append_create_account_op(m.public_key, '500000')
    tx = t.add_time_bounds(0, 0).build()
    tx.sign(n.genesis)
    h = tx.hash_hex()
    assert send(n, 0, tx)['status'] == 'PENDING'
    wait(n, lambda: any((h in z['txs'] for z in n.ledgers)))
    first = next((z for z in n.ledgers if h in z['txs']))
    assert first['txs'][h] == 0
    parents = [Account(m.public_key, first['seq'] << 32) for m in masters]
    accounts = []
    while len(accounts) < total:
        todo = {}
        remaining = total - len(accounts)
        for m, p in zip(masters, parents):
            if not remaining:
                break
            keys = [Keypair.random() for _ in range(min(remaining, 100))]
            t = TransactionBuilder(p, n.passphrase, 100)
            for k in keys:
                t.append_create_account_op(k.public_key, '200')
            tx = t.add_time_bounds(0, 0).build()
            tx.sign(m)
            todo[tx.hash_hex()] = keys
            assert send(n, 0, tx)['status'] == 'PENDING'
            remaining -= len(keys)
        wait(n, lambda: all((any((h in z['txs'] for z in n.ledgers)) for h in todo)))
        for hh, keys in todo.items():
            zz = next((z for z in n.ledgers if hh in z['txs']))
            assert zz['txs'][hh] == 0
            accounts.extend(((k, Account(k.public_key, zz['seq'] << 32)) for k in keys))
        print('sources ready', len(accounts), flush=True)
    return accounts


if __name__ == '__main__':
    n = Net(sys.argv[1], 14500, 4500)
    try:
        n.start()
        acc = rotating_sources(n, 40)
        for i in [4, 5]:
            print(n.get(i, 'peers')[:750])
            tx = make_payment(n, acc[i])
            print(tx.hash_hex(), send(n, i, tx), now())
        sleep(12)
    finally:
        n.close()
