"""Bounded simple-graph experiments; independent closure and exhaustive coloring."""
from itertools import combinations, product
from collections import deque
from heapq import heappop, heappush
import random


def edges(n, seed, shape):
    pairs = list(combinations(range(n), 2))
    r = random.Random(seed)
    if shape == 0:
        return [(i, i+1) for i in range(n-1)]
    if shape == 1:
        return sorted(set([(i, i+1) for i in range(n-1)] +
                          ([(0,n-1)] if n > 2 else [])))
    if shape == 2:
        return pairs
    if shape == 3:
        return [(i,j) for i,j in pairs if i < n//2 <= j]
    if shape == 4:
        return [(i,j) for i,j in pairs if (i<n//2)==(j<n//2)]
    if shape == 5:
        return [(i,j) for i,j in pairs if j-i==3 or (j-i==1 and i//3==j//3)]
    return [(i,j) for i,j in pairs if r.randrange(2)]


def adjacency(n, es):
    if type(n) is not int or not 0 <= n <= 16:
        raise ValueError('vertex count outside bound')
    if not isinstance(es, (list, tuple)) or len(es) > n*(n-1)//2:
        raise ValueError('invalid edge collection')
    adj = [set() for _ in range(n)]
    previous = (-1,-1)
    for edge in es:
        if (not isinstance(edge,(list,tuple)) or len(edge)!=2 or
                any(type(x) is not int for x in edge)):
            raise ValueError('invalid edge')
        a,b = edge
        if not 0 <= a < b < n or (a,b) <= previous:
            raise ValueError('edges must be canonical, simple and sorted')
        previous = (a,b)
        adj[a].add(b); adj[b].add(a)
    return adj


def distances(adj, start):
    d = [-1]*len(adj); d[start] = 0
    q = deque([start])
    while q:
        u = q.popleft()
        for v in sorted(adj[u]):
            if d[v] == -1:
                d[v] = d[u]+1
                q.append(v)
    return d


def exact_coloring(adj):
    n = len(adj)
    if n > 8:
        raise ValueError('exact coloring limited to eight vertices')
    if n == 0:
        return []
    order = sorted(range(n), key=lambda x:(-len(adj[x]),x))
    for k in range(1,n+1):
        c = [-1]*n
        def search(i):
            if i == n:
                return True
            u = order[i]
            used = {c[v] for v in adj[u]}
            for color in range(k):
                if color not in used:
                    c[u] = color
                    if search(i+1):
                        return True
                    c[u] = -1
            return False
        if search(0):
            return c
    raise AssertionError('coloring must exist')


def graph_result(n, es):
    adj = adjacency(n, es)
    ds = [distances(adj,u) for u in range(n)]
    components = []
    remaining = set(range(n))
    while remaining:
        u = min(remaining)
        part = [v for v in sorted(remaining) if ds[u][v]>=0]
        components.append(part); remaining.difference_update(part)
    colors = []
    for part in components:
        colors.extend((v,ds[part[0]][v]%2) for v in part)
    parity = dict(colors)
    bipartite = all(parity[a]!=parity[b] for a,b in es)
    result = dict(components=components, distances=ds, bipartite=bipartite,
                  component_count=len(components), edge_count=len(es),
                  degree_sum=sum(map(len,adj)),
                  bipartition=[parity[i] for i in range(n)] if bipartite else None)
    if n <= 8:
        c = exact_coloring(adj)
        result.update(chromatic_number=max(c,default=-1)+1,coloring=c)
    else:
        result.update(chromatic_number=None,coloring=None)
    return result


def same(a,b):
    # JSON values with strict types (bool must not impersonate int).
    if type(a) is not type(b):
        return False
    if isinstance(a,list):
        return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(same(a[k],b[k]) for k in b)
    return a==b


def valid_coloring(n, es, c, k):
    return (type(c) is list and len(c)==n and
            all(type(x) is int and 0<=x<k for x in c) and
            all(c[a]!=c[b] for a,b in es))


def verify_graph(n, es, obs):
    adjacency(n, es)
    if type(obs) is not dict:
        return False
    inf = n+1
    d = [[0 if i==j else inf for j in range(n)] for i in range(n)]
    for a,b in es:
        d[a][b]=d[b][a]=1
    for k in range(n):
        for i in range(n):
            for j in range(n):
                d[i][j]=min(d[i][j],d[i][k]+d[k][j])
    ds = [[-1 if x==inf else x for x in row] for row in d]
    parts = [[j for j in range(n) if d[i][j]!=inf]
             for i in range(n) if all(d[i][j]==inf for j in range(i))]
    # A two-color witness establishes the positive case; independent parity
    # propagation or exhaustive assignments establishes the negative case.
    if n<=8:
        bip = any(all(c[a]!=c[b] for a,b in es) for c in product(range(2),repeat=n))
    else:
        # Even-distance endpoints of an edge imply an odd cycle.
        bip = all(d[part[0]][a]%2!=d[part[0]][b]%2
                  for part in parts for a,b in es if a in part)
    expected=dict(components=parts,distances=ds,bipartite=bip,
                  component_count=len(parts),edge_count=len(es),degree_sum=2*len(es))
    if any(not same(obs.get(k),v) for k,v in expected.items()):
        return False
    if set(obs)!=set(expected)|{'bipartition','chromatic_number','coloring'}:
        return False
    if bip:
        if not valid_coloring(n,es,obs['bipartition'],2):
            return False
    elif obs['bipartition'] is not None:
        return False
    if n>8:
        return obs['chromatic_number'] is None and obs['coloring'] is None
    k=obs['chromatic_number']
    if type(k) is not int or not 0<=k<=n or (n>0 and k==0):
        return False
    if not valid_coloring(n,es,obs['coloring'],k):
        return False
    # Check that no partition into k-1 independent subsets exists using
    # subset DP, independent of the producer's vertex-order backtracking.
    independent = [all(not(mask>>a&1 and mask>>b&1) for a,b in es)
                   for mask in range(1<<n)]
    dp=[0]+[n+1]*((1<<n)-1)
    for mask in range(1,1<<n):
        sub=mask
        while sub:
            if independent[sub]:
                dp[mask]=min(dp[mask],1+dp[mask^sub])
            sub=(sub-1)&mask
    return dp[-1]==k


def weighted_edges(n,seed,shape):
    r=random.Random(seed ^ 0xA1B2)
    return [(a,b,r.randrange(10)) for a,b in edges(n,seed,shape)]


def weighted_result(n, es):
    adj=[[] for _ in range(n)]
    for a,b,w in es:
        adj[a].append((b,w)); adj[b].append((a,w))
    rows=[]
    for s in range(n):
        d=[None]*n; d[s]=0; q=[(0,s)]
        while q:
            cost,u=heappop(q)
            if d[u]!=cost: continue
            for v,w in adj[u]:
                new=cost+w
                if d[v] is None or new<d[v]:
                    d[v]=new; heappush(q,(new,v))
        rows.append(d)
    return dict(distances=rows,edge_count=len(es),
                unreachable_pairs=sum(x is None for row in rows for x in row))


def verify_weighted(n,es,obs):
    d=[[None]*n for _ in range(n)]
    for s in range(n):
        d[s][s]=0
        for _ in range(max(0,n-1)):
            for a,b,w in es:
                for u,v in ((a,b),(b,a)):
                    if d[s][u] is not None:
                        x=d[s][u]+w
                        if d[s][v] is None or x<d[s][v]:
                            d[s][v]=x
    return same(obs,dict(distances=d,edge_count=len(es),
                         unreachable_pairs=sum(x is None for row in d for x in row)))
