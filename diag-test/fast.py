"""Post hoc CPU-only check of four compiled selectors, with frozen picks and bytes.

Run python3 fast.py /tmp/optimized.json on Linux (g++, CPython headers).
The original Python replay, feature feed, serialization and decoder remain in
use. Generate constants and compile outside the timed region, as for loading
the frozen model. Never compute outcome labels or change the original records.
"""
import argparse
from ctypes import PyDLL, c_int, py_object
import gc
import json
import os
from pathlib import Path
import platform
from random import Random
from statistics import median
import subprocess
import sysconfig
from tempfile import TemporaryDirectory
import budget

METHODS = ('plan','greedy','fixed','clockplan')


def branch(node):
    if not isinstance(node, list):
        return repr(float(node))
    k, threshold, left, right = node
    return f'(x[{k}] <= {threshold!r} ? {branch(left)} : {branch(right)})'


def compile_model(folder, model):
    def array(key):
        return '{'+','.join('{'+','.join(map(repr,model[key][k]))+'}' for k in ('900','1000'))+'}'
    with (folder/'weights.h').open('w') as header:
        print('constexpr double residuals[2][200] =',array('residuals'),';',file=header)
        print('constexpr double tuning[2][2] =',array('clock'),';',file=header)
        print('double probability(const double *x) { double z =',repr(model['offset']),';',file=header)
        for tree in model['trees']:
            print('z +=',branch(tree),';',file=header)
        print('return 1./(1.+std::exp(-z)); }',file=header)
    lib = folder/'fast.so'
    subprocess.run(['g++','-std=c++17','-O3','-ffp-contract=off','-shared','-fPIC',
                    '-I'+sysconfig.get_path('include'),'-I'+str(folder),
                    str(budget.BASE/'fast.cpp'),'-o',str(lib)],check=True)
    call = PyDLL(str(lib)).choose
    call.argtypes = [py_object,c_int,c_int,c_int,c_int]
    call.restype = c_int
    return call


class Compiled:
    def __init__(self,name,cap,model):
        self.cap = cap
        self.learned = name in ('plan','greedy')
        self.plan = name in ('plan','clockplan')

    def pick(self,pool,hz):
        return choose(pool,hz,self.cap,self.learned,self.plan)


def measure(r,ref,model):
    rng = Random(11471+r['seed']*3+int(r['mode']=='crest'))
    data = {m:[] for m in METHODS}
    for _ in range(3):
        order = list(METHODS)
        rng.shuffle(order)
        for m in order:
            raw,decisions,total,peak,history = budget.once(r,m,model)
            assert [i for i,v in decisions] == ref[m]['picks']
            assert len(raw)==3200 and raw.hex()==ref[m]['hex']
            assert len(history)==100
            data[m].append((total,peak,history))
    out = dict(seed=r['seed'],mode=r['mode'])
    fixed_us = (median(t for t,p,h in data['fixed'])+999)//1000
    for m in METHODS:
        times,peaks,histories = zip(*data[m])
        elapsed = histories[times.index(median(times))]
        out[m] = dict(cpu_ns=times,max_ns=peaks,elapsed_us=elapsed,
                      prefix25=sum(t<=25000 for t in elapsed),
                      prefix_fixed=sum(t<=fixed_us for t in elapsed))
    return out


def summary(streams,m):
    rows = [r[m] for r in streams]
    ms = [median(v['cpu_ns'])/1e6 for v in rows]
    return dict(median_ms=median(ms),largest_ms=max(ms),
                max_tick_ms=max(median(v['max_ns']) for v in rows)/1e6,
                total_ms=sum(ms),slots25=sum(v['prefix25'] for v in rows),
                slots_fixed=sum(v['prefix_fixed'] for v in rows),
                complete25=sum(v['prefix25']==100 for v in rows),
                complete_fixed=sum(v['prefix_fixed']==100 for v in rows))


def run(path):
    global choose
    if not __debug__ or path.exists():
        raise ValueError('Enable assertions and use a fresh output file')
    cpu = min(os.sched_getaffinity(0))
    os.sched_setaffinity(0,{cpu})
    model = budget.load()
    with TemporaryDirectory(dir=path.parent) as temp:
        choose = compile_model(Path(temp),model)
    original = budget.Picker
    rows = []
    try:
        budget.Picker = Compiled
        for seed in budget.TEST:
            folder = budget.BASE/'tables'/str(seed)
            logs = json.loads((folder/'cost.json').read_bytes())
            runs = json.loads((folder/'measurements.json').read_bytes())
            assert len(runs)==2 and {r['mode'] for r in runs}=={'crest','ramp'}
            for r in runs:
                assert r['seed']==seed
                gc.collect()
                gc.disable()
                try:
                    rows.append(measure(r,logs[r['mode']],model))
                finally:
                    gc.enable()
    finally:
        budget.Picker = original
    assert len(rows)==64
    stats = {m:summary(rows,m) for m in METHODS}
    compiler = subprocess.check_output(['g++','--version'],text=True).splitlines()[0]
    out = dict(cpu=cpu,compiler=compiler,python=platform.python_version(),
               architecture=platform.machine(),summary=stats,streams=rows)
    with path.open('x') as fp:
        json.dump(out,fp,separators=(',',':'))
        fp.write('\n')
    print(json.dumps(stats,indent=2))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('output',type=Path)
    run(cli.parse_args().output)
