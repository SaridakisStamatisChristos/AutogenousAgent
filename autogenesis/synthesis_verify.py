"""N3: task-owned independent oracles, disjoint cases and failure reduction."""
from collections import deque
from itertools import combinations
from random import Random
from . import synthesis_ir as ir

PHASES=("discovery","validation","holdout","replication")
# These are bounded research workloads, not exhaustive proofs of arbitrary sizes.
CASE_COUNTS=(8,6,8,8)


def reference(domain,case):
    ir.case_values(domain,case)
    if domain=="sort":return sorted(case[0])
    if domain=="range":
        a,lo,hi=case
        return sum(lo<=x<=hi for x in a)
    if domain=="graph":
        g,s,t=case;dist={s:0};q=deque([s])
        while q:
            u=q.popleft()
            if u==t:return dist[u]
            for v,edge in enumerate(g[u]):
                if edge and v not in dist:
                    dist[v]=dist[u]+1;q.append(v)
        return -1
    if domain=="knapsack":
        w,v,c=case
        # Exact capacity DP, independent of synthesized subset enumeration.
        # Limit the oracle memory even for malicious public inputs.
        if c>1024:raise ValueError("knapsack oracle capacity bound")
        dp=[0]*(c+1)
        for weight,val in zip(w,v):
            for i in range(c,weight-1,-1):dp[i]=max(dp[i],dp[i-weight]+val)
        return dp[-1]
    raise ValueError("unknown task")


def cases(domain,seed,phase,*,previous=()):
    if domain not in ir.DOMAINS or phase not in PHASES or type(seed) is not int or not 0<=seed<2**63:
        raise ValueError("invalid case partition")
    part=PHASES.index(phase)
    rng=Random(int(ir.digest({"version":1,"domain":domain,"seed":seed,"phase":phase}),16))
    # Discovery deliberately includes distinct corner cases; later sizes and
    # seeds differ. All partitions have full-content deduplication.
    corners={
        "sort":[[[]],[[0]],[[2,1]],[[2,2,-1]],[[1,2,3]],[[3,2,1]]],
        "range":[[[],0,0],[[0],0,0],[[-2,0,2],-1,1],[[-1,0,1],-1,0],
                 [[-1,0,1],0,1],[[-2,2],-1,1]],
        "graph":[[[[0]],0,0],[[[0,0],[0,0]],0,1],[[[0,1],[1,0]],0,1],
                 [[[0,1,0],[1,0,1],[0,1,0]],0,2]],
        "knapsack":[[[],[],0],[[2],[3],1],[[2],[3],2],[[1,2],[2,5],2],
                    [[2,2],[3,4],2],[[1,1],[1,1],2]],
    }[domain] if part==0 else []
    seen={ir.canonical(x) for x in previous}
    out=[]
    def add(c):
        k=ir.canonical(c)
        if k not in seen:
            seen.add(k);out.append(c)
    for c in corners:add(c)
    # Construct independently, never use candidate outputs to choose cases.
    for i in range(1000):
        if len(out)==CASE_COUNTS[part]:return out
        n=(2+part+i%2) if domain=="graph" else (2+part+i%3)
        if domain=="sort":c=[[rng.randrange(-7,8) for _ in range(n)]]
        elif domain=="range":
            a=sorted(rng.randrange(-7,8) for _ in range(n))
            lo,hi=sorted([rng.randrange(-8,9),rng.randrange(-8,9)])
            c=[a,lo,hi]
        elif domain=="graph":
            g=[[0]*n for _ in range(n)]
            for a,b in combinations(range(n),2):
                g[a][b]=g[b][a]=int(rng.randrange(4)<i%4)
            c=[g,rng.randrange(n),rng.randrange(n)]
        else:
            c=[[rng.randrange(1,8) for _ in range(n)],
               [rng.randrange(0,12) for _ in range(n)],rng.randrange(0,3*n+1)]
        add(c)
    raise RuntimeError("could not construct disjoint partition")


def partitions(domain,seed):
    out={};prior=[]
    for phase in PHASES:
        out[phase]=cases(domain,seed,phase,previous=prior)
        prior.extend(out[phase])
    return out


def _result(program,case):
    expected=reference(program["domain"],case)
    try:
        actual,cost=ir.evaluate(program,case)
    except (ir.ResourceLimit,ValueError,ArithmeticError) as exc:
        return {"state":"unknown","expected":expected,"actual":None,
                "reason":type(exc).__name__+":"+str(exc),"cost":None}
    ok=ir.canonical(actual)==ir.canonical(expected)
    return {"state":"verified" if ok else "refuted","expected":expected,
            "actual":actual,"reason":"" if ok else "oracle mismatch","cost":cost}


def reductions(domain,c):
    if domain in ("sort","range"):
        for i in range(len(c[0])):yield [c[0][:i]+c[0][i+1:],*c[1:]]
    elif domain=="knapsack":
        for i in range(len(c[0])):yield [c[0][:i]+c[0][i+1:],c[1][:i]+c[1][i+1:],c[2]]
    else:
        g,s,t=c
        for i in range(len(g)):
            if i not in (s,t):
                yield [[r[:i]+r[i+1:] for j,r in enumerate(g) if j!=i],s-int(s>i),t-int(t>i)]
        for i,j in combinations(range(len(g)),2):
            if g[i][j]:
                h=[r[:] for r in g];h[i][j]=h[j][i]=0;yield [h,s,t]


def minimize(program,case,state):
    # Deterministic greedy one-deletion minimization. Strictly reducing measure.
    current=case
    for _ in range(64):
        for smaller in reductions(program["domain"],current):
            if _result(program,smaller)["state"]==state:
                current=smaller;break
        else:return current
    return current


def evaluate(program,inputs,*,phase):
    ir.validate(program)
    if phase not in PHASES or type(inputs) is not list or not 1<=len(inputs)<=32:
        raise ValueError("invalid evaluation batch")
    rows=[];failures=[];total=0
    for i,c in enumerate(inputs):
        result=_result(program,c)
        rows.append(result)
        if result["cost"] is not None:total+=result["cost"]
        if result["state"]!="verified":
            small=minimize(program,c,result["state"])
            failures.append({"index":i,"input":c,"result":result,
                             "minimized_input":small,"minimized_result":_result(program,small)})
    state=("refuted" if any(r["state"]=="refuted" for r in rows) else
           "unknown" if failures else "verified")
    return {"phase":phase,"state":state,"input_sha256":ir.digest(inputs),
            "cases":len(inputs),"passed":sum(r["state"]=="verified" for r in rows),
            "cost":total,"outputs_sha256":ir.digest(rows),"counterexamples":failures}


def baseline_j(domain,case):
    """Exact J algorithm on the identical input, with original J cost unit."""
    from . import invention_spaces as j
    if domain=="range":
        a,lo,hi=case
        # J binary bounds requires sorted input, the N generated contract uses it.
        if a!=sorted(a):raise ValueError("J range baseline requires sorted input")
        out,cost=j.range_run("two_binary_bounds",{"values":a,"queries":[[lo,hi]]})
        return out[0],cost,j.UNITS[1]
    if domain=="graph":
        g,s,t=case
        if any(g[i][k]!=g[k][i] for i in range(len(g)) for k in range(len(g))):
            raise ValueError("J baseline uses undirected graph")
        out,cost=j.graph_run("bfs",{"n":len(g),"edges":[[i,k] for i,k in combinations(range(len(g)),2) if g[i][k]],
                                   "source":s,"target":t})
        return -1 if out is None else out,cost,j.UNITS[0]
    if domain=="knapsack":
        w,v,c=case
        out,cost=j.knapsack_run("enumerate_subsets",{"items":[list(x) for x in zip(w,v)],"capacity":c})
        return out,cost,j.UNITS[2]
    # Pre-J sorting laboratory uses a different metric; no fabricated J arm.
    return sorted(case[0]),None,"not_applicable_J_sort"
