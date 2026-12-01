"""Independent Q end-to-end references. Producer cannot select its oracle."""
from fractions import Fraction
from . import lab_evolution_dsl as d

def graph(g):
    best=(-1,0)
    for mask in range(1<<g["n"]):
        if any(mask>>a&1 and mask>>b&1 for a,b in g["edges"]):continue
        value=sum(w for i,w in enumerate(g["weights"]) if mask>>i&1)
        if value>best[0]:best=(value,mask)
    return {"value":best[0],"mask":best[1]}

def closed_trajectory(c):
    return [(pow(7,i,97)*c["seed"]+3*(pow(7,i,97)-1)*pow(6,-1,97))%97 for i in range(1,c["steps"]+1)]

def simulation(c):
    xs=closed_trajectory(c)
    n=len(xs);mu=Fraction(sum(xs),n);var=sum((Fraction(x)-mu)**2 for x in xs)/n
    return {"n":n,"mean":[mu.numerator,mu.denominator],"variance":[var.numerator,var.denominator],
            "coverage":len(set(xs)),"frequencies":[xs.count(i) for i in range(97)]}

def check(plan,case,obs):
    if type(plan) is dict and type(plan.get('version')) is int and plan['version']==2:
        from .transfer import check as check_transfer
        return check_transfer(plan,case,obs)
    try:
        if type(obs) is not dict or set(obs)!={"output","trace"}:return False
        p=d.normalize(plan);d.validate_case(p["domain"],case);trace=obs["trace"];out=obs["output"]
        if type(trace) is not list or len(trace)!=len(p["nodes"]):return False
        for n,t in zip(p["nodes"],trace):
            if type(t) is not dict or set(t)!={"id","sha256"} or t["id"]!=n["id"]:return False
            d.sha(t["sha256"])
        if trace[-1]["id"]!=p["sink"] or trace[-1]["sha256"]!=d.digest(out):return False
        domain=p["domain"]
        # Independently bind every intermediate digest, not only the sink.
        if domain=="graph_optimization":
            masks=[sum(1<<j for j in range(case["n"]) if [min(i,j),max(i,j)] in case["edges"]) for i in range(case["n"])]
            refs={"graph_adjacency_v1":masks,"graph_weights_v1":case["weights"],
                  "independent_set_v1":graph(case),"greedy_set_v1":graph(case)}
        elif domain=="simulation_statistics":
            xs=closed_trajectory(case)
            refs={"trajectory_v1":xs,"frequency_v1":[xs.count(i) for i in range(97)],
                  "statistics_v1":simulation(case)}
        elif domain=="symbolic_proof":
            from .math_statements import generated
            refs={"statement_v1":generated(case["rank"]),"proof_search_v1":out}
        elif domain=="algorithm_benchmark":
            refs={"program_search_v1":out["project"],"heldout_benchmark_v1":out}
        else:return False
        if any(t["sha256"]!=d.digest(refs[n["op"]]) for n,t in zip(p["nodes"],trace)):return False
        if domain=="graph_optimization":return d.same(out,graph(case))
        if domain=="simulation_statistics":return d.same(out,simulation(case))
        if domain=="symbolic_proof":
            from . import math_search as s,math_statements as m
            return s.verify_record(out,expected_statement=m.generated(case["rank"]),
                                   expected_policy="adaptive_v1",expected_limit=32)
        if domain=="algorithm_benchmark":
            from . import synthesis_search as s,synthesis_ir as ir,synthesis_verify as v
            if type(out) is not dict or set(out)!={"project","extra"}:return False
            pr=out["project"]
            if pr["rank"]!=case["rank"] or pr["domain"]!="sort" or pr["budget"]!=4 or pr["policy"]!="adaptive_v1" or pr["prior"] is not None or not s.replay(pr):return False
            row=s.selected_row(pr);expected=[]
            if pr["state"]=="verified" and row:
                old=v.partitions("sort",pr["rank"])
                old_cases={ir.canonical(c) for cases in old.values() for c in cases}
                old_cases.update(ir.canonical(c) for c in v.cases("sort",0,"discovery"))
                old_cases.update(ir.canonical(c) for c in v.cases("sort",0,"validation",
                    previous=v.cases("sort",0,"discovery")))
                for a in ([11,-13,11,0,-1,8,7],[999],[9,7,5,3,1,0,-2,-4]):
                    c=[a];ref=v.reference("sort",c)
                    if ir.canonical(c) in old_cases:return False
                    try:
                        val,cost=ir.evaluate(row["program"],c)
                        state="verified" if d.same(val,ref) else "refuted"
                    except (ValueError,ArithmeticError,ir.ResourceLimit):
                        val=cost=None;state="unknown"
                    expected.append({"input":c,"output":val,"cost":cost,"reference":ref,"state":state})
            return d.same(out["extra"],expected)
        return False
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,RecursionError):return False

def reductions(domain,c):
    if domain=="graph_optimization":
        n=c["n"]
        for i in range(n):
            if n>1:
                yield {"n":n-1,"edges":[[a-int(a>i),b-int(b>i)] for a,b in c["edges"] if i not in (a,b)],
                       "weights":c["weights"][:i]+c["weights"][i+1:]}
        for i in range(len(c["edges"])):
            yield {**c,"edges":c["edges"][:i]+c["edges"][i+1:]}
        for i,x in enumerate(c["weights"]):
            if x>1:yield {**c,"weights":c["weights"][:i]+[x-1]+c["weights"][i+1:]}
    elif domain in ("symbolic_proof","algorithm_benchmark"):
        if c["rank"]:yield {"rank":c["rank"]-1}
    else:
        if c["steps"]>1:yield {**c,"steps":c["steps"]//2}
        if c["seed"]:yield {**c,"seed":c["seed"]//2}


def minimize(plan,case,obs):
    from .lab_evolution_ops import execute
    original=d.digest(case);attempts=0
    while attempts<16:
        improved=False
        for small in reductions(plan["domain"],case):
            if attempts>=16:break
            attempts+=1;out=execute(plan,small)
            if not check(plan,small,out):
                case,obs=small,out;improved=True;break
        if not improved:break
    return {"case":case,"observed":obs,"original_sha256":original,"attempts":attempts,
            "scope":"bounded deterministic strictly reducing witness search"}


def review(plan,capabilities):
    # Falsification only, no execution authority. Unknown operators remain inert.
    p=d.normalize(plan)
    if p['version']==2:
        from .transfer import review as review_transfer
        return review_transfer(p,capabilities)
    try:compiled,missing=d.compile_plan(p,capabilities)
    except ValueError as exc:return {"state":"rejected","reason":str(exc),"missing":[],"fixtures":0,"mutations":0,"witness":None}
    if missing:return {"state":"missing","reason":"unreviewed capability or operator","missing":missing,"fixtures":0,"mutations":0,"witness":None}
    from .lab_evolution_ops import execute
    from itertools import combinations
    import copy
    cases=d.fixtures(p,0,"review")
    if p["domain"]=="graph_optimization":
        # Complete 0..3 vertex edge masks (positive bounded weights), then star.
        cases=[{"n":n,"edges":[list(e) for j,e in enumerate(combinations(range(n),2)) if mask>>j&1],
                "weights":[i+1 for i in range(n)]} for n in range(1,4) for mask in range(1<<(n*(n-1)//2))]+cases
    for i,c in enumerate(cases):
        obs=execute(p,c)
        if not check(p,c,obs):
            # First failing case in deterministic size/mask-ordered fixture prefix.
            return {"state":"rejected","reason":"independent fixture counterexample","missing":[],"fixtures":i+1,
                    "mutations":0,"witness":minimize(p,c,obs)}
        # Tamper the semantic output and the digest together; checker must not
        # mistake a consistent hash for correct mathematics.
        bad=copy.deepcopy(obs);bad["output"]=None;bad["trace"][-1]["sha256"]=d.digest(None)
        if check(p,c,bad):
            return {"state":"rejected","reason":"oracle accepted tampered output","missing":[],"fixtures":i+1,"mutations":i+1,"witness":c}
    return {"state":"reviewed","reason":"independent fixtures and mutations passed","missing":[],
            "fixtures":len(cases),"mutations":len(cases),"witness":None}
