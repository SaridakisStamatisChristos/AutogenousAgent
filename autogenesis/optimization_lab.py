"""Finite optimization: bounded search, independently enumerated certificates."""
from __future__ import annotations

from itertools import permutations
import random
from functools import lru_cache
from .graph_lab import _same


def instance(p):
    r=random.Random(p['seed']+1000003*p['split'])
    n,kind,pattern=p['n'],p['kind'],p['pattern']
    if kind==0:
        weights=[r.randrange(1,10) for _ in range(n)]
        values=[r.randrange(0,20) for _ in range(n)]
        capacity=0 if pattern==1 else sum(weights)//2
        if pattern==2:
            values=[5]*n
        if pattern==3:
            capacity=sum(weights)
        return {'weights':weights,'values':values,'capacity':capacity}
    if kind==1:
        costs=[[r.randrange(1,20) for _ in range(n)] for _ in range(n)]
        if pattern==1 and n:
            costs[0]=[-1]*n
        elif pattern==2:
            costs=[[5]*n for _ in range(n)]
        elif pattern==3:
            costs=[[v if r.randrange(3) else -1 for v in row] for row in costs]
        return {'costs':costs}
    edges=[[a,b] for a in range(n) for b in range(a+1,n)
           if pattern==1 or (pattern!=2 and r.randrange(2))]
    return {'edges':edges}


def children(kind,n,data,state):
    i=len(state)
    if kind==1:
        return [state+(j,) for j in range(n) if j not in state and data['costs'][i][j]>=0]
    choices=[state+(0,)]
    if kind==0:
        weight=sum(w for w,x in zip(data['weights'],state) if x)
        if weight+data['weights'][i]<=data['capacity']:
            choices.append(state+(1,))
    elif not any(b==i and state[a] for a,b in data['edges']):
        choices.append(state+(1,))
    return choices


def score(kind,data,state):
    if kind==0:
        return sum(v*x for v,x in zip(data['values'],state))
    if kind==1:
        return -sum(data['costs'][i][j] for i,j in enumerate(state))
    return sum(state)


def bound(kind,n,data,state):
    value=score(kind,data,state)
    if kind==0:
        return value+sum(data['values'][len(state):])
    if kind==1:
        return value  # costs are nonnegative; negative objective is maximized internally
    return value+n-len(state)


def search(kind,n,data,effort,mode):
    frontier=[()]
    best=None
    expansions=0
    discarded=False
    while frontier and expansions<effort:
        state=frontier.pop()
        expansions+=1
        if best is not None and bound(kind,n,data,state)<=score(kind,data,best):
            continue
        if len(state)==n:
            if best is None or score(kind,data,state)>score(kind,data,best):
                best=state
            continue
        next_states=children(kind,n,data,state)
        frontier.extend(next_states)
        frontier.sort(key=lambda s:(bound(kind,n,data,s),score(kind,data,s),s))
        width={'greedy':1,'beam':4,'branch_bound':None}[mode]
        if width is not None and len(frontier)>width:
            discarded=True
            frontier=frontier[-width:]
    exhausted=not frontier and not discarded
    value=None if best is None else score(kind,data,best)*(-1 if kind==1 else 1)
    return {'certificate':None if best is None else list(best),'objective':value,
            'expansions':expansions,'complete':exhausted,
            'status':('optimal' if exhausted else 'feasible') if best is not None else
                     ('infeasible' if exhausted else 'unknown')}


def oracle(kind,n,data):
    if kind==1:
        values=[sum(data['costs'][i][j] for i,j in enumerate(s)) for s in permutations(range(n))
                if all(data['costs'][i][j]>=0 for i,j in enumerate(s))]
        return min(values) if values else None
    best=0
    for mask in range(1<<n):
        selected={i for i in range(n) if mask & (1<<i)}
        if kind==0:
            if sum(data['weights'][i] for i in selected)>data['capacity']:
                continue
            value=sum(data['values'][i] for i in selected)
        else:
            if any(a in selected and b in selected for a,b in data['edges']):
                continue
            value=len(selected)
        best=max(best,value)
    return best


def certificate_value(kind,n,data,cert):
    if type(cert) is not list or len(cert)!=n or any(type(x) is not int for x in cert):
        raise ValueError('malformed certificate')
    if kind==1:
        if sorted(cert)!=list(range(n)) or any(data['costs'][i][j]<0 for i,j in enumerate(cert)):
            raise ValueError('infeasible assignment')
        return sum(data['costs'][i][j] for i,j in enumerate(cert))
    if any(x not in (0,1) for x in cert):
        raise ValueError('invalid selection')
    if kind==0:
        if sum(w*x for w,x in zip(data['weights'],cert))>data['capacity']:
            raise ValueError('capacity exceeded')
        return sum(v*x for v,x in zip(data['values'],cert))
    if any(cert[a] and cert[b] for a,b in data['edges']):
        raise ValueError('non-independent selection')
    return sum(cert)


def exact_reference(kind,n,data):
    """Independent from enumeration verifier: capacity DP, subset DP, or recurrence."""
    if kind==0:
        dp=[0]*(data['capacity']+1)
        for w,v in zip(data['weights'],data['values']):
            for c in range(data['capacity'],w-1,-1):
                dp[c]=max(dp[c],dp[c-w]+v)
        return dp[-1]
    if kind==1:
        @lru_cache(None)
        def solve(i,mask):
            if i==n:
                return 0
            values=[]
            for j in range(n):
                if mask & (1<<j) or data['costs'][i][j]<0:
                    continue
                suffix=solve(i+1,mask|(1<<j))
                if suffix is not None:
                    values.append(data['costs'][i][j]+suffix)
            return min(values) if values else None
        return solve(0,0)
    neighbors=[0]*n
    for a,b in data['edges']:
        neighbors[a]|=1<<b
        neighbors[b]|=1<<a
    @lru_cache(None)
    def independent(mask):
        if not mask:
            return 0
        low=mask & -mask
        v=low.bit_length()-1
        rest=mask^low
        return max(independent(rest),1+independent(rest & ~neighbors[v]))
    return independent((1<<n)-1)


def experiment(p):
    kind,n=p['kind'],p['n']
    data=instance(p)
    results={mode:search(kind,n,data,p['effort'],mode) for mode in ('greedy','beam','branch_bound')}
    optimum=exact_reference(kind,n,data)
    gaps={mode:None if optimum is None or r['objective'] is None else
          abs(optimum-r['objective']) for mode,r in results.items()}
    return {'version':1,'instance':data,'minimize':kind==1,'variants':results,
            'budget':p['effort'],'optimum_proven':results['branch_bound']['status']=='optimal',
            'reference_optimum':optimum,'reference_infeasible':optimum is None,'gaps':gaps}


def verify(p,obs):
    kind,n=p['kind'],p['n']
    data=instance(p)
    optimum=oracle(kind,n,data)
    if type(obs) is not dict or set(obs)!={'version','instance','minimize','variants','budget','optimum_proven',
                                              'reference_optimum','reference_infeasible','gaps'}:
        return False,'optimization fields mismatch'
    if not all(_same(obs[k],v) for k,v in {'version':1,'instance':data,'minimize':kind==1,'budget':p['effort'],
        'reference_optimum':optimum,'reference_infeasible':optimum is None}.items()):
        return False,'optimization instance mismatch'
    variants=obs['variants']
    if type(variants) is not dict or set(variants)!={'greedy','beam','branch_bound'}:
        return False,'missing search variants'
    for mode,r in variants.items():
        if type(r) is not dict or set(r)!={'certificate','objective','expansions','complete','status'}:
            return False,'search result fields mismatch'
        if type(r['expansions']) is not int or not 1<=r['expansions']<=p['effort'] or type(r['complete']) is not bool:
            return False,'search budget or completeness invalid'
        cert=r['certificate']
        if cert is None:
            if r['objective'] is not None or r['status']!=('infeasible' if r['complete'] else 'unknown'):
                return False,'invalid absent certificate status'
            if r['complete'] and optimum is not None:
                return False,'false infeasibility claim'
        else:
            try:
                value=certificate_value(kind,n,data,cert)
            except ValueError:
                return False,'certificate rejected'
            if not _same(value,r['objective']) or r['status']!=('optimal' if r['complete'] else 'feasible'):
                return False,'objective or status mismatch'
            if r['complete'] and value!=optimum:
                return False,'false optimality claim'
        # Replay deterministic work and termination, separate from the independent objective oracle.
        if not _same(r,search(kind,n,data,p['effort'],mode)):
            return False,'search instrumentation or deterministic replay mismatch'
    gaps={mode:None if optimum is None or r['objective'] is None else abs(optimum-r['objective'])
          for mode,r in variants.items()}
    if not _same(obs['gaps'],gaps):
        return False,'objective gap mismatch'
    if not _same(obs['optimum_proven'],variants['branch_bound']['status']=='optimal'):
        return False,'optimum flag mismatch'
    return True,'Independent exhaustive assignment/subset enumeration and objective certificates; bounded search replay'
