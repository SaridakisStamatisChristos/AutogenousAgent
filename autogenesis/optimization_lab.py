"""Bounded integer optimization, with explicit effort and independent enumeration."""
from itertools import combinations, permutations
import random
from .graph_lab import same


def instance(family,p):
    r=random.Random(p['seed']); n=p['size']
    if family=='knapsack':
        return [(r.randrange(0,10),r.randrange(-5,21)) for _ in range(n)],p['capacity']
    if family=='assignment':
        return [[r.randrange(-5,21) for _ in range(n)] for _ in range(n)]
    return [r.randrange(-9,10) for _ in range(n)],p['capacity']


def objective(family,data,witness):
    if type(witness) is not list or any(type(x) is not int for x in witness):
        raise ValueError('invalid witness')
    if family=='assignment':
        n=len(data)
        if len(witness)!=n or sorted(witness)!=list(range(n)):
            raise ValueError('infeasible assignment')
        return sum(data[i][j] for i,j in enumerate(witness))
    values,cap=data; n=len(values)
    if witness!=sorted(set(witness)) or any(not 0<=x<n for x in witness):
        raise ValueError('invalid subset')
    if family=='knapsack':
        if sum(values[i][0] for i in witness)>cap:
            raise ValueError('infeasible knapsack')
        return sum(values[i][1] for i in witness)
    if len(witness)>cap:
        raise ValueError('infeasible subset')
    return sum(values[i] for i in witness)


def search(family,data,effort):
    # Bounded deterministic DFS; exhaustion is never reported as a proof.
    if family=='assignment':
        n=len(data); best=list(range(n)); minimize=True
    else:
        n=len(data[0]); best=[]; minimize=False
    score=objective(family,data,best); work=0; exhausted=False
    def visit(prefix,depth):
        nonlocal best,score,work,exhausted
        if work==effort:
            exhausted=True; return
        work+=1
        if depth==n:
            try: value=objective(family,data,prefix)
            except ValueError: return
            if (value<score if minimize else value>score):
                best=prefix[:]; score=value
            return
        if minimize:
            for i in range(n):
                if i not in prefix:
                    visit(prefix+[i],depth+1)
                    if exhausted: return
        else:
            visit(prefix,depth+1)
            if not exhausted: visit(prefix+[depth],depth+1)
    visit([],0)
    return dict(witness=best,objective=score,expansions=work,
                search_complete=not exhausted,optimality='unknown' if exhausted else 'exact')


def exact(family,data):
    if family=='assignment':
        return min(sum(data[i][j] for i,j in enumerate(w))
                   for w in permutations(range(len(data))))
    values,cap=data; n=len(values); best=0
    for k in range(n+1):
        for w in combinations(range(n),k):
            if family=='knapsack':
                if sum(values[i][0] for i in w)<=cap:
                    best=max(best,sum(values[i][1] for i in w))
            elif k<=cap:
                best=max(best,sum(values[i] for i in w))
    return best


def execute(family,p):
    return search(family,instance(family,p),p['effort'])


def verify(family,p,obs):
    if type(obs) is not dict or set(obs)!={'witness','objective','expansions','search_complete','optimality'}:
        return False
    data=instance(family,p)
    try: value=objective(family,data,obs['witness'])
    except ValueError: return False
    if type(obs['objective']) is not int or value!=obs['objective']:
        return False
    n=p['size']
    total=1; level=1
    for i in range(n):
        level*=n-i if family=='assignment' else 2
        total+=level
    complete=total<=p['effort']
    if not same(obs['expansions'],min(total,p['effort'])) or not same(obs['search_complete'],complete):
        return False
    if obs['optimality']!=('exact' if complete else 'unknown'):
        return False
    optimum=exact(family,data)
    return value==optimum if complete else (value>=optimum if family=='assignment' else value<=optimum)
