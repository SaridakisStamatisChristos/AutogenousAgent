"""Q reviewed producer operators. No store, credentials, model or tool dispatch."""
from fractions import Fraction
from . import lab_evolution_dsl as d

def graph_adjacency(g):
    masks=[0]*g["n"]
    for a,b in g["edges"]:masks[a]|=1<<b;masks[b]|=1<<a
    return masks

def independent_set(adj,weights):
    # Include/exclude recursion, distinct from exhaustive mask oracle.
    best=(0,0)
    def visit(available,mask,total):
        nonlocal best
        if not available:
            if total>best[0] or total==best[0] and mask<best[1]:best=(total,mask)
            return
        bit=available&-available;i=bit.bit_length()-1;rest=available^bit
        visit(rest,mask,total)
        visit(rest&~adj[i],mask|bit,total+weights[i])
    visit((1<<len(adj))-1,0,0)
    return {"value":best[0],"mask":best[1]}

def greedy(adj,weights):
    available=(1<<len(adj))-1;mask=total=0
    for i in sorted(range(len(adj)),key=lambda i:(-weights[i],i)):
        if available>>i&1:
            mask|=1<<i;total+=weights[i];available&=~((1<<i)|adj[i])
    return {"value":total,"mask":mask}

def project(case):
    from . import synthesis_search as s
    return s.project("sort",case["rank"],policy="adaptive_v1",budget=4)

def bench(p):
    from . import synthesis_search as s,synthesis_verify as v,synthesis_ir as ir
    row=s.selected_row(p);extra=[]
    if p["state"]=="verified" and row is not None:
        # Fixed Q partition separate from N training and final partitions.
        for arr in ([11,-13,11,0,-1,8,7],[999],[9,7,5,3,1,0,-2,-4]):
            case=[arr];expected=v.reference("sort",case)
            try:
                value,cost=ir.evaluate(row["program"],case)
                state="verified" if d.same(value,expected) else "refuted"
            except (ValueError,ArithmeticError,ir.ResourceLimit):
                value=cost=None;state="unknown"
            extra.append({"input":case,"output":value,"cost":cost,"reference":expected,"state":state})
    return {"project":p,"extra":extra}

def trajectory(case):
    value=case["seed"];out=[]
    for _ in range(case["steps"]):
        value=(7*value+3)%97;out.append(value)
    return out

def freq(xs):
    out=[0]*97
    for x in xs:out[x]+=1
    return out

def stat(xs):
    n=sum(xs);s=sum(i*x for i,x in enumerate(xs));ss=sum(i*i*x for i,x in enumerate(xs))
    mean=Fraction(s,n);var=Fraction(ss,n)-mean*mean
    return {"n":n,"mean":[mean.numerator,mean.denominator],"variance":[var.numerator,var.denominator],
            "coverage":sum(x>0 for x in xs),"frequencies":xs}

def _statement(case):
    from .math_statements import generated
    return generated(case["rank"])

def _proof(s):
    from .math_search import research
    return research(s,limit=32)

def execute(plan,case):
    if type(plan) is dict and type(plan.get('version')) is int and plan['version']==2:
        from .transfer import execute as execute_transfer
        return execute_transfer(plan,case)
    compiled,missing=d.compile_plan(plan,[d.CAPABILITY])
    if missing:raise ValueError("unavailable operator")
    p=compiled["plan"];d.validate_case(p["domain"],case);values={"input":case}
    funcs={"graph_adjacency_v1":graph_adjacency,"graph_weights_v1":lambda g:g["weights"],
           "independent_set_v1":independent_set,"greedy_set_v1":greedy,
           "statement_v1":_statement,"proof_search_v1":_proof,
           "program_search_v1":project,"heldout_benchmark_v1":bench,
           "trajectory_v1":trajectory,"frequency_v1":freq,"statistics_v1":stat}
    trace=[]
    for n in p["nodes"]:
        value=funcs[n["op"]](*(values[a] for a in n["inputs"]))
        if len(d.canonical(value))>d.MAX_RECORD:raise ValueError("bounded operator output")
        values[n["id"]]=value;trace.append({"id":n["id"],"sha256":d.digest(value)})
    return {"output":values[p["sink"]],"trace":trace}
