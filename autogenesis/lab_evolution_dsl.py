"""Q1: closed versioned DAG contract. Data never supplies executable authority."""
from hashlib import sha256
import json
import re
from types import MappingProxyType

VERSION=1
CAPABILITY="reviewed_local_cpu_v1"
MAX_COST=2_000_000_000
MAX_NODES=8
MAX_CASES=4
MAX_RUNS=8
MAX_PROPOSALS=32
MAX_RECORD=524288
MAX_WORKER_OUTPUT=60*1024
HEX=re.compile(r"[0-9a-f]{64}")
IDENT=re.compile(r"[a-z][a-z0-9_]{0,47}")
DOMAINS=("graph_optimization","symbolic_proof","algorithm_benchmark","simulation_statistics")
FAMILIES=MappingProxyType({x:"composed_lab" for x in DOMAINS})

def canonical(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(v):return sha256(canonical(v).encode("ascii")).hexdigest()
def same(a,b):return canonical(a)==canonical(b)
def integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise ValueError("integer outside Q contract")
    return x
def ident(x):
    if type(x) is not str or IDENT.fullmatch(x) is None:raise ValueError("invalid inert identifier")
    return x
def sha(x):
    if type(x) is not str or HEX.fullmatch(x) is None:raise ValueError("invalid digest")
    return x
def load(raw):
    if type(raw) is not str or len(raw)>MAX_RECORD:raise ValueError("Q JSON size bound")
    def pairs(xs):
        out={}
        for k,v in xs:
            if k in out:raise ValueError("duplicate key")
            out[k]=v
        return out
    def bad(_):raise ValueError("nonfinite JSON")
    try:return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
    except RecursionError as exc:raise ValueError("Q JSON depth") from exc

# Tuples express both a type and unit; no implicit coercion.
T_GRAPH=("weighted_simple_graph","vertices")
T_ADJ=("adjacency_masks","vertices")
T_WEIGHT=("weight_vector","utility_points")
T_OPT=("independent_set","utility_points")
T_RANK=("conjecture_rank","rank")
T_STMT=("quantified_statement","exact_symbolic")
T_PROOF=("proof_record","checked_evidence")
T_ALG=("synthesis_rank","rank")
T_PROJECT=("synthesis_project","typed_program")
T_BENCH=("benchmark_record","interpreter_operations")
T_SIM=("simulation_parameters","steps")
T_PATH=("residue_trajectory","residues_mod_97")
T_FREQ=("frequency_vector","observations")
T_STAT=("sample_statistics","exact_residue_moments")
# Each entry: ordered input port signatures, output port, bounded work estimate.
OPS=MappingProxyType({
    "graph_adjacency_v1":((T_GRAPH,),T_ADJ,256),
    "graph_weights_v1":((T_GRAPH,),T_WEIGHT,32),
    "independent_set_v1":((T_ADJ,T_WEIGHT),T_OPT,4096),
    "greedy_set_v1":((T_ADJ,T_WEIGHT),T_OPT,256),
    "statement_v1":((T_RANK,),T_STMT,4096),
    "proof_search_v1":((T_STMT,),T_PROOF,200000000),
    "program_search_v1":((T_ALG,),T_PROJECT,500000000),
    "heldout_benchmark_v1":((T_PROJECT,),T_BENCH,50000000),
    "trajectory_v1":((T_SIM,),T_PATH,256),
    "frequency_v1":((T_PATH,),T_FREQ,256),
    "statistics_v1":((T_FREQ,),T_STAT,1024),
})
CONTRACTS=MappingProxyType({
    "graph_optimization":(T_GRAPH,T_OPT,"maximize_independent_set_weight","mask","exhaustive_subsets_v1"),
    "symbolic_proof":(T_RANK,T_PROOF,"investigate_quantified_statement","canonical_statement","checked_math_record_v1"),
    "algorithm_benchmark":(T_ALG,T_BENCH,"evaluate_synthesized_sort","typed_program","independent_sort_reference_v1"),
    "simulation_statistics":(T_SIM,T_STAT,"estimate_finite_trajectory_moments","residue_trajectory","closed_form_trajectory_v1"),
})
# Bounded declared resource accounting units are not measured CPU instructions.
ORACLE_COST=MappingProxyType({"graph_optimization":4096,"symbolic_proof":200000000,
             "algorithm_benchmark":1000000000,"simulation_statistics":2048})
# One case per partition for expensive domains; 2..4 for inexpensive domains.
def estimate(domain,nodes,cases):
    return cases*(sum(OPS[n["op"]][2] if n["op"] in OPS else MAX_COST for n in nodes)+ORACLE_COST[domain])

def node(id,op,inputs):
    ins,out,_=OPS[op]
    return {"id":id,"op":op,"version":1,"inputs":list(inputs),
            "ports":[list(t) for t in ins],"output":list(out)}

def proposal(domain,*,scale=4,cases=None,parent=None,variant=0):
    if domain not in DOMAINS:raise ValueError("unsupported domain")
    integer(scale,2,8);integer(variant,0,1)
    if variant and domain!="graph_optimization":raise ValueError("unknown variant")
    if parent is not None:sha(parent)
    if cases is None:cases=1 if domain in ("symbolic_proof","algorithm_benchmark") else 2
    integer(cases,1,MAX_CASES)
    if domain=="graph_optimization":
        nodes=[node("adj","graph_adjacency_v1",["input"]),node("weights","graph_weights_v1",["input"]),
               node("result","greedy_set_v1" if variant else "independent_set_v1",["adj","weights"])]
    elif domain=="symbolic_proof":
        nodes=[node("statement","statement_v1",["input"]),node("result","proof_search_v1",["statement"])]
    elif domain=="algorithm_benchmark":
        nodes=[node("project","program_search_v1",["input"]),node("result","heldout_benchmark_v1",["project"])]
    else:
        nodes=[node("path","trajectory_v1",["input"]),node("freq","frequency_v1",["path"]),
               node("result","statistics_v1",["freq"])]
    i,o,obj,candidate,oracle=CONTRACTS[domain]
    return {"version":1,"domain":domain,"input":list(i),"output":list(o),"objective":obj,
            "candidate":candidate,"data":{"kind":"local_deterministic_v1","scale":scale,"external":False},
            "nodes":nodes,"sink":"result","oracle":oracle,"verifier":"strict_independent_v1",
            "termination":{"cases":cases,"timeout_seconds":30},
            "budget":{"unit":"reviewed_work_upper_bound_v1","per_partition":estimate(domain,nodes,cases)},
            "capabilities":[CAPABILITY],"parent":parent}

def normalize(p):
    if type(p) is dict and type(p.get('version')) is int and p['version']==2:
        from .transfer import normalize as normalize_transfer
        return normalize_transfer(p)
    if type(p) is not dict or set(p)!=set(proposal("graph_optimization")):
        raise ValueError("unknown or missing plan field")
    if len(canonical(p))>16384:raise ValueError("plan size")
    integer(p["version"],1,1)
    domain=p["domain"]
    if type(domain) is not str or domain not in DOMAINS:raise ValueError("unknown domain")
    d=p["data"];t=p["termination"]
    if type(d) is not dict or set(d)!={"kind","scale","external"} or type(t) is not dict or set(t)!={"cases","timeout_seconds"}:
        raise ValueError("invalid data/termination")
    expected=proposal(domain,scale=d["scale"],cases=t["cases"],parent=p["parent"])
    nodes=p["nodes"]
    if type(nodes) is not list or not 2<=len(nodes)<=MAX_NODES:raise ValueError("DAG node count")
    ids=set();normalized=[]
    for n in nodes:
        if type(n) is not dict or set(n)!={"id","op","version","inputs","ports","output"}:raise ValueError("unknown node field")
        id=ident(n["id"]);op=ident(n["op"]);integer(n["version"],1,1)
        if id=="input" or id in ids:raise ValueError("duplicate node")
        ids.add(id)
        ins=n["inputs"];ports=n["ports"]
        if type(ins) is not list or type(ports) is not list or not 1<=len(ins)==len(ports)<=3:raise ValueError("node arity")
        for a in ins:ident(a)
        for ty in [*ports,n["output"]]:
            if type(ty) is not list or len(ty)!=2:raise ValueError("typed unit pair required")
            for x in ty:ident(x)
        normalized.append(n)
    sink=ident(p["sink"]);ident(p["oracle"]);ident(p["verifier"])
    if sink not in ids:raise ValueError("sink absent")
    # Canonical topological order, independent of submitted list order.
    remaining={n["id"]:n for n in normalized};types={"input":p["input"]};ordered=[]
    while remaining:
        ready=sorted(id for id,n in remaining.items() if all(a in types for a in n["inputs"]))
        if not ready:raise ValueError("cycle or dangling input")
        for id in ready:
            n=remaining.pop(id)
            if not same(n["ports"],[types[a] for a in n["inputs"]]):raise ValueError("type or unit mismatch")
            if n["op"] in OPS:
                ins,out,_=OPS[n["op"]]
                if not same(n["ports"],ins) or not same(n["output"],out):raise ValueError("registered signature mismatch")
            types[id]=n["output"];ordered.append(n)
    # No unused nodes, even if a malicious expensive branch looks innocuous.
    reachable={sink}
    for n in reversed(ordered):
        if n["id"] in reachable:reachable.update(n["inputs"])
    if reachable!=ids|{"input"}:raise ValueError("dead branch or input")
    if not same(types[sink],p["output"]):raise ValueError("sink output mismatch")
    if p["oracle"] in {n["op"] for n in nodes}|{p["verifier"]}:raise ValueError("circular oracle")
    expected["nodes"]=ordered;expected["sink"]=sink
    expected["budget"]={"unit":"reviewed_work_upper_bound_v1","per_partition":estimate(domain,ordered,t["cases"])}
    expected["oracle"]=p["oracle"];expected["verifier"]=p["verifier"]
    if not same({**p,"nodes":ordered},expected):raise ValueError("inconsistent plan contract")
    return expected

def compile_plan(p,capabilities):
    p=normalize(p)
    if p['version']==2:
        from .transfer import compile_plan as compile_transfer
        return compile_transfer(p,capabilities)
    missing=["operator:"+n["op"] for n in p["nodes"] if n["op"] not in OPS]
    if p["oracle"]!=CONTRACTS[p["domain"]][-1]:missing.append("oracle:"+p["oracle"])
    if p["verifier"]!="strict_independent_v1":missing.append("verifier:"+p["verifier"])
    if CAPABILITY not in capabilities:missing.append("capability:"+CAPABILITY)
    if missing:return None,sorted(set(missing))
    if p["budget"]["per_partition"]>MAX_COST:raise ValueError("resource bound exceeded")
    return {"version":1,"plan":p,"sha256":digest(p),"registry":registry_digest(),
            "capabilities":[CAPABILITY]},[]

def registry_digest():
    return digest({"version":VERSION,"operators":dict(OPS),"contracts":dict(CONTRACTS),
                   "oracle_cost":dict(ORACLE_COST),"max_cost":MAX_COST})

def fixtures(p,run,partition):
    if type(p) is dict and type(p.get('version')) is int and p['version']==2:
        from .transfer import fixtures as transfer_fixtures
        return transfer_fixtures(p,run,partition)
    from random import Random
    from itertools import combinations
    integer(run,0,MAX_RUNS-1)
    if partition not in ("discovery","hidden","review"):raise ValueError("unknown partition")
    p=normalize(p);domain=p["domain"];s=p["data"]["scale"]
    # Fixed disjoint namespaces (not cryptographic secrecy from the local operator).
    seed=int(digest({"plan":digest(p),"run":run,"partition":partition}),16)
    rng=Random(seed);out=[]
    for j in range(p["termination"]["cases"]):
        if domain=="graph_optimization":
            n=s;edges=[[a,b] for a,b in combinations(range(n),2) if rng.randrange(3)==0]
            weights=[rng.randrange(1,10) for _ in range(n)]
            # Distinct actual inputs, not merely distinct metadata hashes.
            weights[0]=1+4*("discovery","hidden","review").index(partition)+j
            if partition=="review" and j==0: # star: greedy high weight center loses to leaves
                n=max(3,s);edges=[[0,i] for i in range(1,n)];weights=[3]+[2]*(n-1)
            case={"n":n,"edges":edges,"weights":weights}
        elif domain=="symbolic_proof":
            # P grammar: separate exact ranks, no arbitrary external expression.
            case={"rank":12*(s-2)+((0 if partition=="discovery" else 4 if partition=="hidden" else 2)+j+run)%12}
        elif domain=="algorithm_benchmark":
            case={"rank":(s-2)*12+((0 if partition=="discovery" else 1 if partition=="hidden" else 2)+j+run)%12}
        else:
            # Disjoint seed bands per partition; distinct steps within it.
            case={"seed":32*("discovery","hidden","review").index(partition)+rng.randrange(32),
                  "steps":s*16+j}
        out.append(case)
    return out



def validate_case(domain,c):
    if type(c) is not dict:raise ValueError("invalid input data")
    if domain=="graph_optimization":
        if set(c)!={"n","edges","weights"}:raise ValueError("graph fields")
        n=integer(c["n"],1,8)
        if type(c["weights"]) is not list or len(c["weights"])!=n:raise ValueError("weight vector")
        for x in c["weights"]:integer(x,1,16)
        edges=c["edges"]
        if type(edges) is not list or len(edges)>n*(n-1)//2:raise ValueError("graph edge bound")
        last=(-1,-1)
        for e in edges:
            if type(e) is not list or len(e)!=2:raise ValueError("edge arity")
            a=integer(e[0],0,n-1);b=integer(e[1],a+1,n-1)
            if (a,b)<=last:raise ValueError("edge order or duplicate")
            last=(a,b)
    elif domain in ("symbolic_proof","algorithm_benchmark"):
        if set(c)!={"rank"}:raise ValueError("rank fields")
        integer(c["rank"],0,127)
    elif domain=="simulation_statistics":
        if set(c)!={"seed","steps"}:raise ValueError("simulation fields")
        integer(c["seed"],0,96);integer(c["steps"],1,132)
    else:raise ValueError("unknown input contract")
    return c


def discover(domain,*,scale=4,parent=None):
    """Bounded type-directed backward enumeration, sharing equal sub-DAGs.

    Review and approval are separate. No inferred executable capabilities.
    """
    from itertools import product
    base=proposal(domain,scale=scale,parent=parent)
    target=tuple(base["output"]);source=tuple(base["input"])
    def expand(ty,ancestors):
        if ty==source:return [("input",)]
        if ty in ancestors or len(ancestors)>=MAX_NODES:return []
        out=[]
        for op,(ins,ot,_) in sorted(OPS.items()):
            if ot!=ty:continue
            children=[expand(t,ancestors+(ty,)) for t in ins]
            for args in product(*children):
                out.append((op,args))
                if len(out)>=16:return out
        return out
    plans=[]
    for tree in expand(target,()):
        nodes=[];seen={}
        def materialize(t):
            if t==("input",):return "input"
            if t in seen:return seen[t]
            op,args=t
            parents=[materialize(a) for a in args]
            id="n"+str(len(nodes));nodes.append(node(id,op,parents));seen[t]=id
            return id
        sink=materialize(tree)
        if not 2<=len(nodes)<=MAX_NODES:continue
        p={**base,"nodes":nodes,"sink":sink,
           "budget":{"unit":"reviewed_work_upper_bound_v1","per_partition":estimate(domain,nodes,base["termination"]["cases"])}}
        compiled,missing=compile_plan(p,[CAPABILITY])
        if not missing:plans.append(compiled["plan"])
    # The intentionally fallible greedy tactic is available for falsification,
    # but a fresh exact candidate is preferred when the type search finds one.
    return sorted(plans,key=lambda p:(sum(n["op"]=="greedy_set_v1" for n in p["nodes"]),digest(p)))
