"""Finite probability distributions and preregistered pseudorandom estimation.

The two primary estimates use a fixed simultaneous 95% Hoeffding policy
(Bonferroni, alpha=0.025 each). Coverage repetitions are descriptive, not
additional hypothesis tests. Exact finite reference distributions are rational.
"""
from fractions import Fraction as F
from math import comb, factorial
from collections import Counter
from itertools import product
from .science_common import (SCALE, ratio, scaled, draws, trial_seed, evidence,
                             ceil_sqrt_ratio, binomial_weights, check_record)

REPLICATES=8


def inputs(family,p):
    return dict(model=family,parameters=p,split=['discovery','holdout'],
                coverage_replicates_per_split=REPLICATES,
                primary_alpha_ppm=25000,simultaneous_alpha_ppm=50000)


def distribution(family,p):
    n=p['steps']
    if family=='random_walk':
        return list(range(-n,n+1,2)),[comb(n,k) for k in range(n+1)],2**n
    if family=='occupancy':
        b=p['bins']
        # Number of maps onto k chosen bins, by inclusion-exclusion.
        w=[comb(b,k)*sum((-1)**j*comb(k,j)*(k-j)**n for j in range(k+1))
           for k in range(b+1)]
        return list(range(b+1)),w,b**n
    return [0,1],[8-p['success_eighths'],p['success_eighths']],8


def reference_distribution(family,p):
    n=p['steps']
    if family=='random_walk':
        d={0:1}
        for _ in range(n):
            new=Counter()
            for k,v in d.items():
                new[k-1]+=v;new[k+1]+=v
            d=new
        keys=list(range(-n,n+1,2))
        return keys,[d[k] for k in keys],sum(d.values())
    if family=='occupancy':
        b=p['bins']; d=[1]+[0]*b
        for _ in range(n):
            d=[d[k]*k+(d[k-1]*(b-k+1) if k else 0) for k in range(b+1)]
        return list(range(b+1)),d,sum(d)
    return [0,1],[sum(i>=p['success_eighths'] for i in range(8)),
                   sum(i<p['success_eighths'] for i in range(8))],8


def event(family,p,k):
    if family=='random_walk': return k>=0
    if family=='occupancy': return k==min(p['steps'],p['bins'])
    return k==1


def sample(family,p,phase,replicate):
    n=p['samples']; steps=1 if family=='sampling_estimator' else p['steps']
    b=2 if family=='random_walk' else p['bins'] if family=='occupancy' else 8
    stream=draws(family,p['seed'],phase,replicate,n*steps,b)
    out=[]
    for i in range(0,len(stream),steps):
        group=stream[i:i+steps]
        if family=='random_walk': out.append(2*sum(group)-steps)
        elif family=='occupancy': out.append(len(set(group)))
        else: out.append(int(group[0]<p['success_eighths']))
    return out


def reference_sample(family,p,phase,replicate):
    n=p['samples']; steps=1 if family=='sampling_estimator' else p['steps']
    b=2 if family=='random_walk' else p['bins'] if family=='occupancy' else 8
    stream=iter(draws(family,p['seed'],phase,replicate,n*steps,b))
    out=[]
    for _ in range(n):
        if family=='random_walk':
            x=0
            for _ in range(steps): x+=1 if next(stream) else -1
        elif family=='occupancy':
            mask=0
            for _ in range(steps): mask|=1<<next(stream)
            x=mask.bit_count()
        else: x=1 if next(stream) in range(p['success_eighths']) else 0
        out.append(x)
    return out


def interval(k,n):
    # 2.191014 > ln(80)/2. Ceiling preserves a conservative outward radius.
    radius=ceil_sqrt_ratio(2191014*SCALE,n)
    lo=max(0,(k*SCALE)//n-radius)
    hi=min(SCALE,(k*SCALE+n-1)//n+radius)
    return [lo,hi]


def contains(ci,a,b):
    return ci[0]*b<=a*SCALE<=ci[1]*b


def metadata(family):
    return evidence('stochastic_estimate',
        'Synthetic independent pseudorandom trials; registered finite distribution; fixed discovery/holdout namespaces.',
        {'probability':'ppm','effect':'signed ppm estimate minus exact event probability'},
        'Simultaneous nominal >=95% Hoeffding/Bonferroni for two primary estimates under IID assumptions; coverage repetitions descriptive, exact binomial reference.')


def result(family,p,dist,sampler,reference=False):
    keys,weights,den=dist
    a=sum(w for k,w in zip(keys,weights) if event(family,p,k))
    prob=F(a,den); n=p['samples']
    # reduce the rational for exact binomial coverage
    q,r=prob.numerator,prob.denominator
    covers=binomial_weights(n,q,r)
    coverage=F(sum(w for k,w in enumerate(covers) if contains(interval(k,n),q,r)),r**n)
    rows={}
    for phase in ('discovery','holdout'):
        values=sampler(family,p,phase,0)
        if reference:
            histogram=[sum(v==key for v in values) for key in keys]
        else:
            c=Counter(values);histogram=[c[key] for key in keys]
        k=sum(event(family,p,x) for x in values)
        counts=[sum(event(family,p,x) for x in sampler(family,p,phase,i))
                for i in range(1,REPLICATES+1)]
        ci=interval(k,n)
        rows[phase]=dict(seed_namespace_hex=format(trial_seed(family,p['seed'],phase,0),'032x'),
                         sample_size=n,histogram=histogram,successes=k,estimate_ppm=ratio(k,n),
                         effect_ppm=scaled(F(k,n)-prob),interval_ppm=ci,
                         primary_contains_exact=contains(ci,q,r),coverage_counts=counts,
                         coverage_successes=sum(contains(interval(c,n),q,r) for c in counts))
    return dict(evidence=metadata(family),support=keys,exact_weights=weights,exact_denominator=den,
                exact_event_probability=[q,r],exact_event_ppm=scaled(prob),
                exact_interval_coverage_ppm=scaled(coverage),splits=rows,
                sample_size=n,holdout_effect_ppm=rows['holdout']['effect_ppm'],
                holdout_coverage_successes=rows['holdout']['coverage_successes'],
                coverage_replicates=REPLICATES,primary_alpha_ppm=25000,
                simultaneous_alpha_ppm=50000)


def execute(family,p):
    return result(family,p,distribution(family,p),sample)


def verify(family,p,obs):
    dist=reference_distribution(family,p)
    if sum(dist[1])!=dist[2] or min(dist[1])<0: return False
    return check_record(obs,result(family,p,dist,reference_sample,True))
