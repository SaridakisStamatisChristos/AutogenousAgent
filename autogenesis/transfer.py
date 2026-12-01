"""T2: source-bound N -> exact finite P obligations -> Q laboratory -> R reuse.

Version 2 plans are a closed extension of Q's original lifecycle, not new
execution authority. They freeze the actual selected typed program, bind the
N event digest, and evaluate fresh metamorphic test batches using independent
domain references. The P certificate concerns ONLY the three finite observed
relations, never correctness of an arbitrary program on all inputs.
"""
from collections import Counter
import json
from random import Random
from itertools import combinations
from . import lab_evolution_dsl as d, synthesis_ir as ir
from . import synthesis_search as ss, synthesis_verify as sv
from . import math_statements as m, math_search as ms, math_proof as mp

EVENT = "research_transfer_v1"
MAX_TRANSFERS = 32
RELATIONS = {"sort": "reversal_and_sum_preservation", "range": "adjacent_interval_additivity",
             "graph": "undirected_distance_symmetry", "knapsack": "capacity_monotonicity"}
INPUT = ["metamorphic_input_batch", "finite_cases"]
MIDDLE = ["typed_program_observations", "exact_values"]
OUTPUT = ["metamorphic_certificate", "checked_finite_evidence"]
ORACLE = "independent_metamorphic_v1"


def registry_digest():
    return d.digest({"version": 2, "relations": RELATIONS, "oracle": ORACLE,
                     "operators": ["frozen_program_v1", "metamorphic_certificate_v1"],
                     "case_count": 3, "max_transfers": MAX_TRANSFERS,
                     "cost_unit": "reviewed_work_upper_bound_v1"})


def proposal(source, program, scale, parent=None):
    if type(source) is not dict or set(source) != {"seq", "sha256", "node", "domain", "rank", "selected", "freeze"}:
        raise ValueError("invalid transfer source")
    for k in ("seq", "node"):d.integer(source[k], 1, 2**63-1)
    d.integer(source["rank"], 0, 2**63-3)
    for k in ("sha256", "selected", "freeze"):d.sha(source[k])
    if source["domain"] not in RELATIONS or type(program) is not dict or program.get("domain") != source["domain"]:
        raise ValueError("source/program domain mismatch")
    ir.validate(program)
    if ir.digest(program) != source["selected"]:
        raise ValueError("program not the frozen selected candidate")
    d.integer(scale, 2, 8)
    if parent is not None:d.sha(parent)
    return {"version": 2, "domain": "algorithm_benchmark", "input": INPUT[:], "output": OUTPUT[:],
            "objective": "validate_metamorphic_relation", "candidate": "frozen_typed_program",
            "data": {"kind": "synthesis_transfer_v1", "source": source, "program": program,
                     "scale": scale, "external": False},
            "nodes": [{"id": "observations", "op": "frozen_program_v1", "version": 1,
                       "inputs": ["input"], "ports": [INPUT[:]], "output": MIDDLE[:]},
                      {"id": "result", "op": "metamorphic_certificate_v1", "version": 1,
                       "inputs": ["observations"], "ports": [MIDDLE[:]], "output": OUTPUT[:]}],
            "sink": "result", "oracle": ORACLE, "verifier": "strict_independent_v1",
            "termination": {"cases": 1, "timeout_seconds": 30},
            "budget": {"unit": "reviewed_work_upper_bound_v1", "per_partition": 50000000},
            "capabilities": [d.CAPABILITY], "parent": parent}


def normalize(plan):
    if type(plan) is not dict or type(plan.get("version")) is not int or plan["version"] != 2 or len(d.canonical(plan)) > 12000:
        raise ValueError("invalid transfer plan version/size")
    data = plan.get("data")
    if type(data) is not dict or set(data) != {"kind", "source", "program", "scale", "external"}:
        raise ValueError("invalid transfer plan data")
    expected = proposal(data["source"], data["program"], data["scale"], plan.get("parent"))
    if not d.same(plan, expected):
        raise ValueError("transfer contract mismatch")
    return expected


def compile_plan(plan, capabilities):
    p = normalize(plan)
    if d.CAPABILITY not in capabilities:return None, ["capability:" + d.CAPABILITY]
    return {"version": 2, "plan": p, "sha256": d.digest(p), "registry": registry_digest(),
            "capabilities": [d.CAPABILITY]}, []


def source_plan(store, seq, scale, parent=None):
    d.integer(seq, 1, 2**63-1)
    row = store.db.execute("SELECT type,data_json,hash FROM events WHERE seq=?", (seq,)).fetchone()
    if row is None or row["type"] != "synthesis_record_v1":raise ValueError("N record required")
    x = json.loads(row["data_json"]);pr = x["project"]
    winner = ss.selected_row(pr)
    if pr["state"] != "verified" or winner is None:
        raise ValueError("independently checked N program required")
    src = {"seq": seq, "sha256": row["hash"], "node": x["node"], "domain": pr["domain"],
           "rank": pr["rank"], "selected": winner["id"], "freeze": pr["freeze"]}
    return proposal(src, winner["program"], scale, parent)


def fixtures(plan, run, partition):
    p = normalize(plan)
    d.integer(run, 0, d.MAX_RUNS-1)
    if partition not in ("discovery", "hidden", "review"):raise ValueError("invalid transfer partition")
    domain = p["data"]["source"]["domain"];scale = p["data"]["scale"]
    band = ("discovery", "hidden", "review").index(partition)
    rng = Random(int(d.digest({"plan": d.digest(p), "run": run, "partition": partition}), 16))
    cases = []
    for j in range(3):
        tag = run*9+band*3+j
        if domain in ("sort", "range"):
            n = min(16, 3+scale+run+j)
            arr = [rng.randrange(-40, 41) for _ in range(n-1)] + [100+tag]
            if domain == "sort":case = [arr]
            else:case = [sorted(arr), -40+tag%9, 100+tag]
        elif domain == "graph":
            n = min(9, max(7, scale+run+j))
            edges = list(combinations(range(n), 2))
            g = [[0]*n for _ in range(n)]
            for k, (a,b) in enumerate(edges):
                # Unique actual edge masks across run/partition; graph size
                # exceeds all N v1 training/validation/holdout fixtures.
                edge = ((tag >> k) & 1) if k < 7 else rng.randrange(2)
                g[a][b] = g[b][a] = edge
            case = [g, 0, n-1]
        else:
            # Keep subset enumeration inside the original N interpreter fuel.
            n = min(6, max(4, scale+run+j))
            case = [[rng.randrange(8, 15) for _ in range(n)],
                    [100+tag]+[rng.randrange(12, 35) for _ in range(n-1)],
                    8+n*3+j]
        ir.case_values(domain, case)
        cases.append(case)
    return [{"version": 1, "domain": domain, "cases": cases}]


def variants(domain, base):
    ir.case_values(domain, base)
    if domain == "sort":return [base, [list(reversed(base[0]))]]
    if domain == "range":
        a,lo,hi = base;mid = (lo+hi)//2
        if mid >= hi:raise ValueError("range must split into nonempty intervals")
        return [base, [a,lo,mid], [a,mid+1,hi]]
    if domain == "graph":
        g,s,t = base
        if any(g[i][j] != g[j][i] for i in range(len(g)) for j in range(len(g))):raise ValueError("undirected graph required")
        return [base, [g,t,s]]
    if domain == "knapsack":
        w,v,c = base
        if c >= 1024:raise ValueError("capacity bound")
        return [base, [w,v,c+1]]
    raise ValueError("unregistered relation")


def case_inputs(plan, case):
    domain = plan["data"]["source"]["domain"]
    if (type(case) is not dict or set(case) != {"version", "domain", "cases"}
            or type(case["version"]) is not int or case["version"] != 1
            or case["domain"] != domain or type(case["cases"]) is not list or len(case["cases"]) != 3):
        raise ValueError("invalid finite relation batch")
    if len({ir.canonical(x) for x in case["cases"]}) != 3:raise ValueError("duplicate batch inputs")
    return [variants(domain, x) for x in case["cases"]]


def score(domain, base, values):
    if domain == "sort":
        a,b = values
        return abs(len(a)-len(b)) + sum(abs(x-y) for x,y in zip(a,b)) + abs(sum(a)-sum(base[0]))
    if domain == "range":return values[0]-values[1]-values[2]
    if domain == "graph":return values[0]-values[1]
    return values[1]-values[0]


def statement(domain, scores):
    # Newton interpolation of the exact three observed differences. The
    # finite domain is the explicit case index, NOT the input domain of IR.
    if len(scores) != 3 or any(type(x) is not int for x in scores):raise ValueError("three exact observations required")
    x = m.V()
    add=lambda a,b:m.B("add",a,b)
    mul=lambda a,b:m.B("mul",a,b)
    p = add(add(m.C(scores[0]),mul(m.C(scores[1]-scores[0]),x)),
            mul(m.C(scores[2]-2*scores[1]+scores[0],2),mul(x,m.B("sub",x,m.C(1)))))
    goal = m.B("le",m.C(0),p) if domain == "knapsack" else m.B("eq",p,m.C(0))
    return m.statement([{"kind":"finite_int","lo":0,"hi":2}],goal)


def execute(plan, case):
    p = normalize(plan);domain = p["data"]["source"]["domain"];program = p["data"]["program"]
    rows = []
    for inputs in case_inputs(p, case):
        results = [ir.evaluate(program, x) for x in inputs]
        rows.append({"inputs": inputs, "values": [r[0] for r in results], "costs": [r[1] for r in results]})
    scores = [score(domain, r["inputs"][0], r["values"]) for r in rows]
    proof = ms.research(statement(domain,scores), limit=3)
    output = {"relation": RELATIONS[domain], "rows": rows, "scores": scores, "research": proof,
              "scope": "finite observed transformed inputs only; no universal program or novelty claim"}
    return {"output": output, "trace": [{"id":"observations","sha256":d.digest(rows)},
                                        {"id":"result","sha256":d.digest(output)}]}


def check(plan, case, observation):
    try:
        p = normalize(plan);domain = p["data"]["source"]["domain"];program = p["data"]["program"]
        if type(observation) is not dict or set(observation) != {"output", "trace"}:return False
        out = observation["output"]
        if (type(out) is not dict or set(out) != {"relation","rows","scores","research","scope"}
                or out["relation"] != RELATIONS[domain]
                or out["scope"] != "finite observed transformed inputs only; no universal program or novelty claim"):return False
        expected_inputs = case_inputs(p,case)
        if type(out["rows"]) is not list or len(out["rows"]) != len(expected_inputs):return False
        reference_scores = []
        for inputs,row in zip(expected_inputs,out["rows"]):
            if type(row) is not dict or set(row) != {"inputs","values","costs"} or not d.same(inputs,row["inputs"]):return False
            refs = [sv.reference(domain,x) for x in inputs]
            if not d.same(refs,row["values"]):return False
            # Reproduce cost and binding to the frozen candidate separately
            # from the independent semantic reference (BFS/DP/etc).
            actual = [ir.evaluate(program,x) for x in inputs]
            if not d.same([r[0] for r in actual],refs) or not d.same([r[1] for r in actual],row["costs"]):return False
            reference_scores.append(score(domain,inputs[0],refs))
        if not d.same(out["scores"],reference_scores):return False
        st = statement(domain,reference_scores)
        if any(m.evaluate(st,[i],reference=True) != "true" for i in range(3)):return False
        proof = out["research"]
        if (proof["state"] != "finite_verified" or not ms.verify_record(proof,expected_statement=st,
                expected_policy="adaptive_v1",expected_limit=3) or not mp.check(st,proof["certificate"])):return False
        return d.same(observation["trace"],[{"id":"observations","sha256":d.digest(out["rows"])},
                                            {"id":"result","sha256":d.digest(out)}])
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,RecursionError):return False


def review(plan, capabilities):
    p,missing = compile_plan(plan,capabilities)
    if missing:return {"state":"missing","reason":"unreviewed capability","missing":missing,"fixtures":0,"mutations":0,"witness":None}
    import copy
    case = fixtures(plan,0,"review")[0]
    try:obs = execute(plan,case)
    except (ValueError,ArithmeticError):
        return {"state":"rejected","reason":"finite transfer evaluation unavailable","missing":[],"fixtures":1,"mutations":0,"witness":case}
    if not check(plan,case,obs):
        return {"state":"rejected","reason":"independent transfer oracle mismatch","missing":[],"fixtures":1,"mutations":0,"witness":case}
    bad = copy.deepcopy(obs);bad["output"]["scores"][0] += 1
    bad["trace"][-1]["sha256"] = d.digest(bad["output"])
    if check(plan,case,bad):
        return {"state":"rejected","reason":"mutated certificate binding accepted","missing":[],"fixtures":1,"mutations":1,"witness":case}
    return {"state":"reviewed","reason":"independent fixtures and mutations passed","missing":[],"fixtures":1,"mutations":1,"witness":None}


def observation(plan):
    case = fixtures(plan,0,"review")[0]
    try:
        obs = execute(plan,case)
        state = "verified" if check(plan,case,obs) else "refuted"
    except (ValueError,ArithmeticError):
        obs = None;state = "unknown"
    return {"version":1,"plan":plan,"digest":d.digest(plan),"source":plan["data"]["source"],
            "case":case,"observation":obs,"state":state}


def require_binding(store, plan, origin, src):
    if origin != "procedural" or src is None or src["seq"] != plan["data"]["source"]["seq"]:
        raise ValueError("transfer requires a procedural N source")
    p = normalize(plan)
    if not d.same(p,source_plan(store,src["seq"],p["data"]["scale"],p["parent"])):
        raise ValueError("transfer source/program binding mismatch")
    rows = store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.digest')=? LIMIT 2",
                            (EVENT,d.digest(p))).fetchall()
    if len(rows) != 1:raise ValueError("missing or duplicate transfer discovery evidence")
    x = json.loads(rows[0][0])
    if x["state"] != "verified" or not d.same(x["plan"],p):raise ValueError("transfer lacks checked discovery evidence")


def propose_running(engine):
    from . import lab_evolution as q
    store = engine.store
    with store.atomic():
        items,pending = q.history(store)
        if pending or len(items)>=d.MAX_PROPOSALS or any(x["phase"] in q.OPEN for x in items.values()):return None
        old = [json.loads(row[0]) for row in store.db.execute("SELECT data_json FROM events WHERE type=? ORDER BY seq",(EVENT,))]
        if len(old)>=MAX_TRANSFERS:return None
        seen = {x["source"]["seq"] for x in old}
        domains = Counter(x["source"]["domain"] for x in old)
        candidates = []
        for domain in RELATIONS:
            for row in store.db.execute("SELECT seq FROM events WHERE type='synthesis_record_v1' AND json_extract(data_json,'$.domain')=? AND json_extract(data_json,'$.project.state')='verified' ORDER BY seq DESC LIMIT 32",(domain,)):
                if row["seq"] not in seen:
                    candidates.append((domains[domain],list(RELATIONS).index(domain),row["seq"],domain));break
        if not candidates:return None
        _,__,seq,domain = min(candidates)
        parents=[it["digest"] for it in items.values() if it["plan"]["version"]==2 and it["plan"]["data"]["source"]["domain"]==domain]
        p = source_plan(store,seq,min(8,3+domains[domain]),parents[-1] if parents else None)
        x = observation(p)
        store.event(store.latest_tick()+1,EVENT,x)
        if x["state"] != "verified":return "transfer discovery: "+x["state"]
        key = q.submit(store,p,origin="procedural",src=q.source(store,seq))
        return "laboratory proposal: "+key


def audit(store):
    try:
        seen=set();count=0
        for row in store.db.execute("SELECT seq,data_json FROM events WHERE type=? ORDER BY seq",(EVENT,)):
            x=d.load(row["data_json"]);p=normalize(x["plan"]);seq=x["source"]["seq"]
            count+=1
            if count>MAX_TRANSFERS or seq in seen or seq>=row["seq"]:raise ValueError("transfer bound or causal ordering")
            seen.add(seq)
            if not d.same(p,source_plan(store,seq,p["data"]["scale"],p["parent"])) or not d.same(x,observation(p)):
                raise ValueError("transfer independent replay mismatch")
            proposals=store.db.execute("SELECT seq FROM events WHERE type='lab_evolution_v1' AND json_extract(data_json,'$.action')='proposal' AND json_extract(data_json,'$.data.digest')=? LIMIT 2",(x["digest"],)).fetchall()
            if len(proposals)!=(1 if x["state"]=="verified" else 0) or (proposals and proposals[0]["seq"]<=row["seq"]):
                raise ValueError("transfer proposal linkage")
        return True,"transfer unused" if not count else f"{count} checked source-bound transfer discoveries"
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,RecursionError) as exc:
        return False,"transfer audit: "+str(exc)[:160]
