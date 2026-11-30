"""Reproducible bounded-domain measurement; no speedup or SOTA claim."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import platform
import resource
import statistics
import time
import tracemalloc
from autogenesis.labs import run, independently_verify


def cases():
    yield 'graph_exhaustive', 'graph_topology', [
        dict(version=1,n=n,pattern=0,seed=mask) for n in range(6)
        for mask in range(1<<(n*(n-1)//2))]
    yield 'graph_larger', 'graph_topology', [
        dict(version=1,n=n,pattern=pattern,seed=seed)
        for n in (6,12) for pattern in range(1,7) for seed in (17,91)]
    yield 'weighted', 'graph_shortest_paths', [
        dict(version=1,n=16,pattern=pattern,seed=seed,source=seed%16)
        for pattern in range(7) for seed in (17,91,993)]
    yield 'structures', 'data_structure_trace', [
        dict(version=1,kind=kind,length=64,seed=seed,phase=phase)
        for kind in range(4) for seed in (17,91,993) for phase in range(3)]
    yield 'optimization', 'combinatorial_optimization', [
        dict(version=1,kind=kind,n=7,pattern=pattern,seed=seed,split=1,effort=128)
        for kind in range(3) for pattern in range(4) for seed in (17,91,993)]


def exercise(family,p):
    observation=run(family,p).observations
    ok,reason=independently_verify(family,p,observation)
    if not ok:
        raise RuntimeError(f'{family} {p}: {reason}')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report={'python':platform.python_version(),'platform':platform.platform(),
            'timing':'execute plus independent verifier; 3 repetitions; no tracemalloc during timing','cases':[]}
    for name,family,params in cases():
        durations=[]
        for _ in range(3):
            start=time.perf_counter_ns()
            for p in params:
                exercise(family,p)
            durations.append(time.perf_counter_ns()-start)
        tracemalloc.start()
        for p in params:
            exercise(family,p)
        _,peak=tracemalloc.get_traced_memory()
        tracemalloc.stop()
        report['cases'].append(dict(name=name,family=family,parameter_cases=len(params),
                                    timing_repetitions=3,median_batch_ns=statistics.median(durations),
                                    max_batch_ns=max(durations),peak_python_bytes=peak,
                                    process_peak_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024))
    args.output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
