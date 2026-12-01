"""T2/T3: real integrated research, isolated exports and declared-budget trials."""
import argparse
from collections import Counter
from contextlib import closing
import copy
import json
import os
from pathlib import Path
import random
import resource
import subprocess
import sys
import time

from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis import lab_evolution as q, literature as r, transfer as t
from autogenesis import synthesis_search as ss, synthesis_verify as sv, synthesis_ir as ir
from autogenesis import synthesis_artifacts as art, math_store as math
from autogenesis.frontier_spaces import advance
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from scripts.campaign_l_migration import cli,artifact_hashes
from scripts.campaign_m_acceptance import evidence
from scripts.campaign_r_acceptance import corpus
from scripts.operation_endurance import require,prefix_digest

SLICES=10000
ROUNDS=10
MATCHED_SLICES=1000
POLICIES=("fair_v1","heuristic_v1","evolutionary_v1")
RANKS=(0,3,7)
HOLDOUT_SEED=5941393

def write(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def engine(home,integrated=False,policy="fair_v1"):
    kw=dict(open_ended=True,enable_coding=False,max_experiments=None,daily_experiment_limit=20000,
            max_pending_tasks=8,interval_seconds=0,frontier_policy=policy)
    if integrated:kw.update(integrated_research=True,program_synthesis=True,mathematical_discovery=True,
        laboratory_evolution=True,literature_research=True,hardware_adaptive=True,backend_policy="cpu",
        distributed_workers=2)
    return Autogenesis(Config(home=home,**kw))

def op(home,action,*args):
    return cli(None,home,"lab-evolution",action,*args,read=True)

def until(home,predicate,limit=120):
    e=engine(home,True)
    try:
        for i in range(limit+1):
            result=predicate(e.store)
            if result:return result
            if i<limit:e.cycle()
        raise RuntimeError("integrated research condition did not converge within declared budget")
    finally:e.close()

def phase(store,key,expected):
    it=q.lookup(store,key)
    if it["phase"] in ("quarantined","rejected","missing"):
        raise RuntimeError("transfer failed: "+str(it["phase"]))
    return it if it["phase"]==expected else None

def integrated(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False);home=root/"habitat";start=time.perf_counter()
    e=engine(home,True)
    try:
        for doc in corpus():r.ingest(e.store,doc)
    finally:e.close()
    chains={};seen=set();attempts=0
    while len(chains)<3 and attempts<12:
        attempts+=1
        def pending(store):
            items,_=q.history(store)
            return next((it for k,it in items.items() if k not in seen and it["phase"]=="reviewed" and it["plan"]["version"]==2),None)
        it=until(home,pending)
        key=it["digest"];seen.add(key);source=it["plan"]["data"]["source"]
        domain=source["domain"]
        require(it["approval"] is None and not it["runs"],"proposal acquired authority automatically")
        op(home,"approve","--id",key,"--runs","2")
        canary=until(home,lambda s:phase(s,key,"canary_pending"))
        require(len(canary["runs"])==1,"canary cardinality")
        require(key not in op(home,"list")["active_registry"],"unapproved activation")
        op(home,"activate","--id",key)
        final=until(home,lambda s:phase(s,key,"exhausted"))
        require(len(final["runs"])==2 and all(x["state"]=="verified" for x in final["runs"]),"dependent run failed")
        require(final["runs"][1]["previous_result_seq"]==final["runs"][0]["result_seq"],"missing canary lineage")
        seq=final["runs"][1]["result_seq"]
        def opportunity(store):
            state=r.history(store)
            return next(({"seq":k,**x} for k,x in state["opportunities"].items()
                         if x["source"]["seq"]==seq),None)
        follow=until(home,opportunity)
        require(follow["source"]["seq"]==seq,"literature not bound to reuse")
        op(home,"disable","--id",key);op(home,"retire","--id",key)
        replays=[op(home,"replay","--id",key,"--run",str(i)) for i in range(2)]
        if domain in chains:continue
        e=engine(home,True)
        try:
            exported=art.export(e.store,e.cfg.artifacts_dir,source["node"],python_image,cpp_image)
            require(exported["state"]=="verified" and exported["exported"],"real Docker export failed")
            manifest=Path(exported["path"])/"manifest.json"
            backend_evidence=Path(exported["path"])/"evidence.json"
            chains[domain]={"source":source,"plan":it["plan"],"runs":final["runs"],"replays":replays,
                            "opportunity":follow,"artifact":exported,"manifest":json.loads(manifest.read_text()),
                            "backend_evidence":json.loads(backend_evidence.read_text())}
            require(e.store.audit()[0],e.store.audit())
        finally:e.close()
    require(len(chains)>=3,"fewer than three integrated domains")
    proved=until(home,lambda s:next(iter(math.page(s,state="proved")["rows"]),None))
    with closing(Store(home/"state.sqlite3")) as s:
        certificate=math.bundle(s,proved["node"])
        require(math.verify_bundle(certificate),"proof bundle rejected")
        bad=copy.deepcopy(certificate);bad["certificate_sha256"]="0"*64
        require(not math.verify_bundle(bad),"forged certificate accepted")
        require(s.audit()[0],s.audit())
        count=s.db.execute("SELECT COUNT(*) FROM events").fetchone()[0];prefix=prefix_digest(s.db,count)
        transfers=[json.loads(row[0]) for row in s.db.execute("SELECT data_json FROM events WHERE type=? ORDER BY seq",(t.EVENT,))]
    snapshot=archive_habitat(home,root/"snapshot");require(verify_snapshot(snapshot)[0],"integrated snapshot invalid")
    restored=restore_snapshot(snapshot,root/"restored")
    with closing(Store(restored/"state.sqlite3")) as s:
        require(s.audit()[0] and prefix_digest(s.db,count)==prefix,"integrated restore mismatch")
    require(artifact_hashes(restored)==artifact_hashes(home),"exported source bytes lost")
    write(root/"integration.json",{"version":1,"scope":"model-free finite observations, local CPU, actual isolated Python/C++, licensed synthetic corpus",
        "chains":chains,"transfers":transfers,"proof":certificate,"events":count,"prefix_sha256":prefix,
        "elapsed_seconds":time.perf_counter()-start,"snapshot_restore":"verified",
        "physical_cuda":"unverified","physical_multihost":"unverified"})

def child(home,slices,policy):
    e=engine(home,policy=policy);start=time.perf_counter();cpu=time.process_time();peak=0
    try:
        e.frontier.loop_control=True
        for _ in range(slices):
            work=e.frontier.claim();require(work is not None,"frontier starvation")
            peak=max(peak,e.store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='leased'").fetchone()[0])
            cp,done=advance(work)
            require(e.frontier.complete(work,cp,done) in ("ready","verified"),"unexpected verifier outcome")
        elapsed=time.perf_counter()-start;cpu_elapsed=time.process_time()-cpu
        started=time.perf_counter();ok,why=e.store.audit();require(ok,why)
        print(json.dumps({"pid":os.getpid(),"slices":slices,"wall_seconds":elapsed,"cpu_seconds":cpu_elapsed,
            "audit_seconds":time.perf_counter()-started,"peak_hot":peak,
            "peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
            "coverage":e.frontier.status(limit=1)["coverage"]}),flush=True)
    finally:e.close()

def trial(root,policy,slices,rounds):
    home=root/policy;observations=[];prefix=None
    for _ in range(rounds):
        raw=subprocess.check_output([sys.executable,"-m","scripts.campaign_t_acceptance","--mode","child",
             "--root",str(home),"--policy",policy,"--slices",str(slices//rounds)],text=True,timeout=900)
        observations.append(json.loads(raw))
        with closing(Store(home/"state.sqlite3")) as s:
            if prefix:require(prefix_digest(s.db,prefix[0])==prefix[1],"journal prefix changed across restart")
            n=s.db.execute("SELECT COUNT(*) FROM events").fetchone()[0];prefix=(n,prefix_digest(s.db,n))
    with closing(Store(home/"state.sqlite3")) as s:
        result=evidence(s);require(result["dispatches"]==slices and result["completed"]==slices,"slice budget mismatch")
        require(result["duplicated_attempts"]==0,"duplicate normal work")
        ranks={row[0]:row[1] for row in s.db.execute("SELECT space,MAX(rank) FROM m_nodes GROUP BY space")}
        require(sum(x>16 for k,x in ranks.items() if k!="loop")>=3,"complexity failed to expand in three domains")
        require(s.audit()[0],s.audit())
        result["max_ranks"]=ranks
        result["states"]=dict(s.db.execute("SELECT state,COUNT(*) FROM m_nodes GROUP BY state"))
    return {"policy":policy,"budget":slices,"rounds":observations,"evidence":result,"database_bytes":(home/"state.sqlite3").stat().st_size,
            "prefix_sha256":prefix[1],"wall_seconds":sum(x["wall_seconds"] for x in observations),
            "cpu_seconds":sum(x["cpu_seconds"] for x in observations),"peak_rss_bytes":max(x["peak_rss_bytes"] for x in observations)}

def endurance(root):
    root.mkdir(parents=True,exist_ok=False)
    long=trial(root/"endurance","fair_v1",SLICES,ROUNDS)
    write(root/"endurance.json",{"version":1,"declared_slices":SLICES,"declared_process_rounds":ROUNDS,
         "scope":"trusted M kernels, no generated host code; finite run, not multi-day physical validation","result":long})
    arms=[trial(root/"matched",policy,MATCHED_SLICES,2) for policy in POLICIES]
    write(root/"scheduler.json",{"version":1,"matched_slices_per_arm":MATCHED_SLICES,"arms":arms,
         "scope":"same admission grammar, slice fuel and budgets; scheduling comparison only"})

def compare(root):
    root.mkdir(parents=True,exist_ok=False);rows=[]
    for domain in ("range","graph","knapsack"):
        for rank in RANKS:
            training=sv.partitions(domain,rank)
            # N uses discovery/validation seed zero, irrespective of rank.
            prior=sv.cases(domain,0,"discovery")
            prior+=sv.cases(domain,0,"validation",previous=prior)
            prior+=sv.cases(domain,rank,"holdout",previous=prior)
            prior+=sv.cases(domain,rank,"replication",previous=prior)
            held=sv.cases(domain,HOLDOUT_SEED+rank,"replication",previous=prior)
            fixed=[];begin=time.perf_counter_ns()
            for case in held:
                out,cost,unit=sv.baseline_j(domain,case)
                require(ir.canonical(out)==ir.canonical(sv.reference(domain,case)),"fixed oracle disagreement")
                fixed.append({"output":out,"cost":cost,"unit":unit})
            fixed_ns=time.perf_counter_ns()-begin;arms={}
            for policy in ss.POLICIES:
                begin=time.perf_counter_ns();p=ss.project(domain,rank,policy=policy,budget=12)
                training_ns=time.perf_counter_ns()-begin
                require(ss.replay(p),"candidate journal replay failed")
                winner=ss.selected_row(p);begin=time.perf_counter_ns()
                result=sv.evaluate(winner["program"],held,phase="replication") if winner else None
                arms[policy]={"project":p,"extra_holdout":result,"training_ns":training_ns,
                              "evaluation_ns":time.perf_counter_ns()-begin,"passed":0 if result is None else result["passed"]}
            rows.append({"domain":domain,"rank":rank,"cases":held,"fixed":fixed,"fixed_ns":fixed_ns,"arms":arms})
    # Paired project-level descriptive bootstrap; only nine fixed strata, not population inference.
    diffs=[(x["arms"]["adaptive_v1"]["passed"]-x["arms"]["enumerative_v1"]["passed"])/len(x["cases"]) for x in rows]
    rng=random.Random(74101);sample=sorted(sum(rng.choice(diffs) for _ in diffs)/len(diffs) for _ in range(2000))
    write(root/"comparison.json",{"version":1,"declared_ranks":RANKS,"candidate_budget":12,
         "additional_holdout_seed":HOLDOUT_SEED,"records":rows,"paired_project_mean_difference":sum(diffs)/len(diffs),
         "descriptive_bootstrap_95":[sample[50],sample[1949]],"bootstrap_unit":"domain/rank project",
         "scope":"small fixed finite trial; fixed J and IR cost units are distinct; no superiority claim"})

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",required=True,choices=("integration","endurance","comparison","child"))
    p.add_argument("--root",required=True,type=Path);p.add_argument("--python-image");p.add_argument("--cpp-image")
    p.add_argument("--policy",default="fair_v1");p.add_argument("--slices",type=int,default=1000)
    a=p.parse_args();root=a.root.resolve()
    if a.mode=="integration":integrated(root,a.python_image,a.cpp_image)
    elif a.mode=="endurance":endurance(root)
    elif a.mode=="comparison":compare(root)
    else:child(root,a.slices,a.policy)
