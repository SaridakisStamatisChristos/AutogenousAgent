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


def greedy(family,data):
    if family=='assignment':
        remaining=set(range(len(data))); w=[]
        for i,row in enumerate(data):
            j=min(remaining,key=lambda j:(row[j],j)); remaining.remove(j); w.append(j)
        return w
    values,cap=data; w=[]
    if family=='knapsack':
        for i in sorted(range(len(values)),key=lambda i:(-values[i][1],values[i][0],i)):
            if values[i][1]>0 and sum(values[j][0] for j in w)+values[i][0]<=cap: w.append(i)
    else:
        w=[i for i in sorted(range(len(values)),key=lambda i:(-values[i],i))[:cap] if values[i]>0]
    return sorted(w)


def bounded_search(family,data,effort,mode):
    # Same unit: visited partial search states, including root. A beam may
    # discard states; an interrupted search never claims optimality.
    n=len(data) if family=='assignment' else len(data[0])
    minimize=family=='assignment'
    best=list(range(n)) if minimize else []
    score=objective(family,data,best)
    work=0; frontier=[([],0)]
    def bound(prefix,depth):
        if minimize:
            left=set(range(n))-set(prefix)
            return sum(data[i][j] for i,j in enumerate(prefix))+sum(min(data[i][j] for j in left) for i in range(depth,n))
        vals,cap=data
        if family=='knapsack':
            if sum(vals[i][0] for i in prefix)>cap: return None
            return sum(vals[i][1] for i in prefix)+sum(max(0,v) for _,v in vals[depth:])
        if len(prefix)>cap: return None
        return sum(vals[i] for i in prefix)+sum(max(0,v) for v in vals[depth:])
    while frontier and work<effort:
        prefix,depth=frontier.pop(0); work+=1
        limit=bound(prefix,depth)
        if limit is None or (limit>=score if minimize else limit<=score): continue
        if depth==n:
            value=objective(family,data,prefix)
            if value<score if minimize else value>score: best,score=prefix,value
            continue
        if minimize: children=[(prefix+[i],depth+1) for i in range(n) if i not in prefix]
        else: children=[(prefix,depth+1),(prefix+[depth],depth+1)]
        if mode=='branch_bound': frontier=children+frontier
        else:
            frontier+=children
            frontier=[x for x in frontier if bound(*x) is not None]
            frontier.sort(key=lambda x:(bound(*x) if minimize else -bound(*x),-x[1],x[0]))
            frontier=frontier[:4]
    return dict(witness=best,objective=score,expansions=work,optimality='unknown')


def execute(family,p):
    data=instance(family,p)
    result=search(family,data,p['effort'])
    baseline=greedy(family,data)
    result['variants']={'greedy':{'witness':baseline,'objective':objective(family,data,baseline)},
                        'beam':bounded_search(family,data,p['effort'],'beam'),
                        'branch_bound':bounded_search(family,data,p['effort'],'branch_bound')}
    return result


def verify(family,p,obs):
    if type(obs) is not dict or set(obs)!={'witness','objective','expansions','search_complete','optimality','variants'}:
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
    if not (value==optimum if complete else (value>=optimum if family=='assignment' else value<=optimum)):
        return False
    variants=obs['variants']
    if type(variants) is not dict or set(variants)!={'greedy','beam','branch_bound'}: return False
    for name,candidate in variants.items():
        fields={'witness','objective'} if name=='greedy' else {'witness','objective','expansions','optimality'}
        if type(candidate) is not dict or set(candidate)!=fields: return False
        try: measured=objective(family,data,candidate['witness'])
        except ValueError: return False
        if not same(measured,candidate['objective']): return False
        if (measured<optimum if family=='assignment' else measured>optimum): return False
        if name!='greedy':
            if (type(candidate['expansions']) is not int or not 1<=candidate['expansions']<=p['effort'] or
                    candidate['optimality']!='unknown'): return False
    # Feasibility and objective use the independent enumeration; deterministic
    # search metrics additionally require exact replay of the bounded variants.
    expected=execute(family,p)
    return same(obs,expected)
