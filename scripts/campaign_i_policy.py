"""Paired held-out comparison of the actual opportunity selector on finite lab work.

Every arm executes 24 independently checked lab goals, each cost=2. Pools are
pre-generated per seed/family; timing is observational, not equal CPU time.
"""
import argparse,json,random,statistics,time
from pathlib import Path
from autogenesis.registry import REGISTRY
from autogenesis.store import fingerprint
from autogenesis.opportunity import choose,MODES
from autogenesis.director_types import assess

FAMILIES=('cellular_automaton','population_growth','network_diffusion',
          'resource_allocation','grammar_acceptance','edit_distance','corpus_information')
SEEDS=tuple(range(918301,918313))
STEPS=24


def trial(seed,policy):
    pools={}
    for i,f in enumerate(FAMILIES):
        lab=REGISTRY[f]
        assert lab.cost==2
        rng=random.Random(seed*100+i)
        values=[];seen=set()
        while len(values)<STEPS:
            p=lab.sample(rng);fp=fingerprint(f,p)
            if fp not in seen:seen.add(fp);values.append(p)
        pools[f]=values
    counts={f:0 for f in FAMILIES};last={f:-1 for f in FAMILIES}
    failures={f:0 for f in FAMILIES};wait=0;verified=0;history=[]
    start=time.perf_counter()
    for tick in range(STEPS):
        candidates=[]
        for f in FAMILIES:
            p=pools[f][counts[f]]
            candidates.append(dict(family=f,parameters=p,fingerprint=fingerprint(f,p),
                age=tick-1-last[f],visits=counts[f],failure_count=failures[f],
                novelty=1,cost=2,source=None,mode='exploration'))
        selection=choose(candidates,policy)
        c=next(x for x in candidates if x['fingerprint']==selection['selected'])
        f=c['family'];lab=REGISTRY[f];obs=lab.execute(c['parameters'])
        ok=lab.verify(c['parameters'],obs)
        verified+=int(ok);failures[f]+=int(not ok)
        wait=max(wait,max(tick-1-v for v in last.values()))
        counts[f]+=1;last[f]=tick
        history.append(c['fingerprint'])
    return {'verified':verified,'goals':STEPS,'cost_units':2*STEPS,'coverage':sum(v>0 for v in counts.values()),
            'worst_wait':wait,'minimum_visits':min(counts.values()),'counts':counts,
            'wall_seconds':time.perf_counter()-start,'fingerprints':history}


def paired_interval(values):
    rng=random.Random(222005)
    bootstrap=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(2000))
    return {'mean':statistics.mean(values),'bootstrap_95_percentile':[bootstrap[50],bootstrap[1949]],
            'min':min(values),'max':max(values)}


def exercise():
    rows=[]
    for seed in SEEDS:
        fair=trial(seed,'fair_v1');adaptive=trial(seed,'adaptive_v1')
        if fair['verified']!=STEPS or adaptive['verified']!=STEPS:raise RuntimeError('policy workload verification failed')
        rows.append({'seed':seed,'fair':fair,'adaptive':adaptive})
    return {'design':'paired fixed held-out seed pools; equal goal and abstract-cost budgets; exploratory intervals, not a superiority claim',
            'seeds':list(SEEDS),'per_arm_goals':STEPS*len(SEEDS),'per_arm_cost_units':STEPS*len(SEEDS)*2,
            'paired_adaptive_minus_fair':{k:paired_interval([r['adaptive'][k]-r['fair'][k] for r in rows])
                for k in ('coverage','worst_wait','minimum_visits','verified')},'trials':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='trials'},indent=2))
