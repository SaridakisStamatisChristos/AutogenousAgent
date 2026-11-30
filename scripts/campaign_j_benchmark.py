"""Fixed-work held-out timing and exact abstract costs, no speedup claim."""
import argparse,json,platform,statistics,time
from pathlib import Path
from autogenesis import invention_spaces as s

SEEDS=(371211,371212,371213,371214,371215,371216)
REPEATS=5


def timing(fn):
    out=[]
    for _ in range(REPEATS):
        start=time.perf_counter_ns();fn();out.append(time.perf_counter_ns()-start)
    return {'samples_ns':out,'median_ns':statistics.median(out)}


def exercise():
    rows=[]
    for domain in range(3):
        for seed in SEEDS:
            p={'version':1,'domain':domain,'seed':seed,'effort':4}
            obs=s.discover(p)
            if not s.verify(p,obs):raise RuntimeError('invalid invention replay')
            inputs=s.cases(domain,seed,'holdout')
            expected=[s.REF[domain](x) for x in inputs]
            def batch(name):
                out=[s.RUN[domain](name,x)[0] for x in inputs]
                if out!=expected:raise RuntimeError('benchmark output mismatch')
            # Rejected selections remain in study history and are not timed as
            # equivalent work. Never substitute a more favorable candidate.
            timings={}
            if obs['checks']['holdout']['selected']['correct']:
                for name in dict.fromkeys((obs['baseline'],obs['selected'])):
                    timings[name]=timing(lambda:batch(name))
                timings['independent_reference']=timing(lambda:[s.REF[domain](x) for x in inputs])
            rows.append({'domain':obs['domain'],'seed':seed,'objective':obs['objective'],
                'baseline':obs['baseline'],'selected':obs['selected'],'acceptance':obs['acceptance'],
                'baseline_holdout_cost':obs['baseline_cost'],'selected_holdout_cost':obs['holdout_cost'],
                'replication_cost':obs['replication_cost'],'baseline_replication_cost':obs['checks']['replication']['baseline']['cost'],
                'timings':timings,'negative_candidates':sum(not x['correct'] for x in obs['discovery'])})
    summary={}
    for domain in s.DOMAINS[:3]:
        data=[r for r in rows if r['domain']==domain]
        summary[domain]={'projects':len(data),'replicated_improvements':sum(r['acceptance']=='replicated_improvement' for r in data),
            'replicated_no_improvement':sum(r['acceptance']=='replicated_no_improvement' for r in data),
            'rejected':sum(r['acceptance']=='rejected' for r in data),
            'negative_discovery_candidates':sum(r['negative_candidates'] for r in data),
            'baseline_holdout_cost':sum(r['baseline_holdout_cost'] for r in data),
            'selected_holdout_cost':sum(r['selected_holdout_cost'] for r in data)}
    return {'python':platform.python_version(),'implementation':platform.python_implementation(),'platform':platform.platform(),
        'processor':platform.processor(),'seeds':list(SEEDS),'repeats':REPEATS,'cases_per_split':s.MAX_CASES,
        'scope':'same holdout inputs per arm; repeated wall-clock observations separate from exact counts; no novelty or performance superiority claim',
        'summary':summary,'trials':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k!='trials'},indent=2))
