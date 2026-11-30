"""Version-pinned, bounded invention spaces. Selection sees discovery only.

Counts are named exact abstract operations, not wall-clock speed or novelty.
All candidates are trusted registered algorithms, not model-executed programs.
"""
from collections import deque
from hashlib import sha256
from itertools import combinations
from random import Random
from types import MappingProxyType
from .store import canon

DOMAINS=('graph_shortest_path','range_index','bounded_knapsack','symbolic_identity')
PARTITIONS=('discovery','holdout','replication')
STRATEGIES=MappingProxyType({
    0:('bfs','bidirectional_bfs','full_bfs','first_dfs_path'),
    1:('two_binary_bounds','linear_scan','bounded_binary','ordered_scan'),
    2:('enumerate_subsets','branch_bound','value_order','density_order'),
})
UNITS=('neighbor_inspections','key_comparisons','search_state_visits')
MAX_CASES=8


def digest(obj):
    return sha256(canon(obj).encode('utf-8')).hexdigest()


def validate(p):
    if (type(p) is not dict or set(p)!={'version','domain','seed','effort'} or
        any(type(v) is not int for v in p.values()) or p['version']!=1 or
        not 0<=p['domain']<=3 or not 0<=p['seed']<=999999 or not 1<=p['effort']<=4):
        raise ValueError('invalid invention contract')


def partition_seed(domain,seed,partition):
    if partition not in PARTITIONS:raise ValueError('unknown partition')
    return int(digest({'protocol':1,'domain':domain,'seed':seed,'partition':partition}),16)


def cases(domain,seed,partition):
    rng=Random(partition_seed(domain,seed,partition))
    group=PARTITIONS.index(partition)
    out=[]
    for i in range(MAX_CASES):
        # Disjoint size ranges enforce input separation in addition to the
        # domain-separated seed streams. All arms receive the same cases.
        n=3+group*3+i%3
        if domain==0:
            pairs=list(combinations(range(n),2))
            edges=[list(e) for e in pairs if rng.randrange(8)<(0,2,4,7)[i%4]]
            out.append({'n':n,'edges':edges,'source':rng.randrange(n),'target':rng.randrange(n)})
        elif domain==1:
            values=sorted(rng.randrange(-8,9) for _ in range(n*2))
            queries=[sorted([rng.randrange(-10,11),rng.randrange(-10,11)]) for _ in range(6)]
            out.append({'values':values,'queries':queries})
        elif domain==2:
            items=[[rng.randint(1,9),rng.randint(0,20)] for _ in range(n)]
            out.append({'items':items,'capacity':rng.randrange(0,3*n+1)})
        else:raise ValueError('unknown algorithm space')
    return out


def graph_ref(case):
    n=case['n'];d=[[0 if i==j else n+1 for j in range(n)] for i in range(n)]
    for a,b in case['edges']:d[a][b]=d[b][a]=1
    for k in range(n):
        for i in range(n):
            for j in range(n):d[i][j]=min(d[i][j],d[i][k]+d[k][j])
    v=d[case['source']][case['target']]
    return None if v>n else v


def graph_run(name,case):
    n=case['n'];s=case['source'];t=case['target'];adj=[[] for _ in range(n)]
    for a,b in case['edges']:adj[a].append(b);adj[b].append(a)
    if s==t:return 0,0
    count=0
    if name=='bidirectional_bfs':
        left={s:0};right={t:0};front={s};back={t}
        while front and back:
            if len(front)>len(back):
                front,back=back,front;left,right=right,left
            next_front=set();matches=[]
            for u in sorted(front):
                for v in adj[u]:
                    count+=1
                    if v not in left:
                        left[v]=left[u]+1;next_front.add(v)
                        if v in right:matches.append(left[v]+right[v])
            if matches:return min(matches),count
            front=next_front
        return None,count
    if name=='first_dfs_path':
        seen={s}
        def dfs(u,depth):
            nonlocal count
            for v in adj[u]:
                count+=1
                if v in seen:continue
                if v==t:return depth+1
                seen.add(v);found=dfs(v,depth+1)
                if found is not None:return found
            return None
        return dfs(s,0),count
    if name not in ('bfs','full_bfs'):raise ValueError('unknown graph strategy')
    queue=deque([s]);dist={s:0}
    while queue:
        u=queue.popleft()
        for v in adj[u]:
            count+=1
            if v in dist:continue
            dist[v]=dist[u]+1
            if v==t and name=='bfs':return dist[v],count
            queue.append(v)
    return dist.get(t),count


def range_ref(case):
    return [sum(lo<=v<=hi for v in case['values']) for lo,hi in case['queries']]


def range_run(name,case):
    a=case['values'];out=[];count=0
    def bound(target,start,upper):
        nonlocal count
        lo,hi=start,len(a)
        while lo<hi:
            mid=(lo+hi)//2;count+=1
            before=(a[mid]<=target) if upper else (a[mid]<target)
            if before:lo=mid+1
            else:hi=mid
        return lo
    # Each counted key comparison is an actual <=, < or > boundary test;
    # loop/index bookkeeping and input sorting are outside this metric.
    for lo,hi in case['queries']:
        if name in ('two_binary_bounds','bounded_binary'):
            first=bound(lo,0,False)
            out.append(bound(hi,first if name=='bounded_binary' else 0,True)-first)
        elif name in ('linear_scan','ordered_scan'):
            total=0
            for value in a:
                count+=1
                if value<lo:continue
                count+=1
                if value>hi:
                    if name=='ordered_scan':break
                    continue
                total+=1
            out.append(total)
        else:raise ValueError('unknown index strategy')
    return out,count


def knapsack_ref(case):
    # Independent exact capacity dynamic programming; zero-value items allowed.
    capacity=case['capacity'];dp=[0]*(capacity+1)
    for weight,value in case['items']:
        for c in range(capacity,weight-1,-1):dp[c]=max(dp[c],dp[c-weight]+value)
    return dp[-1]


def knapsack_run(name,case):
    items=case['items'];cap=case['capacity'];count=0
    if name=='enumerate_subsets':
        best=0
        for mask in range(1<<len(items)):
            count+=1;weight=value=0
            for i,(w,v) in enumerate(items):
                if mask>>i&1:weight+=w;value+=v
            if weight<=cap:best=max(best,value)
        return best,count
    if name not in ('branch_bound','value_order','density_order'):raise ValueError('unknown search strategy')
    if name=='value_order':items=sorted(items,key=lambda wv:(-wv[1],wv[0]))
    elif name=='density_order':
        from fractions import Fraction
        items=sorted(items,key=lambda wv:(-Fraction(wv[1],wv[0]),wv[0],wv[1]))
    suffix=[0]*(len(items)+1)
    for i in range(len(items)-1,-1,-1):suffix[i]=suffix[i+1]+items[i][1]
    best=0
    def visit(i,w,v):
        nonlocal count,best
        count+=1
        if w>cap:return
        best=max(best,v)
        if i==len(items) or v+suffix[i]<=best:return
        weight,value=items[i]
        visit(i+1,w+weight,v+value);visit(i+1,w,v)
    visit(0,0,0)
    return best,count


RUN=(graph_run,range_run,knapsack_run)
REF=(graph_ref,range_ref,knapsack_ref)


def candidate_order(p):
    names=STRATEGIES[p['domain']]
    rest=list(names[1:]);Random(partition_seed(p['domain'],p['seed'],'discovery')).shuffle(rest)
    return (names[0],*rest[:p['effort']-1])


def evaluate(domain,name,inputs):
    rows=[];cost=0;failures=[]
    for i,case in enumerate(inputs):
        output,work=RUN[domain](name,case);expected=REF[domain](case)
        cost+=work
        rows.append({'output':output,'cost':work})
        if canon(output)!=canon(expected):
            failures.append({'case':i,'input':case,'expected':expected,'actual':output})
    return {'strategy':name,'case_count':len(inputs),'input_sha256':digest(inputs),
            'output_sha256':digest(rows),'cost':cost,'correct':not failures,'counterexamples':failures}


def discover(p):
    validate(p);domain=p['domain']
    if domain==3:
        from .symbolic_invention import research
        return research(p)
    discovery=cases(domain,p['seed'],'discovery')
    rows=[evaluate(domain,name,discovery) for name in candidate_order(p)]
    baseline=rows[0]
    if not baseline['correct']:raise ArithmeticError('trusted baseline mismatch')
    chosen=min((r for r in rows if r['correct']),key=lambda r:(r['cost'],r['strategy']!=baseline['strategy'],r['strategy']))
    # Freeze choice before constructing either independent partition.
    selected=chosen['strategy'];checks={}
    for part in ('holdout','replication'):
        inputs=cases(domain,p['seed'],part)
        checks[part]={'baseline':evaluate(domain,baseline['strategy'],inputs),
                      'selected':evaluate(domain,selected,inputs)}
    if not all(r['baseline']['correct'] for r in checks.values()):raise ArithmeticError('baseline reference mismatch')
    correct=all(r['selected']['correct'] for r in checks.values())
    improved=correct and all(r['selected']['cost']<=r['baseline']['cost'] for r in checks.values()) and all(r['selected']['cost']<r['baseline']['cost'] for r in checks.values())
    state='rejected' if not correct else 'replicated_improvement' if improved else 'replicated_no_improvement'
    return {'protocol':1,'domain':DOMAINS[domain],'objective':'minimize '+UNITS[domain],
            'baseline':baseline['strategy'],'search_strategy':'seeded_finite_template_search_v1',
            'discovery':rows,'selected':selected,'checks':checks,'acceptance':state,
            'all_correct':correct,'improved':improved,'candidate_count':len(rows),
            'holdout_cost':checks['holdout']['selected']['cost'],
            'baseline_cost':checks['holdout']['baseline']['cost'],
            'replication_cost':checks['replication']['selected']['cost'],
            'scope':'bounded synthetic inputs; no universal proof or novelty claim'}


def verify(p,obs):
    try:
        # Discovery decisions and negative outcomes must replay exactly; each
        # candidate result is checked against the separate reference algorithm.
        return canon(obs)==canon(discover(p))
    except (ValueError,TypeError,KeyError,ArithmeticError,OverflowError):return False
