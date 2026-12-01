"""R3/R4: sealed literature map, scoped retrieval and grounded opportunities.

Only operator attestations can classify external prior art. A lexical hit is
not semantic evidence; a search miss cannot establish novelty. No provider
or model is called from this module. All operations are bounded by catalog caps.
"""
from datetime import datetime,timezone
import json
from . import literature_corpus as c
from .store import canon

EVENT="literature_v1"
MAX_EVENTS=2048
MAX_SEARCHES=256
MAX_ASSERTIONS=256
MAX_OPPORTUNITIES=256
MAX_REVIEWS=256
MAX_SEQ=2**63-1
STATES=("unchecked","prior_art_found","possibly_novel","novelty_supported")
ENTITIES=("hypothesis","result","dataset","method","prior_work")
RELATIONS=("supports","contradicts","describes","uses","compares","replicates","overlaps")
DOMAINS={"symbolic_proof":"polynomial identity algebra induction proof",
         "algorithm_benchmark":"algorithm synthesis sorting benchmark verification",
         "simulation_statistics":"simulation sampling estimator statistics variance",
         "graph_optimization":"graph shortest paths optimization knapsack"}
KINDS=("source","assertion","search","opportunity","review","network_reserve","network_result")
MAX_EVENT_BYTES=512*1024

def equal(a,b):
    if canon(a)!=canon(b):raise ValueError("literature journal mismatch")

def now_day():return datetime.now(timezone.utc).date().isoformat()

def new_state():
    return {"sources":{},"latest":{},"aliases":{},"assertions":{},"searches":{},
            "opportunities":{},"reviews":{},"network":{}}

def documents(state):
    return [state["sources"][key]["document"] for key in state["latest"].values()]

def corpus_id(state):
    return c.digest({"latest":sorted(state["latest"].items()),"annotations":sorted(state["assertions"])})

def add_source(state,x,seq):
    c.exact(x,("document","origin"))
    doc=x["document"]
    c.exact(doc,("id","metadata","text","content_sha256"))
    equal(doc,c.source({**doc["metadata"],"text":doc["text"]}))
    origin=x["origin"]
    if origin!="local_operator" and not (type(origin) is dict and set(origin)=={"director_id"}):
        raise ValueError("invalid source authority")
    md=doc["metadata"];key=doc["id"];ids=[md["identifier"],*md["aliases"]]
    if key in state["sources"] or len(state["sources"])>=c.MAX_REVISIONS:
        raise ValueError("duplicate or full source revision catalog")
    matches={state["aliases"][i] for i in ids if i in state["aliases"]}
    if len(matches)>1:raise ValueError("ambiguous identity bridge")
    if matches:
        root=matches.pop();prior=state["latest"][root]
        if md["previous"]!=prior:raise ValueError("explicit latest predecessor required")
        old=state["sources"][prior]["document"]["metadata"]
        if md["retrieved"]<old["retrieved"]:raise ValueError("revision retrieval chronology")
        if not set([old["identifier"],*old["aliases"]]).issubset(ids):
            raise ValueError("revision cannot erase aliases")
        if md["edition"]==old["edition"] and md["status"]==old["status"]:
            raise ValueError("distinct edition or retraction required")
    else:
        if md["previous"] is not None or len(state["latest"])>=c.MAX_SOURCES:
            raise ValueError("unlinked revision or catalog full")
        root=md["identifier"]
    for i in ids:state["aliases"][i]=root
    state["sources"][key]={"seq":seq,"root":root,**x}
    state["latest"][root]=key

def imported(store,key,before=MAX_SEQ):
    from . import director
    from .director_corpus import normalized
    c.hexid(key)
    old=director.get(store,"source",key,before)
    equal(old,normalized(old["metadata"],old["text"]))
    m=old["metadata"]
    # I has retrieval date but no publication date; do not invent one.
    raw={"version":1,"identifier":"local:i-"+key,"aliases":[],"title":m["title"],
         "authors":[m["author"]],"published":None,"retrieved":m["retrieved"],
         "license":m["license"],"edition":m["version"],"kind":"full_text" if m["kind"]=="full_text" else "metadata",
         "status":"active","previous":None,"text":old["text"]}
    return {"document":c.source(raw),"origin":{"director_id":key}}

def live_doc(state,key):
    c.hexid(key)
    row=state["sources"].get(key)
    if row is None or state["latest"][row["root"]]!=key or row["document"]["metadata"]["status"]!="active":
        raise ValueError("source revision is not currently active")
    return row["document"]

def entity(x):
    c.exact(x,("type","id"))
    if type(x["type"]) is not str or x["type"] not in ENTITIES:raise ValueError("unknown entity type")
    c.text(x["id"],200)
    return x

def assertion_data(state,raw):
    c.exact(raw,("subject","relation","object","citation"))
    subject=entity(raw["subject"]);obj=entity(raw["object"])
    if raw["relation"] not in RELATIONS or subject==obj:raise ValueError("invalid typed relation")
    citation=raw["citation"];doc=live_doc(state,citation["source_id"])
    if not c.check_citation(doc,citation) or doc["metadata"]["kind"]=="metadata":
        raise ValueError("assertion needs exact abstract or full text citation")
    if subject["type"]!="prior_work" or subject["id"]!=doc["id"]:
        raise ValueError("assertion subject must bind cited prior work")
    return {"id":c.digest(raw),"assertion":raw,"authority":"operator_annotation",
            "semantic_validation":False}

def search_data(state,q,policy,limit,day):
    q=c.query(q);c.iso(day)
    hits=c.retrieve(q,documents(state),policy=policy,limit=limit)
    return {"query":q,"policy":policy,"limit":limit,"date":day,"corpus_sha256":corpus_id(state),
            "scope":{"kind":"local_licensed_corpus","active_sources":sum(d["metadata"]["status"]=="active" for d in documents(state)),
                     "external_coverage":False},
            "hits":hits,"semantic_validation":False}

def experimental_source(store,seq,before=MAX_SEQ):
    c.integer(seq,1,before-1)
    from . import lab_evolution as q
    x=q.source(store,seq)
    if x is not None:
        row=store.db.execute("SELECT type,data_json FROM events WHERE seq=?",(seq,)).fetchone()
        payload=json.loads(row["data_json"])
        state=(payload["research"]["state"] if row["type"]=="math_record_v1" else
               payload["project"]["state"] if row["type"]=="synthesis_record_v1" else payload["record"]["state"])
        if row["type"]=="math_record_v1":
            r=payload["research"]
            contract={"statement":r["statement"],"statement_id":r["statement_id"],"scope":r["scope"],
                      "obligation":r["obligation"],"certificate_sha256":r["certificate_sha256"],
                      "witness":r["observations"]["witness"]}
        elif row["type"]=="synthesis_record_v1":
            r=payload["project"]
            contract={k:r[k] for k in ("domain","rank","selected","budget","freeze","scope","checks","baseline_j")}
        else:
            r=payload["record"]
            contract={k:r[k] for k in ("abi","task","oracle_sha256","scope")}
        return {**x,"correctness":state,"kind":row["type"],"contract":contract,"payload_sha256":c.digest(payload)}
    row=store.db.execute("SELECT type,data_json,hash FROM events WHERE seq=?",(seq,)).fetchone()
    if row is None or row["type"]!=q.EVENT:raise ValueError("checked experimental source required")
    e=json.loads(row["data_json"])
    if e["action"]!="result" or e["data"]["state"]!="verified":raise ValueError("checked Q result required")
    items,_=q.history(store)
    it=items.get(e["data"]["digest"])
    if it is None or not any(r["result_seq"]==seq and r["state"]=="verified" for r in it["runs"]):
        raise ValueError("detached Q result")
    plan=it["plan"]
    contract={k:plan[k] for k in ("domain","input","output","objective","candidate","data","oracle","termination","budget")}
    contract.update(plan_sha256=it["digest"],run=e["data"]["run"],checked_cases=e["data"]["checked_cases"])
    return {"seq":seq,"sha256":row["hash"],"domain":plan["domain"],"correctness":"verified","kind":q.EVENT,
            "contract":contract,"payload_sha256":c.digest(e)}

def followup_plan(src,action,citations,conflicts):
    """Reviewed declarative protocols, not executable paths or authority."""
    domain=src["domain"];kind=src["kind"]
    if kind=="hardware_run_v1":
        baseline="independent direct-product exact modular block oracle on the original task"
        independent="repeat the identical block-count task on portable CPU and compare each block"
        budget={"task_count":1,"new_backend_authority":False}
        objective="replicate exact modular count before considering statistical transfer"
    elif domain=="symbolic_proof":
        baseline="independent exact evaluator and the applicable certificate checker"
        independent=("replay the exact counterexample and test smaller assignments under the original assumptions"
                     if src["correctness"]=="refuted" else
                     "recheck the exact statement, premises and proof; test disjoint finite assignments without promoting survival to proof")
        budget={"assignment_limit":64,"proof_attempt_limit":3}
        objective="separate exact refutation, finite evidence and checked theorem status"
    elif domain=="algorithm_benchmark":
        baseline="reviewed fixed algorithm and independent reference on identical inputs"
        independent="freeze candidate before two disjoint holdout and replication batches; report cost units separately"
        budget={"candidate_limit":12,"holdout_cases":8,"replication_cases":8}
        objective="test correctness and matched-budget work without unsupported speed claims"
    elif domain=="simulation_statistics":
        baseline="exact finite distribution or independently implemented recurrence on identical parameters"
        independent="use disjoint deterministic seeds, matched sample size and report finite uncertainty"
        budget={"replications":2,"sample_limit":256}
        objective="identify sampling bias and discrepancy without empirical generalization"
    else:
        baseline="exhaustive small graph optimization including canonical tie-breaking"
        independent="test disconnected, empty-edge and complete graphs with independently enumerated optima"
        budget={"max_vertices":8,"case_limit":8}
        objective="compare feasible and optimal objective values on small finite graphs"
    return {"version":1,"action":action,"objective":objective,"baseline":baseline,
            "independent_test":independent,"budget":budget,
            "source_payload_sha256":src["payload_sha256"],"source_contract_sha256":c.digest(src["contract"]),
            "literature_sources":[x["source_id"] for x in citations],
            "precondition":"operator review of conflicting source claims before choosing assumptions" if conflicts else "operator review of source relevance and original scope",
            "acceptance":"independent verifier; report counterexamples, unknowns and negative outcomes; no automatic novelty or execution approval",
            "authority":"inert_proposal_only"}

def opportunity_data(store,state,seq,search_seq,before=MAX_SEQ):
    src=experimental_source(store,seq,before)
    c.integer(search_seq,1,before-1)
    search=state["searches"].get(search_seq)
    if search is None or search["query"]!=DOMAINS[src["domain"]] or search["corpus_sha256"]!=corpus_id(state):
        raise ValueError("current evidence-bound domain search required")
    citations=[]
    for hit in search["hits"]:
        doc=live_doc(state,hit["source_id"])
        if doc["metadata"]["kind"]=="metadata":continue
        citation=c.best_citation(search["query"],doc)
        if citation is not None:citations.append(citation)
        if len(citations)>=c.MAX_CITATIONS:break
    if not citations:raise ValueError("no licensed textual evidence for follow-up")
    cited={x["source_id"] for x in citations}
    annotations=[x for x in state["assertions"].values() if x["assertion"]["citation"]["source_id"] in cited]
    conflicts=[]
    for i,a in enumerate(annotations):
        for b in annotations[i+1:]:
            av=a["assertion"];bv=b["assertion"]
            if av["object"]==bv["object"] and {av["relation"],bv["relation"]}=={"supports","contradicts"}:
                conflicts.append(sorted([a["id"],b["id"]]))
                if len(conflicts)==16:break
        if len(conflicts)==16:break
    action="reconcile_conflicting_findings" if conflicts else {
        "symbolic_proof":"independent_proof_or_counterexample",
        "algorithm_benchmark":"matched_baseline_replication",
        "simulation_statistics":"independent_sampling_and_uncertainty",
        "graph_optimization":"exhaustive_small_graph_baseline"}[src["domain"]]
    return {"source":src,"search_seq":search_seq,"corpus_sha256":corpus_id(state),
            "citations":citations,"annotation_ids":sorted(a["id"] for a in annotations),
            "conflicts":sorted(conflicts),"action":action,"followup_plan":followup_plan(src,action,citations,conflicts),
            "assumptions":["Original computational result retains its exact recorded scope.",
                           "Lexical relevance and operator annotations are not expert validation.",
                           "Replicate against an independent baseline under the original assumptions."],
            "relations":[{"subject":{"type":"result","id":str(seq)},"relation":"compares",
                          "object":{"type":"prior_work","id":x["source_id"]}} for x in citations],
            "novelty":"unchecked","authority":"inert_proposal_only","semantic_validation":False}

def review_data(state,op_seq,raw):
    c.exact(raw,("state","reviewer","date","search_scope","assessment","citations"))
    op=state["opportunities"].get(op_seq)
    if op is None or op["corpus_sha256"]!=corpus_id(state):raise ValueError("stale or absent opportunity")
    status=raw["state"]
    if status not in STATES[1:]:raise ValueError("invalid operator novelty assessment")
    c.text(raw["reviewer"],200);c.iso(raw["date"]);c.text(raw["assessment"],2000)
    scope=raw["search_scope"];c.exact(scope,("databases","queries","date_start","date_end","limitations"))
    for name in ("databases","queries"):
        xs=scope[name]
        if type(xs) is not list or not 1<=len(xs)<=8:raise ValueError("documented search scope required")
        for x in xs:c.text(x,300)
    c.iso(scope["date_start"]);c.iso(scope["date_end"])
    if not scope["date_start"]<=scope["date_end"]<=raw["date"]:raise ValueError("invalid search period")
    c.text(scope["limitations"],1000)
    cs=raw["citations"]
    if type(cs) is not list or not 1<=len(cs)<=c.MAX_CITATIONS:raise ValueError("review requires source evidence")
    seen=set()
    opportunity_sources={cit["source_id"] for cit in op["citations"]}
    for cit in cs:
        doc=live_doc(state,cit["source_id"])
        if doc["metadata"]["kind"]=="metadata" or not c.check_citation(doc,cit):raise ValueError("invalid review citation")
        seen.add(doc["id"])
    if not seen.intersection(opportunity_sources):raise ValueError("review must cite at least one opportunity source")
    if status=="novelty_supported":
        if len(set(scope["databases"]))<2 or len(set(scope["queries"]))<2 or len(seen.intersection(opportunity_sources))<2:
            raise ValueError("supported novelty requires multiple reviewed sources and documented searches")
        if op["conflicts"]:raise ValueError("resolve contradictory findings before novelty support")
    return {"opportunity_seq":op_seq,"review":raw,"authority":"local_operator_attestation",
            "corpus_sha256":corpus_id(state),"independent_expert_validation":False,
            "scope":"operator assessment only; not an engine-certified scientific novelty claim"}

def history(store,before=MAX_SEQ):
    state=new_state()
    for n,row in enumerate(store.db.execute("SELECT seq,data_json FROM events WHERE type=? AND seq<? ORDER BY seq",(EVENT,before)),1):
        if n>MAX_EVENTS:raise ValueError("literature event cap")
        seq=row["seq"];e=json.loads(row["data_json"])
        c.exact(e,("version","kind","data"));c.integer(e["version"],1,1)
        if e["kind"] not in KINDS or len(row["data_json"].encode("utf-8"))>MAX_EVENT_BYTES:raise ValueError("invalid literature event")
        apply(store,state,e["kind"],e["data"],seq)
    return state

def apply(store,state,kind,x,seq):
    if kind=="source":
        if type(x.get("origin")) is dict:equal(x,imported(store,x["origin"]["director_id"],seq))
        add_source(state,x,seq)
    elif kind=="assertion":
        equal(x,assertion_data(state,x["assertion"]))
        if x["id"] in state["assertions"] or len(state["assertions"])>=MAX_ASSERTIONS:raise ValueError("assertion cap or duplicate")
        state["assertions"][x["id"]]=x
    elif kind=="search":
        equal(x,search_data(state,x["query"],x["policy"],x["limit"],x["date"]))
        if len(state["searches"])>=MAX_SEARCHES:raise ValueError("search cap")
        state["searches"][seq]=x
    elif kind=="opportunity":
        equal(x,opportunity_data(store,state,x["source"]["seq"],x["search_seq"],seq))
        if len(state["opportunities"])>=MAX_OPPORTUNITIES:raise ValueError("opportunity cap")
        if any(o["source"]["seq"]==x["source"]["seq"] and o["corpus_sha256"]==x["corpus_sha256"] for o in state["opportunities"].values()):
            raise ValueError("duplicate opportunity")
        state["opportunities"][seq]=x
    elif kind=="review":
        equal(x,review_data(state,x["opportunity_seq"],x["review"]))
        if len(state["reviews"])>=MAX_REVIEWS:raise ValueError("review cap")
        state["reviews"][seq]=x
    else:
        from .literature_network import replay_event
        replay_event(store,state,kind,x,seq)

def event(store,kind,x):
    if kind not in KINDS:raise ValueError("unknown literature event")
    payload={"version":1,"kind":kind,"data":x}
    if len(canon(payload).encode("utf-8"))>MAX_EVENT_BYTES:raise ValueError("event size cap")
    with store.atomic():
        state=history(store);seq=store.db.execute("SELECT seq FROM integrity_head WHERE id=1").fetchone()[0]+1
        if store.db.execute("SELECT COUNT(*) FROM events WHERE type=?",(EVENT,)).fetchone()[0]>=MAX_EVENTS:raise ValueError("event cap")
        apply(store,state,kind,x,seq)
        store.event(store.latest_tick()+1,EVENT,payload)
        return seq

def ingest(store,raw):
    x={"document":c.source(raw),"origin":"local_operator"}
    seq=event(store,"source",x)
    return {"seq":seq,"id":x["document"]["id"]}

def import_source(store,key):
    x=imported(store,key)
    return {"seq":event(store,"source",x),"id":x["document"]["id"]}

def annotate(store,raw):
    with store.atomic():
        x=assertion_data(history(store),raw)
        return {"seq":event(store,"assertion",x),**x}

def search(store,q,policy="lexical_v1",limit=8):
    with store.atomic():
        x=search_data(history(store),q,policy,limit,now_day())
        return {"seq":event(store,"search",x),**x}

def propose(store,seq):
    with store.atomic():
        state=history(store);src=experimental_source(store,seq)
        # Search and proposal commit together; failed evidence produces no orphan search.
        s=search(store,DOMAINS[src["domain"]])
        x=opportunity_data(store,history(store),seq,s["seq"])
        return {"seq":event(store,"opportunity",x),**x}

def assess(store,seq,raw):
    with store.atomic():
        x=review_data(history(store),seq,raw)
        return {"seq":event(store,"review",x),**x}

def catalog(store,kind,after=0,limit=20):
    c.integer(after,0,MAX_SEQ);c.integer(limit,1,50)
    state=history(store)
    if kind not in ("sources","assertions","searches","opportunities","reviews","network"):raise ValueError("unknown catalog")
    if kind=="sources":
        rows=[{**x,"active":state["latest"][x["root"]]==key and x["document"]["metadata"]["status"]=="active"} for key,x in state["sources"].items()]
    elif kind=="assertions":
        rows=[{"seq":r["seq"],**json.loads(r["data_json"])["data"]} for r in store.db.execute(
            "SELECT seq,data_json FROM events WHERE type=? AND json_extract(data_json,'$.kind')='assertion' ORDER BY seq",(EVENT,))]
    elif kind=="opportunities":
        rows=[]
        for seq,x in state[kind].items():
            current=x["corpus_sha256"]==corpus_id(state)
            reviews=[r for r in state["reviews"].values() if r["opportunity_seq"]==seq]
            rows.append({"seq":seq,**x,"current":current,"novelty":reviews[-1]["review"]["state"] if current and reviews else "unchecked",
                         "novelty_authority":"operator_attestation" if current and reviews else "none"})
    else:rows=[{"seq":seq,**x} for seq,x in state[kind].items()]
    rows=sorted((x for x in rows if x["seq"]>after),key=lambda x:x["seq"])[:limit]
    return {"version":1,"rows":rows,"next_after":rows[-1]["seq"] if rows else after}

def audit(store):
    try:
        state=history(store)
        n=sum(len(v) for v in state.values())
        return True,"literature unused" if not n else f"{len(state['sources'])} source revisions, {len(state['opportunities'])} grounded opportunities"
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,RecursionError) as exc:
        return False,"literature audit: "+str(exc)[:160]

def step(engine):
    """Bounded, offline, one opportunity per verified source/corpus revision."""
    if not engine.cfg.literature_research:return None
    from .hardware import available_memory
    from .portfolio import control
    import shutil
    memory=available_memory()
    if (control(engine.cfg.home)["paused"] or shutil.disk_usage(engine.cfg.home).free<engine.cfg.min_free_bytes+2*1024**2
        or (memory is not None and memory<64*1024**2)):return None
    store=engine.store;state=history(store)
    if not state["latest"] or len(state["opportunities"])>=MAX_OPPORTUNITIES or len(state["searches"])>=MAX_SEARCHES:return None
    seen={o["source"]["seq"] for o in state["opportunities"].values() if o["corpus_sha256"]==corpus_id(state)}
    rows=[]
    if engine.cfg.integrated_research:
        rows.extend(store.db.execute("SELECT seq FROM events WHERE type='lab_evolution_v1' AND json_extract(data_json,'$.action')='result' AND json_extract(data_json,'$.data.state')='verified' ORDER BY seq DESC LIMIT 64"))
    rows.extend(store.db.execute("SELECT seq FROM events WHERE type IN ('math_record_v1','synthesis_record_v1','hardware_run_v1','lab_evolution_v1') ORDER BY seq DESC LIMIT 64"))
    for row in rows:
        if row["seq"] in seen:continue
        try:src=experimental_source(store,row["seq"])
        except (ValueError,KeyError):continue
        hits=c.retrieve(DOMAINS[src["domain"]],documents(state))
        if not any(live_doc(state,h["source_id"])["metadata"]["kind"]!="metadata" for h in hits):continue
        try:propose(store,row["seq"])
        except ValueError:continue
        return "literature opportunity: evidence-linked, unapproved"
    return None
