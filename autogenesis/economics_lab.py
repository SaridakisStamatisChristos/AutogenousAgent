"""Synthetic accounting and diffusion scenarios; no real actors or trading."""
from itertools import combinations
from .science_common import draws, evidence, check_record

def inputs(family,p):
    n=p['size'];seed=p['seed']
    if family=='resource_allocation':
        stream=draws(family,seed,'discovery',0,2*n,9)
        return {'initial':stream[:n],'demand':stream[n:],
                'rounds':p['steps'],'scenario_delta':p['shock']}
    if family=='market_clearing':
        stream=draws(family,seed,'discovery',0,2*n,11)
        return {'bids':stream[:n],'asks':stream[n:],'bid_shift':p['shock']}
    # A finite undirected ring with independently seeded additional edges.
    pairs=[(i,j) for i in range(n) for j in range(i+1,n)]
    flags=draws(family,seed,'discovery',0,len(pairs)+n,2)
    edges=[list(e) for e,flag in zip(pairs,flags) if flag or e[1]-e[0] in (1,n-1)]
    active=flags[len(pairs):]
    return {'edges':edges,'initial':active,'threshold':p['threshold'],'steps':p['steps']}


def allocation(initial,demand,steps,oracle=False):
    holdings=initial[:];transfers=[]
    for _ in range(steps):
        surplus=[a-b for a,b in zip(holdings,demand)]
        if oracle:
            candidates=[(i,j) for i in range(len(holdings)) for j in range(len(holdings))
                        if surplus[i]>0 and surplus[j]<0]
            if not candidates: break
            i,j=min(candidates,key=lambda pair:(-surplus[pair[0]],surplus[pair[1]],*pair))
        else:
            if max(surplus)<=0 or min(surplus)>=0: break
            i=surplus.index(max(surplus));j=surplus.index(min(surplus))
        holdings[i]-=1;holdings[j]+=1;transfers.append([i,j,1])
    return {'holdings':holdings,'transfers':transfers,
            'total':sum(holdings),'unmet':sum(max(0,b-a) for a,b in zip(holdings,demand))}


def uniform_reference(bids,asks):
    """Independent finite uniform-price feasibility and surplus oracle.

    Bilateral matching with different prices is a different market model.
    For each possible common integer price, determine feasible cardinality
    by eligible buyers/sellers, then enumerate subsets at that cardinality.
    Integral inputs ensure an integral common price exists when any price does.
    """
    if not bids or not asks: return (0,0)
    best=(0,0)
    for price in range(min(bids+asks),max(bids+asks)+1):
        buy=[b for b in bids if b>=price]
        sell=[a for a in asks if a<=price]
        q=min(len(buy),len(sell))
        surplus=max(map(sum,combinations(buy,q)))-min(map(sum,combinations(sell,q)))
        best=max(best,(q,surplus))
    return best


def market(bids,asks,oracle=False):
    n=len(bids)
    buyers=sorted(range(n),key=lambda i:(-bids[i],i))
    sellers=sorted(range(n),key=lambda i:(asks[i],i))
    pairs=[]
    for i,j in zip(buyers,sellers):
        if bids[i]<asks[j]: break
        pairs.append([i,j])
    q=len(pairs)
    if oracle:
        expected=uniform_reference(bids,asks)
        if expected!=(q,sum(bids[i]-asks[j] for i,j in pairs)):
            raise ArithmeticError('uniform-price reference mismatch')
    lo=max((asks[j] for _,j in pairs),default=0)
    hi=min((bids[i] for i,_ in pairs),default=0)
    price=lo if q else None
    return {'quantity':q,'pairs':pairs,'price':price,'price_interval':[lo,hi] if q else None,
            'buyer_payment':q*lo,'seller_receipts':q*lo,
            'surplus':sum(bids[i]-asks[j] for i,j in pairs)}


def diffusion(data,threshold,steps,oracle=False):
    n=len(data['initial']);state=data['initial'][:];rows=[state]
    if oracle:
        masks=[0]*n
        for a,b in data['edges']: masks[a]|=1<<b;masks[b]|=1<<a
        active=sum(v<<i for i,v in enumerate(state))
        for _ in range(steps):
            activated=sum(1<<i for i,mask in enumerate(masks) if (mask&active).bit_count()>=threshold)
            active|=activated
            rows.append([(active>>i)&1 for i in range(n)])
    else:
        adj=[[] for _ in range(n)]
        for a,b in data['edges']: adj[a].append(b);adj[b].append(a)
        for _ in range(steps):
            state=[int(v or sum(state[j] for j in adj[i])>=threshold) for i,v in enumerate(state)]
            rows.append(state)
    return rows


def evaluate(family,p,oracle=False):
    d=inputs(family,p)
    if family=='resource_allocation':
        a=allocation(d['initial'],d['demand'],p['steps'],oracle)
        demands=[v+p['shock'] for v in d['demand']]
        b=allocation(d['initial'],demands,p['steps'],oracle)
        if any(r['total']!=sum(d['initial']) or min(r['holdings'])<0 for r in (a,b)):
            raise ArithmeticError('resource conservation failed')
        return dict(evidence=evidence('simulation',
            'Synthetic agents, integer resource transfers from maximum surplus to maximum shortage; deterministic index ties.',
            {'resources':'tokens','time':'transfer rounds'},
            'Demand shock scenario comparison, not a population or policy estimate.'),
            baseline=a,scenario=b,total_resources=a['total'],unmet_baseline=a['unmet'],
            unmet_scenario=b['unmet'],unmet_delta=b['unmet']-a['unmet'])
    if family=='market_clearing':
        a=market(d['bids'],d['asks'],oracle)
        b=market([v+p['shock'] for v in d['bids']],d['asks'],oracle)
        return dict(evidence=evidence('simulation',
            'Synthetic unit-demand buyers and unit-supply sellers, maximum feasible uniform-price quantity, then maximum surplus; maximum accepted ask chosen as common price.',
            {'price':'synthetic tokens','quantity':'units','surplus':'tokens'},
            'Fixed bid-shift comparison; no empirical market or trade execution.'),
            baseline=a,scenario=b,quantity_baseline=a['quantity'],quantity_scenario=b['quantity'],
            surplus_delta=b['surplus']-a['surplus'])
    a=diffusion(d,p['threshold'],p['steps'],oracle)
    b=diffusion(d,p['threshold']+1,p['steps'],oracle)
    return dict(evidence=evidence('simulation',
        'Synthetic monotone synchronous threshold diffusion on a finite undirected network; no real-person data.',
        {'state':'active binary node','time':'rounds'},
        'Threshold-plus-one sensitivity, not a prediction of human behavior.'),
        baseline=a,scenario=b,active_baseline=sum(a[-1]),active_scenario=sum(b[-1]),
        active_delta=sum(b[-1])-sum(a[-1]))


def execute(family,p): return evaluate(family,p)


def verify(family,p,obs): return check_record(obs,evaluate(family,p,True))
