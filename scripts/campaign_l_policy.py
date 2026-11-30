"""Fixed, matched abstract-cost policy study; actual checked lab executions."""
import argparse,json,random,time,platform,statistics
from pathlib import Path
from autogenesis.registry import REGISTRY,EXPANSION_FAMILIES
from autogenesis.portfolio import Portfolio,Rule
from autogenesis.store import fingerprint,canon
from autogenesis.director import DEFAULT_HYPOTHESES
from autogenesis.director_types import assess,digest,hypothesis
from scripts.campaign_i_policy import paired_interval

FAMILIES=tuple(EXPANSION_FAMILIES)+('general_invention',)
SEEDS=tuple(range(762810,762818))
BUDGET=128
# Weights are fixed before executing the held-out pools.
WEIGHTS={f:(3 if f in ('graph_invariants','cellular_automaton','sampling_estimator','general_invention') else 1) for f in FAMILIES}
PROFILE=Portfolio('heldout_weighted',tuple(Rule(f,WEIGHTS[f],None) for f in FAMILIES),False,'fair_v1')
PREDICATES=[hypothesis({'version':1,'scope':{},'parent':None,**h}) for h in DEFAULT_HYPOTHESES]


def pools(seed):
    out={}
    for i,f in enumerate(FAMILIES):
        rng=random.Random(seed*1009+i);lab=REGISTRY[f];values=[];seen=set()
        # A family cannot consume more cases than its total abstract budget.
        length=BUDGET//lab.cost+1
        for _ in range(length*32):
            p=lab.sample(rng)
            if f=='general_invention':p={**p,'domain':len(values)%4,'effort':4}
            fp=fingerprint(f,p)
            if fp in seen:continue
            seen.add(fp);values.append(p)
            if len(values)==length:break
        if len(values)!=length:raise RuntimeError('fixed pool exhausted: '+f)
        out[f]=values
    return out


def trial(seed,inputs,weighted):
    counts={f:0 for f in FAMILIES};budget=BUDGET;history=[]
    tested=set();counterexamples=set();symbolic_candidates=set();symbolic_refuted=set()
    improved=0;verified=0;failures=0;timeouts=0;methods={};start=time.perf_counter()
    while budget:
        eligible=tuple(f for f in FAMILIES if REGISTRY[f].cost<=budget)
        if not eligible:raise RuntimeError('cost budget not exactly spendable')
        preferred=PROFILE.preferred(counts,eligible) if weighted else tuple(f for f in eligible if counts[f]==min(counts[x] for x in eligible))
        f=preferred[0];lab=REGISTRY[f];p=inputs[f][counts[f]]
        counts[f]+=1;budget-=lab.cost
        started=time.perf_counter_ns();ok=False;error=None;obs=None
        try:
            obs=lab.execute(p);ok=lab.verify(p,obs)
        except TimeoutError:
            timeouts+=1;error='timeout'
        except (ValueError,TypeError,ArithmeticError,RuntimeError,KeyError) as exc:
            error=type(exc).__name__
        verified+=int(ok);failures+=int(not ok)
        if ok:
            methods[lab.method_class]=methods.get(lab.method_class,0)+1
            for h in PREDICATES:
                verdict=assess(h,{'family':f,'status':'verified','parameters':p,'observations':obs})
                if verdict in ('supports','counterexample'):
                    tested.add(digest(h))
                    if verdict=='counterexample':counterexamples.add((digest(h),fingerprint(f,p)))
            if f=='general_invention':
                if obs['acceptance']=='replicated_improvement':improved+=1
                for c in obs.get('candidates',[]):
                    key=digest(c['predicate']);symbolic_candidates.add(key)
                    if c['verdict']=='counterexample':symbolic_refuted.add(key)
        history.append({'family':f,'parameters':p,'fingerprint':fingerprint(f,p),'cost':lab.cost,
                        'verified':ok,'error':error,'observation_sha256':digest(obs) if obs is not None else None,
                        'wall_ns':time.perf_counter_ns()-started})
    return {'goals':len(history),'cost_units':BUDGET,'coverage':sum(v>0 for v in counts.values()),'counts':counts,
        'verified':verified,'failed':failures,'timeout_exceptions':timeouts,'failure_rate':failures/len(history),
        'tested_fixed_hypotheses':len(tested),'valid_predicate_counterexamples':len(counterexamples),
        'symbolic_unique_candidates':len(symbolic_candidates),'symbolic_refuted_candidates':len(symbolic_refuted),
        'replicated_algorithm_improvements':improved,'checked_method_counts':methods,
        'wall_seconds':time.perf_counter()-start,'trials':history}


def exercise():
    rows=[]
    for seed in SEEDS:
        inputs=pools(seed)
        fair=trial(seed,inputs,False);weighted=trial(seed,inputs,True)
        rows.append({'seed':seed,'pool_sha256':digest(inputs),'fixed_fair':fair,'weighted':weighted})
    metrics=('goals','coverage','verified','failed','timeout_exceptions','failure_rate','tested_fixed_hypotheses',
             'valid_predicate_counterexamples','symbolic_unique_candidates','symbolic_refuted_candidates','replicated_algorithm_improvements')
    return {'design':'fixed paired held-out pools; equal abstract cost; procedural fair baseline versus actual v2 weighted selector; not an end-to-end scheduler comparison',
        'weights':WEIGHTS,'seeds':list(SEEDS),'per_arm_cost_units':BUDGET*len(SEEDS),
        'python':platform.python_version(),'platform':platform.platform(),
        'per_arm_totals':{arm:{m:sum(r[arm][m] for r in rows) for m in metrics if m!='failure_rate'} for arm in ('fixed_fair','weighted')},
        'paired_weighted_minus_fair':{m:paired_interval([r['weighted'][m]-r['fixed_fair'][m] for r in rows]) for m in metrics},
        'scope':'fixed predicates and finite generated identities; rediscovery not novelty; wall time and abstract cost not equivalent; timeout exceptions only, no separate deadline for trusted finite kernels',
        'rows':rows}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();r=exercise();a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='rows'},indent=2))
