"""Q2–Q4: immutable evidence journal and operator-owned lifecycle.

The engine can propose/review and execute only an already scoped approval.
Approval, activation, revocation, disable and retirement require the separate
local operator surface. A dispatched run is charged even if interrupted.
"""
from datetime import datetime,timezone
import json
import shutil
from . import lab_evolution_dsl as d,lab_evolution_verify as v,lab_evolution_worker as w

EVENT="lab_evolution_v1"
MAX_EVENTS=d.MAX_PROPOSALS*(d.MAX_RUNS*2+10)
TERMINAL=("rejected","missing","revoked","quarantined","disabled","retired","exhausted")
RETIRABLE=("submitted","reviewed","rejected","missing","revoked","quarantined","disabled")
OPEN=("submitted","reviewed","approved","canary_pending","active")
FAILURES=("worker-nonzero","worker-timeout","worker-unavailable","worker-output-invalid","environment-changed")
ACTIONS=("proposal","review","approve","revoke","dispatch","result","interrupt","activate","disable","retire")

def equal(a,b):
    if not d.same(a,b):raise ValueError("Q journal contract mismatch")

def _row(store,seq):
    return store.db.execute("SELECT seq,type,data_json,hash FROM events WHERE seq=?",(seq,)).fetchone()

def _source_domain(row):
    x=json.loads(row["data_json"]);kind=row["type"]
    if kind=="math_record_v1" and x["research"]["state"] in ("proved","finite_verified","refuted"):return "symbolic_proof"
    if kind=="synthesis_record_v1" and x["project"]["state"]=="verified":return "algorithm_benchmark"
    if kind=="hardware_run_v1" and x["record"]["state"]=="verified":return "simulation_statistics"
    return None

def source(store,seq):
    row=_row(store,seq)
    if row is None:return None
    domain=_source_domain(row)
    if domain is None:return None
    return {"seq":seq,"sha256":row["hash"],"domain":domain}

def source_for(store,domain,before):
    kind={"symbolic_proof":"math_record_v1","algorithm_benchmark":"synthesis_record_v1",
          "simulation_statistics":"hardware_run_v1"}.get(domain)
    if kind is None:return None
    # Bound discovery cost independently of total history.
    for r in store.db.execute("SELECT seq,type,data_json,hash FROM events WHERE type=? AND seq<? ORDER BY seq DESC LIMIT 32",(kind,before)):
        if _source_domain(r)==domain:return {"seq":r["seq"],"sha256":r["hash"],"domain":domain}
    return None

def proposal_data(store,plan,origin,src=None):
    p=d.normalize(plan)
    if origin not in ("operator","procedural"):raise ValueError("invalid Q origin")
    if src is not None:
        if type(src) is not dict or set(src)!={"seq","sha256","domain"}:raise ValueError("invalid source")
        d.integer(src["seq"],1,2**63-1)
        if not d.same(src,source(store,src["seq"])) or src["domain"]!=p["domain"]:raise ValueError("source mismatch")
    if origin=="operator" and src is not None:raise ValueError("operator submission cannot claim automatic transfer")
    if p["version"]==2:
        from .transfer import require_binding
        require_binding(store,p,origin,src)
    return {"digest":d.digest(p),"plan":p,"origin":origin,"source":src}

def review_data(item,caps):
    if type(caps) is not list or caps not in ([],[d.CAPABILITY]):raise ValueError("invalid reviewed capabilities")
    return {"digest":item["digest"],"capabilities":caps,"report":v.review(item["plan"],caps)}

def approval_data(item,runs,env):
    d.integer(runs,2,d.MAX_RUNS);w.validate_environment(env)
    if item["plan"]["version"]==2 and env["version"]!=2:raise ValueError("transfer requires v2 worker qualification")
    compiled,missing=d.compile_plan(item["plan"],env["capabilities"])
    if missing:raise ValueError("missing reviewed capability")
    return {"digest":item["digest"],"authority":"local_operator","runs":runs,
            "compiled_sha256":d.digest(compiled),"review_sha256":d.digest(item["review"]),"environment":env,"environment_sha256":d.digest(env),
            "total_budget":runs*2*item["plan"]["budget"]["per_partition"]}

def action_data(item,action):
    out={"digest":item["digest"],"authority":"local_operator"}
    if action=="activate":out.update(approval_seq=item["approval_seq"],canary_seq=item["runs"][0]["result_seq"])
    if action=="disable":out.update(last_result_seq=item["runs"][-1]["result_seq"])
    return out

def dispatch_data(item):
    run=len(item["runs"])
    return {"digest":item["digest"],"approval_seq":item["approval_seq"],"run":run,
            "kind":"canary" if run==0 else "dependent",
            "previous_result_seq":None if run==0 else item["runs"][-1]["result_seq"],
            "environment_sha256":item["approval"]["environment_sha256"],
            "cost":2*item["plan"]["budget"]["per_partition"],"family":d.FAMILIES[item["plan"]["domain"]]}

def _validate_result(item,dispatch,data):
    if type(data) is not dict or set(data)!={"digest","dispatch_seq","run","partitions","state","checked_cases","counterexamples","cost","environment_at_result","environment_at_commit"}:
        raise ValueError("invalid result fields")
    equal(data["digest"],item["digest"]);equal(data["dispatch_seq"],dispatch["seq"])
    equal(data["run"],dispatch["run"]);equal(data["cost"],dispatch["cost"])
    env=dispatch["environment_sha256"]
    environment_changed=(d.sha(data["environment_at_result"])!=env or d.sha(data["environment_at_commit"])!=env)
    parts=data["partitions"]
    if type(parts) is not list or len(parts)!=2:raise ValueError("missing partition")
    checked=0;bad=[];unknown=False;prior=set()
    for part,name in zip(parts,("discovery","hidden")):
        if type(part) is not dict or set(part)!={"partition","rows"} or part["partition"]!=name:raise ValueError("partition identity")
        cases=d.fixtures(item["plan"],dispatch["run"],name)
        if type(part["rows"]) is not list or len(part["rows"])!=len(cases):raise ValueError("incomplete partition")
        for i,(case,row) in enumerate(zip(cases,part["rows"])):
            if type(row) is not dict or set(row)!={"input","input_sha256","worker","verified"}:raise ValueError("invalid row")
            equal(row["input"],case);equal(row["input_sha256"],d.digest(case))
            # The partition generators must not return identical inputs across
            # partitions. Repeated discovery inputs within a batch also fail.
            key=row["input_sha256"]
            if key in prior:raise ValueError("fixture overlap")
            prior.add(key)
            worker=row["worker"]
            if (type(worker) is not dict or set(worker)!={"state","reason","observation","wall_ns","environment_sha256"}
                or type(worker["wall_ns"]) is not int or not 1<=worker["wall_ns"]<2**63
                or len(d.canonical(worker["observation"]))>d.MAX_WORKER_OUTPUT):raise ValueError("worker schema")
            if worker["state"]=="observed":
                equal(worker["reason"],"")
                equal(worker["environment_sha256"],env)
                valid=v.check(item["plan"],case,worker["observation"])
                equal(row["verified"],valid)
                checked+=1
                if not valid:bad.append({"partition":name,"index":i,"input_sha256":key})
            elif worker["state"]=="unknown":
                if worker["reason"] not in FAILURES or worker["observation"] is not None:raise ValueError("invalid failure")
                if worker["reason"]=="environment-changed":
                    if d.sha(worker["environment_sha256"])==env:raise ValueError("unsubstantiated environment change")
                elif worker["environment_sha256"] is not None:raise ValueError("unqualified worker environment")
                equal(row["verified"],False);unknown=True
            else:raise ValueError("invalid worker state")
    equal(data["checked_cases"],checked);equal(data["counterexamples"],bad)
    equal(data["state"],"refuted" if bad else "unknown" if unknown or environment_changed else "verified")
    if len(d.canonical(data))>d.MAX_RECORD:raise ValueError("result bound")

def history(store,*,check_results=False):
    items={};pending=None;count=0
    for row in store.db.execute("SELECT seq,data_json FROM events WHERE type=? ORDER BY seq",(EVENT,)):
        count+=1
        if count>MAX_EVENTS:raise ValueError("Q lifecycle bound exceeded")
        seq=row["seq"];e=d.load(row["data_json"])
        if type(e) is not dict or set(e)!={"version","action","data"} or type(e["version"]) is not int or e["version"]!=1 or e["action"] not in ACTIONS:
            raise ValueError("invalid Q event")
        a=e["action"];x=e["data"];key=d.sha(x["digest"])
        if a=="proposal":
            equal(x,proposal_data(store,x["plan"],x["origin"],x["source"]))
            if key in items or len(items)>=d.MAX_PROPOSALS:raise ValueError("duplicate or full proposal catalog")
            parent=x["plan"]["parent"]
            if parent is not None and (parent not in items or items[parent]["plan"]["domain"]!=x["plan"]["domain"]):
                raise ValueError("invalid revision lineage")
            if x["source"] is not None and x["source"]["seq"]>=seq:raise ValueError("forward evidence reference")
            items[key]={**x,"seq":seq,"phase":"submitted","review":None,"approval":None,
                        "approval_seq":None,"runs":[]}
            continue
        if key not in items:raise ValueError("missing proposal")
        it=items[key];phase=it["phase"]
        if a=="review":
            if phase!="submitted":raise ValueError("not reviewable")
            if (type(x) is not dict or set(x)!={"digest","capabilities","report"}
                or x["capabilities"] not in ([],[d.CAPABILITY])
                or x["report"]["state"] not in ("reviewed","missing","rejected")):raise ValueError("invalid review")
            if check_results:equal(x,review_data(it,x["capabilities"]))
            it["review"]=x;it["phase"]=x["report"]["state"]
        elif a=="approve":
            if phase!="reviewed":raise ValueError("approval without review")
            equal(x,approval_data(it,x["runs"],x["environment"]))
            if it["review"]["capabilities"]!=x["environment"]["capabilities"]:raise ValueError("capability scope changed")
            it["approval"]=x;it["approval_seq"]=seq;it["phase"]="approved"
        elif a=="dispatch":
            if pending is not None or not (phase=="approved" or phase=="active" and len(it["runs"])<it["approval"]["runs"]):
                raise ValueError("unauthorized or concurrent dispatch")
            if phase=="active" and it["runs"][-1]["state"]!="verified":raise ValueError("unverified dependency")
            equal(x,dispatch_data(it));pending=(key,seq)
            it["runs"].append({**x,"seq":seq,"state":"pending","result_seq":None,"result":None})
            it["phase"]="canary_running" if x["run"]==0 else "active_running"
        elif a in ("result","interrupt"):
            if pending!=(key,x["dispatch_seq"]) or phase not in ("canary_running","active_running"):
                raise ValueError("stale or detached result")
            run=it["runs"][-1]
            if a=="interrupt":
                equal(x,{"digest":key,"dispatch_seq":run["seq"],"run":run["run"],"reason":"exclusive_owner_recovery"})
                state="interrupted"
            else:
                if check_results:_validate_result(it,run,x)
                state=x["state"]
                if state not in ("verified","refuted","unknown"):raise ValueError("invalid result state")
            run.update(state=state,result_seq=seq,result=x);pending=None
            it["phase"]=("quarantined" if state!="verified" else "canary_pending" if run["run"]==0 else
                         "exhausted" if len(it["runs"])==it["approval"]["runs"] else "active")
        elif a in ("revoke","activate","disable","retire"):
            if a=="revoke" and not (phase=="approved" and not it["runs"]):raise ValueError("consumed approval")
            if a=="activate" and not (phase=="canary_pending" and it["runs"][0]["state"]=="verified"):raise ValueError("canary not verified")
            if a=="disable" and phase not in ("canary_pending","active","exhausted"):raise ValueError("disable requires drained work")
            if a=="retire" and phase not in RETIRABLE:raise ValueError("resolve or disable first")
            equal(x,action_data(it,a))
            it["phase"]={"revoke":"revoked","activate":"active","disable":"disabled","retire":"retired"}[a]
    return items,pending

def audit(store):
    try:
        items,pending=history(store,check_results=True)
        return True,"lab evolution unused" if not items else f"{len(items)} sealed laboratory evolution proposals"
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,ArithmeticError,RecursionError) as exc:
        return False,"lab evolution audit: "+str(exc)[:160]

def event(store,action,data):
    if action not in ACTIONS or len(d.canonical(data))>d.MAX_RECORD-256:raise ValueError("Q event bound")
    store.event(store.latest_tick()+1,EVENT,{"version":1,"action":action,"data":data})
    return store.db.execute("SELECT MAX(seq) FROM events").fetchone()[0]

def lookup(store,key):
    d.sha(key);items,_=history(store)
    if key not in items:raise ValueError("unknown proposal")
    return items[key]

def submit(store,plan,*,origin="operator",src=None):
    with store.atomic():
        items,_=history(store);x=proposal_data(store,plan,origin,src)
        key=x["digest"];parent=x["plan"]["parent"]
        if key in items or len(items)>=d.MAX_PROPOSALS:raise ValueError("duplicate or full proposal catalog")
        if parent is not None and (parent not in items or items[parent]["plan"]["domain"]!=x["plan"]["domain"]):raise ValueError("invalid revision")
        event(store,"proposal",x);return key

def review(store,key,capabilities=None):
    with store.atomic():
        it=lookup(store,key)
        if it["phase"]!="submitted":raise ValueError("not reviewable")
        x=review_data(it,[d.CAPABILITY] if capabilities is None else capabilities)
        event(store,"review",x);return x["report"]

def approve(store,key,runs):
    with store.atomic():
        it=lookup(store,key)
        if it["phase"]!="reviewed" or it["review"]["capabilities"]!=[d.CAPABILITY]:
            raise ValueError("approval requires passed review")
        x=approval_data(it,runs,w.environment());event(store,"approve",x);return x

def operator_action(store,key,action):
    with store.atomic():
        it=lookup(store,key);phase=it["phase"]
        allowed={"revoke":("approved",),"activate":("canary_pending",),"disable":("canary_pending","active","exhausted"),
                 "retire":RETIRABLE}
        if action not in allowed or phase not in allowed[action]:raise ValueError("invalid operator transition")
        if action=="activate" and not d.same(it["approval"]["environment"],w.environment()):
            raise ValueError("environment changed; submit revised plan and requalify")
        event(store,action,action_data(it,action))
        return lookup(store,key)["phase"]

def recover(store):
    with store.atomic():
        items,pending=history(store)
        if pending is None:return False
        key,seq=pending;run=items[key]["runs"][-1]
        event(store,"interrupt",{"digest":key,"dispatch_seq":seq,"run":run["run"],"reason":"exclusive_owner_recovery"})
        return True

def count(store,today=False):
    sql="SELECT COUNT(*) FROM events WHERE type=? AND json_extract(data_json,'$.action')='dispatch'"
    args=[EVENT]
    if today:sql+=" AND substr(time,1,10)=?";args.append(datetime.now(timezone.utc).date().isoformat())
    return store.db.execute(sql,args).fetchone()[0]

def eligible(engine):
    cfg=engine.cfg;store=engine.store
    from .portfolio import allowance,control
    from .hardware import available_memory
    memory=available_memory()
    from .frontier import exists
    leased=store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='leased'").fetchone()[0] if exists(store) else 0
    return (not control(cfg.home)["paused"] and shutil.disk_usage(cfg.home).free>=cfg.min_free_bytes+2*1024**2
            and (memory is None or memory>=64*1024**2)
            and store.scheduler.active_count()+leased<cfg.max_pending_tasks
            and (cfg.max_experiments is None or store.budget_count()<cfg.max_experiments)
            and store.budget_today_count()<cfg.daily_experiment_limit and allowance(engine,"composed_lab"))

def claim(engine):
    store=engine.store
    with store.atomic():
        if not engine.cfg.laboratory_evolution or not eligible(engine):return None
        items,pending=history(store)
        if pending is not None:return None
        for it in items.values():
            if it["phase"] not in ("approved","active"):continue
            if not d.same(it["approval"]["environment"],w.environment()):continue
            x=dispatch_data(it);seq=event(store,"dispatch",x)
            return it,{"seq":seq,**x}
    return None

def run_result(item,dispatch):
    parts=[];bad=[];checked=0;unknown=False
    for name in ("discovery","hidden"):
        rows=[]
        for i,case in enumerate(d.fixtures(item["plan"],dispatch["run"],name)):
            worker=w.execute(item["plan"],case,expected_environment=dispatch["environment_sha256"]);valid=False
            if worker["state"]=="observed":
                valid=v.check(item["plan"],case,worker["observation"]);checked+=1
                if not valid:bad.append({"partition":name,"index":i,"input_sha256":d.digest(case)})
            else:unknown=True
            rows.append({"input":case,"input_sha256":d.digest(case),"worker":worker,"verified":valid})
        parts.append({"partition":name,"rows":rows})
    observed=d.digest(w.environment())
    return {"digest":item["digest"],"dispatch_seq":dispatch["seq"],"run":dispatch["run"],
            "partitions":parts,"checked_cases":checked,"counterexamples":bad,"cost":dispatch["cost"],
            "environment_at_result":observed,"environment_at_commit":observed,
            "state":"refuted" if bad else "unknown" if unknown or observed!=dispatch["environment_sha256"] else "verified"}

def complete(store,item,dispatch,result):
    with store.atomic():
        items,pending=history(store);it=items[item["digest"]]
        if pending!=(it["digest"],dispatch["seq"]):raise ValueError("stale completion")
        run=it["runs"][-1]
        equal({k:run[k] for k in dispatch},dispatch)
        _validate_result(it,run,result)
        # Recheck at the coordinator's commit boundary too. A changed
        # environment is a quarantined research incident, never a pass.
        current=d.digest(w.environment())
        result={**result,"environment_at_commit":current}
        if current!=run["environment_sha256"] and result["state"]=="verified":
            result["state"]="unknown"
        _validate_result(it,run,result)
        event(store,"result",result);return result["state"]

def utility(items):
    result=[]
    for domain in d.DOMAINS:
        subset=[x for x in items.values() if x["plan"]["domain"]==domain]
        runs=[r for x in subset for r in x["runs"]]
        verified=sum(r["state"]=="verified" for r in runs)
        checked=sum(r["result"].get("checked_cases",0) for r in runs if r["result"])
        counterexamples=sum(len(r["result"].get("counterexamples",[])) for r in runs if r["result"])
        cost=sum(r["cost"] for r in runs);wall=0;findings={}
        for r in runs:
            if not r["result"]:continue
            for part in r["result"].get("partitions",[]):
                for row in part["rows"]:
                    worker=row["worker"];wall+=worker["wall_ns"]
                    if not row["verified"]:continue
                    out=worker["observation"]["output"]
                    if domain=="symbolic_proof":
                        state=out["state"];findings[state]=findings.get(state,0)+1
                    elif domain=="algorithm_benchmark":
                        if "research" in out:
                            key="metamorphic_"+out["research"]["state"];findings[key]=findings.get(key,0)+1
                        else:
                            state=out["project"]["state"];findings[state]=findings.get(state,0)+1
                            for case in out["extra"]:
                                key="extra_"+case["state"];findings[key]=findings.get(key,0)+1
                    elif domain=="simulation_statistics":
                        findings["observed_residue_coverage"]=findings.get("observed_residue_coverage",0)+out["coverage"]
                    else:findings["exact_optima"]=findings.get("exact_optima",0)+1
        result.append({"domain":domain,"proposals":len(subset),"verified_runs":verified,"checked_cases":checked,
                       "counterexamples":counterexamples,"charged_work":cost,"worker_wall_ns":wall,"research_findings":findings})
    return result

def propose_running(engine):
    store=engine.store
    with store.atomic():
        items,pending=history(store)
        if pending or len(items)>=d.MAX_PROPOSALS or any(x["phase"] in OPEN for x in items.values()):return None
        if not eligible(engine):return None
        before=store.db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events").fetchone()[0]
        stats=utility(items)
        # Prefer evidence-supported transfers, then least explored domain.
        # Negative observations are retained and favor revised exact variants.
        ranked=[]
        for u in stats:
            src=source_for(store,u["domain"],before)
            ranked.append((src is None,u["proposals"],-u["counterexamples"],u["charged_work"],d.DOMAINS.index(u["domain"]),u,src))
        for _,__,___,____,_____,u,src in sorted(ranked,key=lambda x:x[:5]):
            domain=u["domain"];previous=[x for x in items.values() if x["plan"]["domain"]==domain]
            parent=previous[-1]["digest"] if previous else None
            scale=3+u["proposals"]%6
            # Actual typed search; evidence selects transfer family, history
            # selects revision scale. Negative candidates remain in the journal.
            for p in d.discover(domain,scale=scale,parent=parent):
                if d.digest(p) not in items:
                    return submit(store,p,origin="procedural",src=src)
    return None

def step(engine):
    if not engine.cfg.laboratory_evolution or not eligible(engine):return None
    claimed=claim(engine)
    if claimed:
        it,dispatch=claimed
        return "laboratory run: "+complete(engine.store,it,dispatch,run_result(it,dispatch))
    items,_=history(engine.store)
    # Review is a falsification of an inert plan, never approval.
    for it in items.values():
        if it["phase"]=="submitted":
            return "laboratory review: "+review(engine.store,it["digest"])["state"]
    if engine.cfg.integrated_research:
        from .transfer import propose_running as propose_transfer
        return propose_transfer(engine)
    key=propose_running(engine)
    return "laboratory proposal: "+key if key else None

def catalog(store,after=0,limit=20):
    d.integer(after,0,2**63-1);d.integer(limit,1,d.MAX_PROPOSALS)
    items,_=history(store)
    rows=[]
    for it in items.values():
        if it["seq"]<=after:continue
        rows.append({"digest":it["digest"],"seq":it["seq"],"domain":it["plan"]["domain"],"parent":it["plan"]["parent"],
                     "origin":it["origin"],"source":it["source"],"phase":it["phase"],"runs":len(it["runs"]),
                     "environment_current":None if not it["approval"] else d.same(it["approval"]["environment"],w.environment())})
        if len(rows)>=limit:break
    stats=utility(items)
    recommendations=[{"domain":x["domain"],"action":"review_revision" if x["counterexamples"] or x["research_findings"].get("extra_refuted",0) else
                      "consider_more_coverage" if x["verified_runs"] else "collect_evidence",
                      "basis":x,"authority":"advisory_only"} for x in stats]
    return {"version":1,"rows":rows,"next_after":rows[-1]["seq"] if rows else after,
            "utility":stats,"portfolio_recommendations":recommendations,
            "active_registry":[x["digest"] for x in items.values() if x["phase"] in ("active","active_running")]}

def replay(store,key,run):
    it=lookup(store,key);d.integer(run,0,d.MAX_RUNS-1)
    if run>=len(it["runs"]):raise ValueError("unknown run")
    r=it["runs"][run]
    if r["state"] not in ("verified","refuted","unknown"):raise ValueError("no completed research result")
    _validate_result(it,r,r["result"])
    return {"version":1,"digest":key,"run":run,"result":r["result"],
            "phase":it["phase"],"independent_replay":True}

