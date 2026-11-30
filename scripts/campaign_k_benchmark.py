"""Measure bounded trusted worker overhead and replay; no performance claim."""
import argparse,json,platform,statistics,time
from pathlib import Path
from autogenesis import composition as c


def exercise():
    rows=[]
    for metric in range(2):
        for size in (2,4,8):
            p={'version':1,'proposal':1,'run':0,'seed':372021,'metric':metric,'size_min':size,'size_max':size,'shape':7,'cases':8}
            direct=c.execute(p);samples=[];hidden_samples=[];oracle_samples=[]
            for _ in range(5):
                start=time.perf_counter_ns();observed=c.isolated(p,'discovery');samples.append(time.perf_counter_ns()-start)
                start=time.perf_counter_ns();hidden=c.isolated(p,'hidden');hidden_samples.append(time.perf_counter_ns()-start)
                start=time.perf_counter_ns();ok=c.verify(p,observed) and c.verify_hidden(p,hidden);oracle_samples.append(time.perf_counter_ns()-start)
                if observed!=direct or not ok:raise RuntimeError('independent composed replay differs')
            rows.append({'metric':c.METRICS[metric],'size':size,'cases_per_partition':8,
                'bound_cost':c.estimate(size,8),'discovery_worker_ns':samples,'hidden_worker_ns':hidden_samples,
                'independent_oracle_ns':oracle_samples,'median_worker_ns':statistics.median(samples),
                'median_hidden_ns':statistics.median(hidden_samples),'median_oracle_ns':statistics.median(oracle_samples)})
    return {'python':platform.python_version(),'system':platform.platform(),'repeats':5,'workloads':len(rows),
        'scope':'single hosted environment; separate trusted subprocess and independent oracle wall-clock observations, not a superiority claim',
        'rows':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
