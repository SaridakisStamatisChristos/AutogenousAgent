"""Reproducible bounded lab probes; elapsed and Python heap are separate measures."""
import argparse
import json
import platform
import random
import statistics
import time
import tracemalloc
from pathlib import Path
from autogenesis.registry import REGISTRY, NEW_FAMILIES
from autogenesis.structure_lab import trace, counted_scan, counted_sorted, reference


def measure(fn):
    elapsed=[]
    for _ in range(5):
        start=time.perf_counter_ns(); fn(); elapsed.append(time.perf_counter_ns()-start)
    tracemalloc.start()
    try:
        fn(); _,peak=tracemalloc.get_traced_memory()
    finally: tracemalloc.stop()
    return {'samples_ns':elapsed,'median_ns':statistics.median(elapsed),'peak_python_heap_bytes':peak}


def exercise():
    rows=[]
    for f in NEW_FAMILIES:
        lab=REGISTRY[f]
        p=lab.sample(random.Random(20261130))
        if 'size' in p: p['size']=16 if lab.domain=='graph_theory' else 8
        if 'shape' in p: p['shape']=2
        if 'length' in p: p['length']=128
        if 'effort' in p: p['effort']=4096
        if 'constraints' in p: p['constraints']=0
        obs=lab.execute(p)
        if not lab.verify(p,obs): raise RuntimeError('benchmark certificate failed: '+f)
        rows.append({'family':f,'parameters':p,'execute':measure(lambda:lab.execute(p)),
                     'verify':measure(lambda:lab.verify(p,obs))})
    comparisons=[]
    for seed in (500001,500002,500003):
        ops=trace(seed,128,seed%3); expected=reference('priority_queue',ops)
        pair={}
        for name,fn in (('scan',counted_scan),('sorted',counted_sorted)):
            result=fn(ops)
            if result['outputs']!=expected: raise RuntimeError('unequal benchmark semantics')
            pair[name]={'comparisons':result['comparisons'],'peak_items':result['peak_items'],
                        **measure(lambda:fn(ops))}
        comparisons.append({'seed':seed,'operations':len(ops),'results':pair})
    return {'python':platform.python_version(),'platform':platform.platform(),
            'timing':'five same-host repeats; no speedup or SOTA claim',
            'memory':'separate tracemalloc Python heap probe, not process RSS',
            'laboratories':rows,'queue_comparisons':comparisons}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); result=exercise(); a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
