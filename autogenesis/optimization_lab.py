"""Bounded integer optimization with explicit certificates, effort, and reference gaps."""
from itertools import combinations, permutations
import random
from .graph_lab import same


def instance(family,p):
    r=random.Random(p['seed']); n=p['size']
    if family=='knapsack':
        return [(r.randrange(0,10),r.randrange(-5,21)) for _ in range(n)],p['capacity']
    if family=='assignment':
        mode=p['constraints']
        rows=[[r.randrange(-5,21) for _ in range(n)] for _ in range(n)]
        if mode==1:
            for i in range(n):
                for j in range(n):
                    if i!=j and r.randrange(3)==0: rows[i][j]=None
        elif mode==2 and n:
            rows[0]=[None]*n
        elif mode==3:
            rows=[[0]*n for _ in range(n)]
        return rows
    return [r.randrange(-9,10) for _ in range(n)],p['capacity']


def objective(family,data,witness):
    if type(witness) is not list or any(type(x) is not int for x in witness):
        raise ValueError('invalid witness')
    if family=='assignment':
        n=len(data)
        if len(witness)!=n or sorted(witness)!=list(range(n)):
            raise ValueError('infeasible assignment')
        terms=[data[i][j] for i,j in enumerate(witness)]
        if any(v is None for v in terms): raise ValueError('forbidden assignment edge')
        return sum(terms)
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


def initial(family,data):
    if family!='assignment': return [],0
    w=list(range(len(data)))
    try: return w,objective(family,data,w)
    except ValueError: return None,None


def better(value,score,minimize):
    return score is None or (value<score if minimize else value>score)


def search(family,data,effort):
    # This exhaustive DFS deliberately visits forbidden assignments too:
    # full tree size and partial expansion counts are independent of data.
    minimize=family=='assignment'
    n=len(data) if minimize else len(data[0])
    best,score=initial(family,data); work=0; exhausted=False
    def visit(prefix,depth):
        nonlocal best,score,work,exhausted
        if work==effort:
            exhausted=True; return
        work+=1
        if depth==n:
            try: value=objective(family,data,prefix)
            except ValueError: return
            if better(value,score,minimize): best=prefix[:]; score=value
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
                search_complete=not exhausted,
                feasibility='feasible' if best is not None else 'unknown' if exhausted else 'infeasible',
                optimality='unknown' if exhausted else 'infeasible' if best is None else 'exact')


def exact(family,data):
    if family=='assignment':
        # No producer search or bounds: complete permutation enumeration.
        vals=[]
        for w in permutations(range(len(data))):
            terms=[data[i][j] for i,j in enumerate(w)]
            if all(x is not None for x in terms): vals.append(sum(terms))
        return min(vals,default=None)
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
        for row in data:
            options=[j for j in remaining if row[j] is not None]
            if not options: return None
            j=min(options,key=lambda j:(row[j],j)); remaining.remove(j); w.append(j)
        return w
    values,cap=data; w=[]
    if family=='knapsack':
        for i in sorted(range(len(values)),key=lambda i:(-values[i][1],values[i][0],i)):
            if values[i][1]>0 and sum(values[j][0] for j in w)+values[i][0]<=cap: w.append(i)
    else:
        w=[i for i in sorted(range(len(values)),key=lambda i:(-values[i],i))[:cap] if values[i]>0]
    return sorted(w)


def bounded_search(family,data,effort,mode):
    n=len(data) if family=='assignment' else len(data[0])
    minimize=family=='assignment'
    best,score=initial(family,data)
    work=0; frontier=[([],0)]
    def bound(prefix,depth):
        if minimize:
            selected=[data[i][j] for i,j in enumerate(prefix)]
            if any(x is None for x in selected): return None
            left=set(range(n))-set(prefix); total=sum(selected)
            for i in range(depth,n):
                choices=[data[i][j] for j in left if data[i][j] is not None]
                if not choices: return None
                total+=min(choices)
            return total
        vals,cap=data
        if family=='knapsack':
            if sum(vals[i][0] for i in prefix)>cap: return None
            return sum(vals[i][1] for i in prefix)+sum(max(0,v) for _,v in vals[depth:])
        if len(prefix)>cap: return None
        return sum(vals[i] for i in prefix)+sum(max(0,v) for v in vals[depth:])
    while frontier and work<effort:
        prefix,depth=frontier.pop(0); work+=1
        limit=bound(prefix,depth)
        if limit is None or (score is not None and not better(limit,score,minimize)): continue
        if depth==n:
            value=objective(family,data,prefix)
            if better(value,score,minimize): best,score=prefix,value
            continue
        if minimize: children=[(prefix+[i],depth+1) for i in range(n) if i not in prefix]
        else: children=[(prefix,depth+1),(prefix+[depth],depth+1)]
        if mode=='branch_bound': frontier=children+frontier
        else:
            frontier+=children
            frontier=[x for x in frontier if bound(*x) is not None]
            frontier.sort(key=lambda x:(bound(*x) if minimize else -bound(*x),-x[1],x[0]))
            frontier=frontier[:4]
    return dict(witness=best,objective=score,expansions=work,optimality='unknown',
                feasibility='feasible' if best is not None else 'unknown')


def gap(value,optimum,minimize):
    if value is None or optimum is None: return None
    return value-optimum if minimize else optimum-value


def execute(family,p):
    data=instance(family,p)
    result=search(family,data,p['effort'])
    baseline=greedy(family,data)
    result['variants']={'greedy':{'witness':baseline,'objective':None if baseline is None else objective(family,data,baseline),
                                  'feasibility':'unknown' if baseline is None else 'feasible'},
                        'beam':bounded_search(family,data,p['effort'],'beam'),
                        'branch_bound':bounded_search(family,data,p['effort'],'branch_bound')}
    optimum=exact(family,data)
    result['reference_optimum']=optimum
    result['reference_feasible']=optimum is not None
    result['direction']='minimize' if family=='assignment' else 'maximize'
    result['gap']=gap(result['objective'],optimum,family=='assignment')
    for candidate in result['variants'].values():
        candidate['gap']=gap(candidate['objective'],optimum,family=='assignment')
    return result


def verify(family,p,obs):
    fields={'witness','objective','expansions','search_complete','optimality','variants','feasibility',
            'reference_optimum','reference_feasible','direction','gap'}
    if type(obs) is not dict or set(obs)!=fields: return False
    data=instance(family,p); optimum=exact(family,data); minimize=family=='assignment'
    if (not same(obs['reference_optimum'],optimum) or not same(obs['reference_feasible'],optimum is not None)
            or obs['direction']!=('minimize' if minimize else 'maximize')): return False
    def certificate(candidate):
        w=candidate['witness']; v=candidate['objective']
        if w is None:
            return v is None and candidate['gap'] is None and candidate['feasibility'] in ('unknown','infeasible')
        try: measured=objective(family,data,w)
        except ValueError: return False
        return (same(measured,v) and optimum is not None and not better(v,optimum,minimize)
                and same(candidate['gap'],gap(v,optimum,minimize)) and candidate['feasibility']=='feasible')
    if not certificate(obs): return False
    n=p['size']; total=level=1
    for i in range(n):
        level*=n-i if minimize else 2
        total+=level
    complete=total<=p['effort']
    if not same(obs['expansions'],min(total,p['effort'])) or not same(obs['search_complete'],complete): return False
    expected_status='unknown' if not complete else 'infeasible' if optimum is None else 'exact'
    if obs['optimality']!=expected_status or (complete and not same(obs['objective'],optimum)): return False
    if obs['feasibility']!=('feasible' if obs['witness'] is not None else 'infeasible' if complete else 'unknown'): return False
    variants=obs['variants']
    if type(variants) is not dict or set(variants)!={'greedy','beam','branch_bound'}: return False
    for name,candidate in variants.items():
        fields={'witness','objective','feasibility','gap'}
        if name!='greedy': fields|={'expansions','optimality'}
        if type(candidate) is not dict or set(candidate)!=fields or not certificate(candidate): return False
        if candidate['feasibility']=='infeasible': return False
        if name!='greedy' and (type(candidate['expansions']) is not int or not 1<=candidate['expansions']<=p['effort'] or candidate['optimality']!='unknown'): return False
    # Deterministic cost/strategy replay supplements the independent
    # permutation/subset enumeration and objective certificate checks.
    return same(obs,execute(family,p))
