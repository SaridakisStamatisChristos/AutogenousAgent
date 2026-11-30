"""Campaign G graph experiments. Finite, canonical, undirected graphs."""
from __future__ import annotations

from collections import deque
from itertools import combinations, product
import heapq
import random


def graph(n, pattern, seed):
    pairs = list(combinations(range(n), 2))
    r = random.Random(seed)
    if pattern == 0:
        if n <= 6:
            return [(a,b) for i,(a,b) in enumerate(pairs) if seed & (1 << i)]
        return [(a,b) for a,b in pairs if r.randrange(2)]
    if pattern == 1:  # path
        return [(a,b) for a,b in pairs if b == a+1]
    if pattern == 2:  # cycle, simple even at n=0,1,2
        return [(a,b) for a,b in pairs if b == a+1 or (a == 0 and b == n-1)]
    if pattern == 3:
        return pairs
    if pattern == 4:
        return [(a,b) for a,b in pairs if a < n//2 <= b]
    if pattern == 5:
        return [(a,b) for a,b in pairs if b == a+1 and b != n//2]
    return [(a,b) for a,b in pairs if (b == a+1 and a//3 == b//3) or b == a+3]


def adjacency(n, edges):
    adj = [[] for _ in range(n)]
    for a,b in edges:
        adj[a].append(b)
        adj[b].append(a)
    return adj


def traversal(n, edges):
    adj = adjacency(n,edges)
    components, color = [], [-1]*n
    bipartite = True
    for v in range(n):
        if color[v] >= 0:
            continue
        color[v] = 0
        q, part = deque([v]), []
        while q:
            a = q.popleft()
            part.append(a)
            for b in adj[a]:
                if color[b] < 0:
                    color[b] = 1-color[a]
                    q.append(b)
                elif color[b] == color[a]:
                    bipartite = False
        components.append(sorted(part))
    return components, color if bipartite else None


def exact_coloring(n,edges):
    if n == 0:
        return 0,[]
    if n > 6:
        return -1,None
    adj = adjacency(n,edges)
    color = [-1]*n
    def search(i,k):
        if i == n:
            return True
        used = {color[v] for v in adj[i] if v < i}
        for c in range(k):
            if c not in used:
                color[i] = c
                if search(i+1,k):
                    return True
        color[i] = -1
        return False
    for k in range(1,n+1):
        if search(0,k):
            return k,color[:]
    raise AssertionError('finite coloring exhausted')


def closure(n,edges):
    reach = [[a == b for b in range(n)] for a in range(n)]
    for a,b in edges:
        reach[a][b] = reach[b][a] = True
    for k in range(n):
        for a in range(n):
            if reach[a][k]:
                for b in range(n):
                    reach[a][b] = reach[a][b] or reach[k][b]
    parts = []
    for a in range(n):
        if not any(reach[a][b] for b in range(a)):
            parts.append([b for b in range(n) if reach[a][b]])
    return parts


def oracle_bipartite(n,edges):
    if n <= 6:
        return any(all(c[a] != c[b] for a,b in edges) for c in product(range(2),repeat=n))
    # A vertex connected to its opposite parity in the doubled graph has an odd closed walk.
    doubled = []
    for a,b in edges:
        doubled.extend([(2*a,2*b+1),(2*a+1,2*b)])
    return all(not any(2*v in part and 2*v+1 in part for v in range(n))
               for part in closure(2*n,doubled))


def oracle_chromatic(n,edges):
    if n > 6:
        return -1
    for k in range(n+1):
        if any(all(c[a] != c[b] for a,b in edges) for c in product(range(k),repeat=n)):
            return k
    raise AssertionError('oracle exhausted')


def predicates(n,edge_count,connected,bipartite,chromatic):
    """Versioned finite implications; antecedent-false is not supporting evidence."""
    def implication(antecedent,consequent):
        return 'not_applicable' if not antecedent else 'supported' if consequent else 'counterexample'
    return {
        'graph.v1.connected_edge_lower_bound':implication(n>0 and connected,edge_count>=n-1),
        'graph.v1.edge_threshold_connectivity':implication(n>1 and edge_count>=n-1,connected),
        'graph.v1.two_color_equivalence':'unknown' if chromatic<0 else
            'supported' if bipartite==(chromatic<=2) else 'counterexample',
        'graph.v1.complete_chromatic':'unknown' if chromatic<0 else
            implication(edge_count==n*(n-1)//2,chromatic==n),
    }


def topology(p):
    n = p['n']
    edges = graph(n,p['pattern'],p['seed'])
    parts, two = traversal(n,edges)
    chromatic, coloring = exact_coloring(n,edges)
    # Finite counterexample to the deliberately weak connectivity predicate.
    counterexample = [list(e) for e in edges[:max(0,n-1)]] if n > 1 and len(parts)>1 and len(edges)>=n-1 else None
    return {'version':1,'n':n,'edges':[list(e) for e in edges],
            'components':parts,'component_count':len(parts),'edge_count':len(edges),
            'connected':len(parts)==1,'bipartite':two is not None,'two_coloring':two,
            'chromatic':chromatic,'coloring':coloring,
            'edge_threshold_counterexample':counterexample,
            'edge_threshold_refuted':counterexample is not None,
            'predicates':predicates(n,len(edges),len(parts)==1,two is not None,chromatic)}


def _certificate(colors,n,k,edges):
    return (type(colors) is list and len(colors)==n and
            all(type(c) is int and 0<=c<k for c in colors) and
            all(colors[a]!=colors[b] for a,b in edges))


def _same(a,b):
    # JSON equality without Python's bool/int or int/float coercion.
    if type(a) is not type(b):
        return False
    if type(a) is dict:
        return a.keys()==b.keys() and all(_same(a[k],b[k]) for k in a)
    if type(a) is list:
        return len(a)==len(b) and all(_same(x,y) for x,y in zip(a,b))
    return a==b


def verify_topology(p,obs):
    if type(obs) is not dict:
        return False,'graph observation must be an object'
    n = p['n']
    edges = graph(n,p['pattern'],p['seed'])
    parts = closure(n,edges)
    bip = oracle_bipartite(n,edges)
    chrom = oracle_chromatic(n,edges)
    expected = {'version':1,'n':n,'edges':[list(e) for e in edges],
                'components':parts,'component_count':len(parts),'edge_count':len(edges),
                'connected':len(parts)==1,'bipartite':bip,'chromatic':chrom,
                'edge_threshold_refuted':n>1 and len(parts)>1 and len(edges)>=n-1,
                'predicates':predicates(n,len(edges),len(parts)==1,bip,chrom)}
    if set(obs)!=set(expected)|{'two_coloring','coloring','edge_threshold_counterexample'}:
        return False,'graph observation fields mismatch'
    if not all(_same(obs[k],v) for k,v in expected.items()):
        return False,'independent graph invariant mismatch'
    if (not _certificate(obs['two_coloring'],n,2,edges) if bip else obs['two_coloring'] is not None):
        return False,'invalid bipartite certificate'
    if (not _certificate(obs['coloring'],n,chrom,edges) if chrom>=0 else obs['coloring'] is not None):
        return False,'invalid exact coloring certificate'
    witness=obs['edge_threshold_counterexample']
    if n>1 and len(parts)>1 and len(edges)>=n-1:
        # Removing any retained edge falsifies the antecedent; reduction scope is edge deletion at fixed n.
        if not _same(witness,[list(e) for e in edges[:n-1]]) or len(closure(n,[tuple(e) for e in witness]))<=1:
            return False,'invalid reduced counterexample'
    elif witness is not None:
        return False,'unexpected counterexample'
    return True,'Independent transitive closure, parity oracle, exhaustive coloring and certificate checks'


def weighted_graph(p):
    r=random.Random(p['seed']+1000003)
    return [(a,b,r.randrange(10)) for a,b in graph(p['n'],p['pattern'],p['seed'])]


def shortest(p):
    n,source=p['n'],p['source']
    edges=weighted_graph(p)
    adj=[[] for _ in range(n)]
    for a,b,w in edges:
        adj[a].append((b,w));adj[b].append((a,w))
    dist=[None]*n; paths=[None]*n
    dist[source]=0;paths[source]=[source]
    q=[(0,source)]
    while q:
        d,a=heapq.heappop(q)
        if dist[a]!=d:
            continue
        for b,w in adj[a]:
            if dist[b] is None or d+w<dist[b]:
                dist[b]=d+w;paths[b]=paths[a]+[b]
                heapq.heappush(q,(d+w,b))
    return {'version':1,'edges':[list(e) for e in edges],
            'distances':dist,'paths':paths,'reachable':sum(d is not None for d in dist)}


def verify_shortest(p,obs):
    n,source=p['n'],p['source']
    edges=weighted_graph(p)
    inf=10**9
    d=[[0 if a==b else inf for b in range(n)] for a in range(n)]
    weights={}
    for a,b,w in edges:
        d[a][b]=d[b][a]=w
        weights[a,b]=weights[b,a]=w
    for k in range(n):
        for a in range(n):
            for b in range(n):
                d[a][b]=min(d[a][b],d[a][k]+d[k][b])
    expected=[None if x==inf else x for x in d[source]]
    if type(obs) is not dict or set(obs)!={'version','edges','distances','paths','reachable'}:
        return False,'shortest-path fields mismatch'
    if not (_same(obs['version'],1) and _same(obs['edges'],[list(e) for e in edges]) and
            _same(obs['distances'],expected) and _same(obs['reachable'],sum(x is not None for x in expected))):
        return False,'Floyd-Warshall distance mismatch'
    paths=obs['paths']
    if type(paths) is not list or len(paths)!=n:
        return False,'path list mismatch'
    for b,(path,distance) in enumerate(zip(paths,expected)):
        if distance is None:
            if path is not None:
                return False,'unreachable witness must be null'
            continue
        if (type(path) is not list or not 1<=len(path)<=n or
            any(type(v) is not int or not 0<=v<n for v in path) or
            path[0]!=source or path[-1]!=b or len(set(path))!=len(path)):
            return False,'invalid path witness'
        pairs=list(zip(path,path[1:]))
        if any(e not in weights for e in pairs) or sum(weights[e] for e in pairs)!=distance:
            return False,'path weight mismatch'
    return True,'Floyd-Warshall distances plus independent simple-path witnesses'
