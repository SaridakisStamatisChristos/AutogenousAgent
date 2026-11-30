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
# Fixed descriptive candidate predicates, selected before held-out execution.
PREDICATES={'cellular_automaton':('active_cells',8),'population_growth':('prey_final_milli',50000),
            'network_diffusion':('active_baseline',4),'resource_allocation':('unmet_baseline',8),
            'grammar_acceptance':('accepted_count',5),'edit_distance':('distance',8),
            'corpus_information':('entropy_microbits',2000000)}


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
    outcomes={f:[] for f in FAMILIES};seen=set();modes={m:0 for m in MODES}
    start=time.perf_counter()
    for tick in range(STEPS):
        candidates=[];mode=MODES[tick%len(MODES)]
        for f in FAMILIES:
            lab=REGISTRY[f];source=None;p=None
            if mode!='exploration':
                for source_id,params,ok,negative in reversed(outcomes[f]):
                    if not ok or mode=='negative_followup' and not negative:continue
                    if mode=='replication' and lab.followup_key!='seed':continue
                    p=next((x for x in lab.followups(params) if fingerprint(f,x) not in seen),None)
                    if p is not None:source=source_id;break
            if p is None:p=next(x for x in pools[f] if fingerprint(f,x) not in seen)
            candidates.append(dict(family=f,parameters=p,fingerprint=fingerprint(f,p),
                age=tick-1-last[f],visits=counts[f],failure_count=failures[f],
                novelty=1,cost=2,source=source,mode=mode if source else 'exploration'))
        selection=choose(candidates,policy)
        c=next(x for x in candidates if x['fingerprint']==selection['selected'])
        f=c['family'];lab=REGISTRY[f];obs=lab.execute(c['parameters'])
        ok=lab.verify(c['parameters'],obs)
        verified+=int(ok);failures[f]+=int(not ok)
        field,threshold=PREDICATES[f];negative=ok and obs[field]>threshold
        outcomes[f].append((tick+1,c['parameters'],ok,negative))
        seen.add(c['fingerprint']);modes[c['mode']]+=1
        wait=max(wait,max(tick-1-v for v in last.values()))
        counts[f]+=1;last[f]=tick
        history.append(c['fingerprint'])

    return {'verified':verified,'goals':STEPS,'cost_units':2*STEPS,'coverage':sum(v>0 for v in counts.values()),
            'worst_wait':wait,'minimum_visits':min(counts.values()),'counts':counts,'modes':modes,
            'negative_followups':modes['negative_followup'],'replications':modes['replication'],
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
                for k in ('coverage','worst_wait','minimum_visits','verified','negative_followups','replications')},'trials':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='trials'},indent=2))
