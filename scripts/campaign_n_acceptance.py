"""Campaign N finite research evidence, actual migration/crashes and real Docker.

Every result is produced by execution. There are no pre-filled observations
or requirements that one search policy outperform another.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import os
import resource
import signal
import statistics
import subprocess
import sys
import time

from autogenesis import synthesis_ir as ir, synthesis_search as search
from autogenesis import synthesis_verify as verify, synthesis_store as journal
from autogenesis import synthesis_artifacts as artifacts, synthesis_backend as backend
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import N_SPACES,advance
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store
from autogenesis.coding import CodeRejected
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes
from scripts.campaign_g_migration import records
from scripts.operation_endurance import require,prefix_digest

M_BASE="205b7c26aaa28675a91818abfc76ec72bd6f9260"


def write(path,result):
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2,allow_nan=False),flush=True)


def engine(home,policy="adaptive_v1"):
    return Autogenesis(Config(home=home,open_ended=True,program_synthesis=True,
                synthesis_policy=policy,enable_coding=False,max_experiments=None,
                daily_experiment_limit=5000,max_pending_tasks=8))


def inputs_for(domain,rank):
    a=verify.cases(domain,0,"discovery")
    b=verify.cases(domain,0,"validation",previous=a)
    c=verify.cases(domain,rank,"holdout",previous=a+b)
    d=verify.cases(domain,rank,"replication",previous=a+b+c)
    return c+d


def counts(project):
    out={s:0 for s in ("verified","refuted","unknown")}
    for r in project["rows"]:
        v=r["discovery"]["state"]
        if v=="verified" and r["validation"] is not None:v=r["validation"]["state"]
        out[v]+=1
    return out


def comparison(root):
    root.mkdir(parents=True,exist_ok=False)
    rows=[];verified_domains=set();new_structure=False
    for domain in search.DOMAINS:
        inputs=inputs_for(domain,0)
        expected=[verify.reference(domain,c) for c in inputs]
        for policy in search.POLICIES:
            start=time.perf_counter_ns()
            p=search.project(domain,0,policy=policy)
            wall=time.perf_counter_ns()-start
            require(search.replay(p),"project replay failed")
            require(len(p["rows"])==search.BUDGET,"matched candidate count")
            (root/(domain+"-"+policy+".json")).write_text(ir.canonical(p)+"\n")
            selected=search.selected_row(p)
            timing=None
            if p["state"]=="verified":
                if policy=="adaptive_v1":
                    verified_domains.add(domain)
                    new_structure|=selected["operator"].startswith(("crossover_","mutate_"))
                ir_times=[];j_times=[]
                for _ in range(3):
                    t=time.perf_counter_ns()
                    observed=[ir.evaluate(selected["program"],c)[0] for c in inputs]
                    ir_times.append(time.perf_counter_ns()-t)
                    require(ir.canonical(observed)==ir.canonical(expected),"selected oracle mismatch")
                    t=time.perf_counter_ns()
                    fixed=[verify.baseline_j(domain,c) for c in inputs]
                    j_times.append(time.perf_counter_ns()-t)
                    require(ir.canonical([x[0] for x in fixed])==ir.canonical(expected),"fixed J oracle mismatch")
                timing={"ir_median_ns":statistics.median(ir_times),"ir_trials_ns":ir_times,
                        "fixed_median_ns":statistics.median(j_times),"fixed_trials_ns":j_times,
                        "fixed_baseline_unit":fixed[0][2],
                        "fixed_cost":sum(x[1] for x in fixed) if fixed[0][1] is not None else None,
                        "ir_abstract_fuel":sum(ir.evaluate(selected["program"],c)[1] for c in inputs),
                        "scope":"same inputs and results; Python reference interpreter versus fixed Python baseline; cost units differ"}
            rows.append({"domain":domain,"policy":policy,"candidate_budget":search.BUDGET,
                         "candidate_discovery_validation_states":counts(p),"project_state":p["state"],
                         "diversity":p["diversity"],"selected":p["selected"],
                         "selected_operator":selected["operator"] if selected else None,
                         "selected_nodes":selected["descriptor"]["nodes"] if selected else None,
                         "counterexamples":sum(len(r["discovery"]["counterexamples"])+(len(r["validation"]["counterexamples"]) if r["validation"] else 0) for r in p["rows"])+sum(len(r["counterexamples"]) for r in p["checks"].values()),
                         "search_wall_ns":wall,"final_comparison":timing,
                         "freeze":p["freeze"],"heldout":p["checks"],"fixed_j":p["baseline_j"]})
    require(len(verified_domains)>=3,"fewer than three independently replicated adaptive domains")
    require(new_structure,"no structurally evolved winner")
    result={"version":1,"comparison":"predetermined policies; equal candidate budget and disjoint final tests; no automatic policy promotion",
            "verified_adaptive_domains":sorted(verified_domains),"rows":rows,
            "peak_process_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024}
    write(root/"comparison.json",result)


def fill(e,*,minimum=3,max_cycles=40):
    chosen={}
    for _ in range(max_cycles):
        state=e.frontier.step(supervised=False)
        require(state is not None,"frontier stalled")
        rows=journal.page(e.store,limit=50)["rows"]
        for r in rows:
            if r["state"]=="verified" and r["domain"] not in chosen:
                chosen[r["domain"]]=r["node"]
        if len(chosen)>=minimum:break
    require(len(chosen)>=minimum,"not enough verified synthesis domains")
    return chosen


def docker_gate(root,python_image,cpp_image):
    from scripts.docker_diagnostics import diagnostic
    with diagnostic(backend):
        return _docker_gate(root,python_image,cpp_image)


def _docker_gate(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False)
    e=engine(root/"habitat");result=[]
    try:
        # All four initial domains are attempted. Require at least three.
        selected=fill(e,minimum=4,max_cycles=40)
        require(e.store.audit()[0],e.store.audit()[1])
        for domain,node in sorted(selected.items()):
            r=artifacts.export(e.store,e.cfg.artifacts_dir,node,python_image,cpp_image)
            require(r["state"]=="verified" and r["exported"],"real isolated backend failed: "+domain+" "+json.dumps(r))
            manifest=artifacts.artifact(e.store,e.cfg.artifacts_dir,r["address"])
            folder=Path(r["path"])
            data=json.loads((folder/"evidence.json").read_text())
            require(all(x["observation"]["all_passed"] for x in data["results"].values()),"backend oracle mismatch")
            result.append({"domain":domain,"node":node,"address":r["address"],"manifest":manifest,
                           "isolated_evidence":data})
        # Real absent C++ toolchain in the minimal Python image. It must not
        # run locally or produce an exported success.
        node=selected["range"]
        negative=artifacts.export(e.store,e.cfg.artifacts_dir,node,python_image,python_image)
        require(not negative["exported"] and negative["results"]["cpp"]["state"]=="capability-unavailable",
                "missing compiler did not fail closed")
        # Real compiler failure, using a fixed invalid trusted test fixture.
        from unittest.mock import patch
        program=search.selected_row(journal.get(e.store,node)["project"])["program"]
        with patch("autogenesis.synthesis_lower.lower",return_value="int main( {\n"):
            try:backend.Backend(cpp_image).run(program,inputs_for("range",0),"cpp")
            except CodeRejected:pass
            else:raise AssertionError("invalid C++ compiled")
        first=result[0];folder=e.cfg.artifacts_dir/"synthesis"/first["address"]
        path=folder/"candidate.cpp";original=path.read_bytes()
        path.write_bytes(original+b"// tamper")
        try:
            try:artifacts.artifact(e.store,e.cfg.artifacts_dir,first["address"])
            except ValueError:pass
            else:raise AssertionError("tampered source accepted")
        finally:path.write_bytes(original)
        replay=artifacts.replay_artifact(e.store,e.cfg.artifacts_dir,first["address"],987654321)
        require(replay["state"]=="verified","real fresh isolated replay failed")
        artifacts.verify_exports(e.store,e.cfg.artifacts_dir)
        ok,why=e.store.audit();require(ok,why)
    finally:e.close()
    snapshot=archive_habitat(root/"habitat",root/"snapshot")
    require(verify_snapshot(snapshot)[0],"isolated source snapshot invalid")
    restored=restore_snapshot(snapshot,root/"restored")
    with closing(Store(restored/"state.sqlite3")) as s:
        artifacts.verify_exports(s,restored/"artifacts")
        require(s.audit()[0],s.audit()[1])
    write(root/"docker-evidence.json",{"version":1,"scope":"actual local immutable Docker image IDs; no host generated execution",
        "domains":result,"missing_compiler":"verified fail closed","invalid_compilation":"verified fail closed",
        "tampered_artifact":"rejected","fresh_replay":replay,"snapshot_restore":"verified",
        "peak_process_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024})


def m_rows(path):
    import sqlite3
    with closing(sqlite3.connect(path/"state.sqlite3")) as db:
        return {t:records(db,t) for t in ("m_nodes","m_receipts")}


def migrate(root):
    root.mkdir(parents=True,exist_ok=False)
    checkout=root/"m-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),M_BASE],check=True)
    try:
        # The old executable creates a real v2.0 -> M migrated habitat,
        # including legacy artifacts, quota reservations and 60 M slices.
        fixture=root/"old-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_m_acceptance","--migration","--root",str(fixture)],
                       cwd=checkout,check=True,timeout=240)
        old=fixture/"upgraded"
        historical,quotas,n,prefix=capture(old);m_old=m_rows(old)
        old_artifacts=artifact_hashes(old)
        require(len(m_old["m_nodes"])>=60 and bool(old_artifacts) and bool(quotas["inference_attempts"]),
                "old M fixture lacks evidence")
        cli(checkout,old,"archive","--destination",str(root/"before"))
        before=root/"before";hashes=snapshot_hashes(before)
        old_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded")
        e=engine(upgraded)
        try:
            selected=fill(e,minimum=3,max_cycles=20)
            require(prefix_digest(e.store.db,n)==prefix,"old ledger prefix changed")
            require(e.store.audit()[0],e.store.audit()[1])
            n_records=journal.page(e.store,limit=50)["rows"]
        finally:e.close()
        after,new_quotas,_,_=capture(upgraded);m_after=m_rows(upgraded)
        for t,rows in historical.items():require(set(rows)<=set(after[t]),"historical row changed: "+t)
        for t,rows in m_old.items():require(set(rows)<=set(m_after[t]),"M row changed: "+t)
        require(quotas==new_quotas,"provider quota rows changed")
        require(old_artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after")
        restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(s.audit()[0] and prefix_digest(s.db,n)==prefix,"restored N journal invalid")
            require(journal.page(s,limit=50)["rows"]==n_records,"N restore evidence changed")
        cli(checkout,root/"rollback","restore","--source",str(before))
        cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")== (historical,quotas,n,prefix),"old runtime rollback changed")
        require(m_rows(root/"rollback")==m_old,"M rollback state changed")
        require(artifact_hashes(root/"rollback")==old_artifacts,"M rollback artifacts changed")
        require(snapshot_hashes(before)==hashes,"original snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_hash,"original M database mutated")
        write(root/"migration.json",{"version":1,"baseline":M_BASE,"historical_events":n,"prefix_sha256":prefix,
               "preserved_rows":{k:len(v) for k,v in historical.items()},
               "preserved_M_rows":{k:len(v) for k,v in m_old.items()},
               "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(old_artifacts),
               "N_verified_domains":sorted(selected),"N_records":len(n_records),
               "upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:
        subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)


def child(home,marker,mode):
    e=engine(home)
    try:
        for _ in range(20):
            w=e.frontier.claim();require(w is not None,"no claim")
            if w.candidate.space.name in N_SPACES:break
            cp,done=advance(w);e.frontier.complete(w,cp,done)
        else:raise AssertionError("no N lease")
        seq,p=journal._one(e.store,journal.PLAN,w.node_id)
        mark={"node":w.node_id,"plan_seq":seq,"plan":p,"fence":w.fence}
        if mode=="lease":
            marker.write_text(ir.canonical(mark));time.sleep(120)
        else:
            original=journal.record
            def wrapped(store,work):
                original(store,work)
                marker.write_text(ir.canonical(mark));time.sleep(120)
            journal.record=wrapped
            cp,done=advance(w);e.frontier.complete(w,cp,done)
    finally:e.close()


def crash(root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/"habitat";results=[]
    for mode,sig in (("lease",signal.SIGTERM),("transaction",signal.SIGKILL)):
        marker=root/(mode+".json")
        p=subprocess.Popen([sys.executable,"-m","scripts.campaign_n_acceptance","--mode","child","--root",str(home),
                           "--marker",str(marker),"--child-mode",mode])
        try:
            deadline=time.monotonic()+60
            while not marker.exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.025)
            require(marker.exists(),"child never reached crash boundary")
            mark=json.loads(marker.read_text())
            p.send_signal(sig);require(p.wait(timeout=10)==-sig,"unexpected child exit")
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)
        e=engine(home,policy="enumerative_v1")
        try:
            require(journal._one(e.store,journal.PLAN,mark["node"])==(mark["plan_seq"],mark["plan"]),"sealed plan changed")
            require(not journal._events(e.store,journal.RECORD,mark["node"]),"partial N result escaped")
            require(e.store.db.execute("SELECT state FROM m_nodes WHERE id=?",(mark["node"],)).fetchone()[0]=="interrupted","lease not recovered")
            for _ in range(20):
                if journal._events(e.store,journal.RECORD,mark["node"]):break
                e.frontier.step(supervised=False)
            result=journal.get(e.store,mark["node"])
            require(result["project"]["policy"]==mark["plan"]["policy"] and result["fence"]>mark["fence"],"stale completion")
            require(len(journal._events(e.store,journal.RECORD,mark["node"]))==1,"duplicate evidence")
            require(e.store.audit()[0],e.store.audit()[1])
            results.append({"mode":mode,"signal":sig.name,"node":mark["node"],"old_fence":mark["fence"],
                "new_fence":result["fence"],"plan_preserved":True,"exactly_one_result":True,"audit":"verified"})
        finally:e.close()
    write(root/"crash.json",{"version":1,"results":results})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--mode",choices=("comparison","migration","docker","crash","child"),required=True)
    p.add_argument("--python-image")
    p.add_argument("--cpp-image")
    p.add_argument("--marker",type=Path)
    p.add_argument("--child-mode",choices=("lease","transaction"))
    a=p.parse_args()
    if a.mode=="comparison":comparison(a.root.resolve())
    elif a.mode=="migration":migrate(a.root.resolve())
    elif a.mode=="docker":docker_gate(a.root.resolve(),a.python_image,a.cpp_image)
    elif a.mode=="crash":crash(a.root.resolve())
    else:child(a.root.resolve(),a.marker,a.child_mode)
