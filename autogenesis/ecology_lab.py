"""Synthetic bounded populations and cellular automata, not empirical ecology.

Population state is integer milli-units, with explicitly rounded nonnegative
flows. The refinement comparison varies only the discrete time step.
"""
from fractions import Fraction as F
from .science_common import draws, evidence, check_record

CAP=100_000


def inputs(family,p):
    if family=='cellular_automaton':
        return dict(width=p['width'],rule=p['rule'],steps=p['steps'],boundary='periodic',
                    initial=draws(family,p['seed'],'discovery',0,p['width'],2))
    return dict(model=family,capacity_milli=CAP,initial_prey_milli=p['prey']*1000,
                initial_predator_milli=p.get('predator',0)*1000,
                growth_quarters=p['growth'],interaction_quarters=p.get('interaction',0),
                mortality_quarters=p.get('mortality',0),coarse_steps=p['steps'],horizon=1)


def population(family,p,n,oracle=False):
    x=p['prey']*1000;y=p.get('predator',0)*1000
    rows=[[x,y]]
    for _ in range(n):
        if oracle:
            birth=int(F(p['growth'],4*n)*x*F(CAP-x,CAP))
            pred=int(F(p.get('interaction',0),4*n)*x*F(y,CAP))
            death=int(F(p.get('mortality',0),4*n)*y)
            recruit=min(CAP-y,pred//2)
        else:
            birth=p['growth']*x*(CAP-x)//(4*n*CAP)
            pred=p.get('interaction',0)*x*y//(4*n*CAP)
            death=p.get('mortality',0)*y//(4*n)
            recruit=min(CAP-y,pred//2)
        x,y=x+birth-pred,y+recruit-death
        if not (0<=x<=CAP and 0<=y<=CAP):
            raise ArithmeticError('population invariant failed')
        rows.append([x,y])
    return rows


def evolve(initial,rule,steps,oracle=False):
    width=len(initial)
    rows=[list(initial)]
    if not oracle:
        a=list(initial)
        for _ in range(steps):
            a=[(rule>>(4*a[(i-1)%width]+2*a[i]+a[(i+1)%width]))&1
               for i in range(width)]
            rows.append(a)
    else:
        mask=sum(v<<i for i,v in enumerate(initial))
        for _ in range(steps):
            new=0
            for i in range(width):
                neighborhood=((mask>>((i-1)%width)&1)<<2)|((mask>>i&1)<<1)|(mask>>((i+1)%width)&1)
                if rule&(1<<neighborhood): new|=1<<i
            mask=new
            rows.append([(mask>>i)&1 for i in range(width)])
    return rows


def evaluate(family,p,oracle=False):
    data=inputs(family,p)
    if family=='cellular_automaton':
        initial=data['initial']
        other=initial[:];other[0]^=1
        a=evolve(initial,p['rule'],p['steps'],oracle)
        b=evolve(other,p['rule'],p['steps'],oracle)
        return dict(evidence=evidence('simulation',
            'Synchronous deterministic elementary cellular automaton; periodic ring, one-bit initial perturbation.',
            {'state':'binary cells','time':'discrete generation'},
            'Hamming-distance sensitivity to one changed initial cell; no discretization error for this discrete model.'),
            trajectory=a,perturbed_trajectory=b,active_cells=sum(a[-1]),
            final_hamming=sum(x!=y for x,y in zip(a[-1],b[-1])),steps=p['steps'])
    n=p['steps'];coarse=population(family,p,n,oracle);fine=population(family,p,2*n,oracle)
    difference=[abs(a-b) for a,b in zip(coarse[-1],fine[-1])]
    return dict(evidence=evidence('simulation',
        'Synthetic logistic prey growth and optional bounded predation, mortality and recruitment; integer flow rounding; no empirical calibration.',
        {'population':'milli-units','time':'normalized horizon','capacity':'100 synthetic units per species'},
        'Endpoint sensitivity under step halving; rounding and model assumptions, not statistical uncertainty.'),
        coarse=coarse,fine=fine,endpoint_sensitivity_milli=difference,
        prey_final_milli=fine[-1][0],predator_final_milli=fine[-1][1],
        nonnegative=True,capacity_respected=True)


def execute(family,p): return evaluate(family,p)


def verify(family,p,obs): return check_record(obs,evaluate(family,p,True))
