"""N2/N5: deterministic size-first grammar, typed evolution and CEGIS.

The grammar enumerates predicate trees in a task-owned typed structural
scaffold. Fold/recur variants are distinct, not normalized away. Each
candidate is a complete pure program. No model or executable text is used.
"""
from functools import lru_cache
from itertools import product
from . import synthesis_ir as ir, synthesis_verify as verify

VERSION=1
POLICIES=("enumerative_v1","adaptive_v1")
DOMAINS=tuple(ir.DOMAINS)
MAX_RANK=(1<<63)-3
BUDGET=12
OPS=("lt","gt","le","ge","eq","ne")


def V(i):return ["v",i]
def I(i):return ["i",i]
def E(op,*args):return [op,*args]


def variants(domain):
    if domain not in DOMAINS:raise ValueError("unknown synthesis domain")
    return 2 if domain=="range" else 4


def atoms(stratum):
    """Fixed order, finite literal alphabet growing in bit length by stratum."""
    if type(stratum) is not int or not 3<=stratum<=96:
        raise ValueError("invalid grammar stratum")
    # Keep common predicates first; include every slot-to-slot comparison
    # and signed literals from the declared stratum alphabet.
    vals=[0,1,-1]
    high=(1<<max(1,stratum//4))-1
    if high>1:vals.extend((high,-high))
    return [E(op,V(a),V(b)) for a,b in ((0,1),(0,2),(1,2),(1,0),(2,0),(2,1)) for op in OPS]+[
        E(op,V(a),I(k)) for a,k,op in product(range(3),vals,OPS)]


@lru_cache(maxsize=2048)
def cardinality(size,leaves):
    """Exact cardinality of predicate trees with exactly size AST nodes."""
    if size<3:return 0
    if size==3:return leaves
    return cardinality(size-1,leaves)+2*sum(
        cardinality(k,leaves)*cardinality(size-1-k,leaves) for k in range(3,size-3))


def unrank(size,rank,leaves):
    if size==3:return leaves[rank]
    unary=cardinality(size-1,len(leaves))
    if rank<unary:return E("not",unrank(size-1,rank,leaves))
    rank-=unary
    for op in ("and","or"):
        for left_size in range(3,size-3):
            right_size=size-1-left_size
            a=cardinality(left_size,len(leaves));b=cardinality(right_size,len(leaves))
            if rank<a*b:
                return E(op,unrank(left_size,rank//b,leaves),unrank(right_size,rank%b,leaves))
            rank-=a*b
    raise ValueError("rank outside stratum")


def genome(domain,rank):
    if type(rank) is not int or not 0<=rank<=MAX_RANK:
        raise ValueError("invalid grammar rank")
    nv=variants(domain);variant=rank%nv;rank//=nv
    for size in range(3,97):
        leaves=atoms(size);n=cardinality(size,len(leaves))
        if rank<n:
            return {"variant":variant,"predicate":unrank(size,rank,leaves)}
        rank-=n
    raise ir.ResourceLimit("physical grammar rank exhausted")


def _substitute(p,slots):
    if p[0]=="v":return V(slots[p[1]])
    if p[0] in ("i","b","q"):return p[:]
    return [p[0],*(_substitute(a,slots) for a in p[1:])]


def build(domain,g):
    if type(g) is not dict or set(g)!={"variant","predicate"} or type(g["variant"]) is not int or not 0<=g["variant"]<variants(domain):
        raise ValueError("invalid genotype")
    p=g["predicate"]
    # Restrict the evolved hole to the enumerated pure boolean grammar. All
    # subtrees have explicit types; arbitrary valid IR is not a genome.
    def grammar(e):
        op=e[0]
        if op in OPS:
            if len(e)!=3 or any(type(a) is not list or len(a)!=2 or a[0] not in ("v","i") for a in e[1:]):
                raise ValueError("invalid predicate atom")
        elif op in ("not","and","or"):
            for a in e[1:]:grammar(a)
        else:raise ValueError("unsupported predicate production")
    t,_=ir.typecheck(p,("i","i","i"),ir.Limits(nodes=96))
    if t!="b":raise ValueError("predicate must be boolean")
    grammar(p)
    v=g["variant"]
    outer="recur" if v&1 else "fold"
    inner="recur" if v&2 else "fold"

    def let(n,value,body):return E("let",value,body(n+1,V(n)))
    def loop(n,op,count,initial,body):return E(op,count,initial,body(n+2,V(n),V(n+1)))
    def pred(n,x,y,z,body):
        return let(n,x,lambda n,x:let(n,y,lambda n,y:let(n,z,lambda n,z:body(
            n,_substitute(p,(x[1],y[1],z[1]))))))
    a=V(0)
    if domain=="range":
        root=loop(3,outer,E("len",a),I(0),lambda n,i,acc:
            pred(n,E("get",a,i),V(1),V(2),lambda n,c:
                 E("if",c,E("add",acc,I(1)),acc)))
    elif domain=="sort":
        # Adjacent exchange program; evolution changes the decision tree.
        root=let(1,E("len",a),lambda n,size:
            loop(n,outer,size,a,lambda n,_,arr:
                loop(n,inner,E("max",I(0),E("sub",size,I(1))),arr,lambda n,j,acc:
                    let(n,E("add",j,I(1)),lambda n,k:
                        pred(n,E("get",acc,j),E("get",acc,k),I(0),lambda n,c:
                            E("if",c,E("swap",acc,j,k),acc))))))
    elif domain=="graph":
        # Repeated relaxation is a different structure from J's fixed BFS.
        # The edge guard is fixed by the graph contract; the relaxation
        # predicate, structural fold type and composition are synthesized.
        g0,s,t=a,V(1),V(2)
        def graph_body(n,size):
            inf=E("add",size,I(1))
            init=loop(n,"fold",size,E("array"),lambda n,i,acc:
                       E("append",acc,E("if",E("eq",i,s),I(0),inf)))
            def relax(n,_,arr):
                return loop(n,inner,E("mul",size,size),arr,lambda n,j,acc:
                    let(n,E("div",j,size),lambda n,u:
                        let(n,E("mod",j,size),lambda n,w:
                            E("if",E("edge",g0,u,w),
                              pred(n,E("add",E("get",acc,u),I(1)),E("get",acc,w),inf,
                                   lambda n,c:E("if",c,E("set",acc,w,E("add",E("get",acc,u),I(1))),acc)),
                              acc)))))
            return let(n,loop(n,outer,size,init,relax),lambda n,d:
                let(n,E("get",d,t),lambda n,dst:E("if",E("ge",dst,inf),I(-1),dst)))
        root=let(3,E("order",a),graph_body)
    else:
        # Enumerate masks, with an explicit pair of weight/value accumulators.
        # The evolving predicate decides which subsets enter the maximum.
        w,vals,cap=a,V(1),V(2)
        def subset(n,size):
            def each(n,mask,best):
                totals=loop(n,inner,size,E("pair",I(0),I(0)),lambda n,i,acc:
                    E("if",E("bit",mask,i),E("pair",E("add",E("fst",acc),E("get",w,i)),
                        E("add",E("snd",acc),E("get",vals,i))),acc))
                return let(n,totals,lambda n,pair:
                    pred(n,E("fst",pair),cap,E("snd",pair),lambda n,c:
                         E("if",c,E("max",best,E("snd",pair)),best)))
            return loop(n,outer,E("pow2",size),I(0),each)
        root=let(3,E("len",w),subset)
    program={"version":ir.VERSION,"domain":domain,"body":root}
    ir.validate(program)
    return program


def describe(program):
    counts={}
    def walk(e):
        op=e[0];counts[op]=counts.get(op,0)+1
        if op not in ("i","b","q","v"):
            for a in e[1:]:walk(a)
    walk(program["body"])
    return {"nodes":ir.validate(program),"structure":counts,
            "descriptor":ir.digest(counts),"regime_hypothesis":{
                "sort":"quadratic_adjacent_exchange","range":"linear_scan",
                "graph":"cubic_relaxation","knapsack":"exponential_subset_fold"
            }[program["domain"]]}


def _samples(domain,inputs):
    # Discovery-only local truth obligations. Used for proposal ranking, not
    # for the independent final program oracle. A failure is never hidden.
    out=[]
    for case in inputs:
        if domain=="range":
            a,lo,hi=case
            out.extend(([x,lo,hi],lo<=x<=hi) for x in a)
        elif domain=="sort":
            a=case[0]
            out.extend(([x,y,0],x>y) for x,y in product(a,a))
        elif domain=="graph":
            n=len(case[0])
            out.extend(([x,y,n+1],x<y) for x,y in product(range(n+2),repeat=2))
        else:
            w,v,cap=case
            out.extend(([x,cap,y],x<=cap) for x,y in zip(w,v))
            out.extend((([0,cap,0],True),([cap+1,cap,0],False)))
    # Bound the independent ranking sample; deterministic order.
    return out[:256]


def _predict(predicate,samples):
    # A compact evaluator for the boolean-hole grammar, separate from the
    # full program interpreter. This only ranks proposals.
    import operator
    binary={"lt":operator.lt,"le":operator.le,"gt":operator.gt,"ge":operator.ge,
            "eq":operator.eq,"ne":operator.ne,"and":operator.and_,"or":operator.or_}
    def run(e,env):
        if e[0]=="v":return env[e[1]]
        if e[0]=="i":return e[1]
        if e[0]=="not":return not run(e[1],env)
        return binary[e[0]](run(e[1],env),run(e[2],env))
    return sum(run(predicate,x)!=y for x,y in samples)


def project(domain,rank,*,policy="adaptive_v1",prior=None,budget=BUDGET):
    """One finite research project, with freeze-before-holdout selection.

    Every project evaluates its own fair rank even on the adaptive policy.
    Extra proposals have exact lineage; no held-out outcomes guide selection.
    """
    if domain not in DOMAINS or policy not in POLICIES or type(budget) is not int or not 4<=budget<=BUDGET:
        raise ValueError("invalid synthesis policy")
    first=genome(domain,rank)
    discovery=verify.cases(domain,0,"discovery")
    validation=verify.cases(domain,0,"validation",previous=discovery)
    rows=[];seen={}
    def admit(g,operator,parents=(),source_rank=None):
        try:program=build(domain,g)
        except ir.ResourceLimit:return False
        key=ir.digest(program)
        encoding=ir.canonical(program)
        if key in seen:
            if seen[key]!=encoding:raise RuntimeError('synthesis digest collision')
            return False
        seen[key]=encoding
        result=verify.evaluate(program,discovery,phase="discovery")
        rows.append({"id":key,"genome":g,"program":program,"operator":operator,
                     "operator_version":VERSION,"parents":list(parents),"rank":source_rank,
                     "descriptor":describe(program),"discovery":result})
        return True
    admit(first,"enumerate",source_rank=rank)
    nv=variants(domain)
    if policy=="adaptive_v1":
        # Local grammar seeds cover distinct comparisons; a previous discovery
        # winner may be reused without importing its hidden-test outcomes.
        if prior is not None:
            pg=prior["genome"]
            if ir.digest(build(domain,pg))!=prior["id"]:raise ValueError("prior identity mismatch")
            admit(pg,"reuse_discovery",parents=(prior["id"],))
        for j in (0,1,2,3,8,9,10,11,4,5):
            if len(rows)>=min(budget-2,9):break
            r=j*nv+(rank%nv)
            admit(genome(domain,r),"enumerate",source_rank=r)
        # Materialize the actual counterexample obligations before ranking
        # composed predicates. Only discovery failures can affect proposals.
        failures=[];keys=set()
        for row in rows:
            for f in row['discovery']['counterexamples']:
                for case in (f['minimized_input'],f['input']):
                    key=ir.canonical(case)
                    if key not in keys:keys.add(key);failures.append(case)
        samples=_samples(domain,failures+discovery)
        # Counterexample-guided typed crossover: combine subtrees of real
        # evaluated parents; rank combinations on discovery obligations only.
        pool=list(rows)
        proposals=[]
        for a,b in product(pool,pool):
            if a["id"]==b["id"]:continue
            for op in ("and","or"):
                p=E(op,a["genome"]["predicate"],b["genome"]["predicate"])
                proposals.append((_predict(p,samples),ir.canonical(p),op,a,b,p))
        proposals.sort(key=lambda x:x[:2])
        for _,__,op,a,b,p in proposals:
            if len(rows)>=budget-1:break
            admit({"variant":rank%nv,"predicate":p},"crossover_"+op,(a["id"],b["id"]))
        # Typed mutation of the best discovery hypothesis; preserve syntax
        # identity even if a particular mutation is semantically equivalent.
        for a in sorted(rows,key=lambda a:(_predict(a["genome"]["predicate"],samples),a["id"])):
            if len(rows)>=budget:break
            g=a["genome"]
            if admit({"variant":(g["variant"]+1)%nv,"predicate":g["predicate"]},
                     "mutate_fold",(a["id"],)):break
    j=0
    while len(rows)<budget:
        r=(rank+j)% (MAX_RANK+1);j+=1
        admit(genome(domain,r),"enumerate",source_rank=r)
        if j>budget*4:raise RuntimeError("grammar did not produce enough distinct candidates")
    eligible=[]
    for row in rows:
        if row["discovery"]["state"]=="verified":
            row["validation"]=verify.evaluate(row["program"],validation,phase="validation")
            if row["validation"]["state"]=="verified":eligible.append(row)
        else:row["validation"]=None
    # Only training and validation are present at the selection boundary.
    winner=min(eligible,key=lambda a:(a["discovery"]["cost"]+a["validation"]["cost"],
                                    a["descriptor"]["nodes"],a["id"]),default=None)
    selected=winner["id"] if winner else None
    freeze=ir.digest({"domain":domain,"rank":rank,"policy":policy,"selected":selected,
                      "training":[[r["id"],r["discovery"],r["validation"]] for r in rows]})
    checks={};baseline={}
    if winner:
        prior_cases=discovery+validation
        for phase in ("holdout","replication"):
            inputs=verify.cases(domain,rank,phase,previous=prior_cases)
            prior_cases.extend(inputs)
            checks[phase]=verify.evaluate(winner["program"],inputs,phase=phase)
            fixed=[verify.baseline_j(domain,c) for c in inputs]
            if any(ir.canonical(x[0])!=ir.canonical(verify.reference(domain,c)) for x,c in zip(fixed,inputs)):
                raise ArithmeticError("fixed J baseline disagrees with independent oracle")
            baseline[phase]={"unit":fixed[0][2],"cost":sum(x[1] for x in fixed) if fixed[0][1] is not None else None,
                             "input_sha256":ir.digest(inputs),"all_correct":True,
                             "comparison":"different cost units; do not compare numerical ratios"}
    state=("unknown" if not winner else "refuted" if any(r["state"]=="refuted" for r in checks.values()) else
           "unknown" if any(r["state"]!="verified" for r in checks.values()) else "verified")
    # Persistent training winner is independent of held-out test outcomes.
    learning=min(rows,key=lambda r:(-r["discovery"]["passed"],r["discovery"]["cost"],
                                    r["descriptor"]["nodes"],r["id"]))
    return {"version":VERSION,"domain":domain,"rank":rank,"policy":policy,"budget":budget,
            "prior":prior,"rows":rows,"freeze":freeze,"selected":selected,"checks":checks,"baseline_j":baseline,
            "state":state,"learning":{"id":learning["id"],"genome":learning["genome"]},
            "diversity":len({r["descriptor"]["descriptor"] for r in rows}),
            "scope":"finite independent oracle observations; no universal or novelty claim"}


def selected_row(record):
    return next((r for r in record["rows"] if r["id"]==record["selected"]),None)


def replay(record):
    try:
        if type(record) is not dict or record.get("version")!=VERSION:return False
        expected=project(record["domain"],record["rank"],policy=record["policy"],prior=record["prior"],budget=record["budget"])
        return ir.canonical(expected)==ir.canonical(record)
    except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,RecursionError):return False
