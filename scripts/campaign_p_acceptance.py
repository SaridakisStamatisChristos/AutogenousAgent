"""P5: matched exact proof budgets, real frontier/restarts, O migration and kill recovery."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import os
import signal
import subprocess
import sys
import time
from autogenesis import math_statements as m,math_search as search,math_proof as proof,math_store as journal
from autogenesis import hardware_evidence as hardware,synthesis_store as synthesis,invention_artifacts as legacy
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import advance
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio,Rule
from autogenesis.store import Store
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

O_BASE="5f5135f32bb7ef58f9f6ccb6f47411bc8d40e85b"
RANKS=36


def write(path,result,summary=None):
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result if summary is None else summary,indent=2,allow_nan=False),flush=True)


def engine(home,policy="adaptive_v1",*,only=True):
    portfolio=Portfolio("proof_only",(Rule("general_invention",1,500),Rule("modular_permutation",1,1)),False,"fair_v1") if only else None
    return Autogenesis(Config(home=home,open_ended=True,mathematical_discovery=True,proof_policy=policy,
        enable_coding=False,max_experiments=None,daily_experiment_limit=5000,portfolio=portfolio))


def comparison(root):
    root.mkdir(parents=True,exist_ok=False)
    rows=[];summary={};ids=set()
    for policy in search.POLICIES:
        roots={};counts=Counter();rules=Counter();assignments=attempts=0;elapsed=0
        for rank in range(RANKS):
            st=m.generated(rank);sid=m.identity(st);ids.add(sid)
            key=journal.lemma_key(st)
            priors=roots.get(key,[])[:search.MAX_PRIORS] if policy=="adaptive_v1" else []
            start=time.perf_counter_ns()
            r=search.research(st,policy=policy,priors=priors)
            duration=time.perf_counter_ns()-start
            require(search.verify_record(r,priors=priors,expected_statement=st,expected_policy=policy,expected_limit=m.MAX_CASES),"independent research replay")
            elapsed+=duration;counts[r["state"]]+=1
            assignments+=len(r["observations"]["rows"]);attempts+=len(r["attempts"])
            if r["certificate"]:
                c=r["certificate"];rules[c["rule"]]+=1
                if journal._root(r) and key is not None:
                    roots.setdefault(key,[]).insert(0,{"statement":st,"certificate":c})
            if r["state"]=="refuted":
                w=r["observations"]["witness"]
                require(w["minimized"] and m.evaluate(st,w["assignment"],reference=True)=="false","unvalidated counterexample")
            rows.append({"rank":rank,"policy":policy,"research":r,"priors":priors,"wall_ns":duration})
        summary[policy]={"outcomes":{k:counts[k] for k in search.STATES},"rules":dict(rules),
                         "assignments_consumed":assignments,"tactic_attempts_consumed":attempts,
                         "wall_ns":elapsed,"unique_statements":RANKS}
    require(len(ids)==RANKS,"canonical identity repeated")
    require(all(summary["adaptive_v1"]["outcomes"][state]>0 for state in search.STATES),"missing evidence class")
    require(all(summary["adaptive_v1"]["rules"].get(r,0)>0 for r in proof.RULES),"missing checked rule")
    report={"version":1,"rank_range":[0,RANKS-1],"unique_statements":len(ids),
            "assignment_budget_per_statement":m.MAX_CASES,"tactic_attempt_budget_per_statement":search.PROOF_BUDGET,
            "policies":summary,"checker":proof.CHECKER,
            "scope":"matched statements and budget ceilings; actual consumed work reported; no general superiority or novelty claim"}
    write(root/"comparison.json",{**report,"rows":rows},report)


def fill(e,target):
    for _ in range(8*target+20):
        rows=journal.page(e.store,limit=50)["rows"]
        if len(rows)>=target:return rows
        require(e.frontier.step() is not None,"math frontier stalled")
    raise RuntimeError("math frontier target not reached")


def durable(root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/"habitat";prefixes=[]
    # Distinct actual processes, each opens the same durable journal.
    for target in (4,8,12,16):
        subprocess.run([sys.executable,"-m","scripts.campaign_p_acceptance","--mode","child-fill","--root",str(home),
                        "--target",str(target)],check=True,timeout=120)
        with closing(Store(home/"state.sqlite3")) as st:
            require(st.audit()[0],st.audit()[1])
            n=st.db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            if prefixes:require(prefix_digest(st.db,prefixes[-1][0])==prefixes[-1][1],"historical prefix changed")
            prefixes.append([n,prefix_digest(st.db,n)])
    with closing(Store(home/"state.sqlite3")) as st:
        rows=journal.page(st,limit=50)["rows"]
        require(len(rows)==16 and len({r["research"]["statement_id"] for r in rows})==16,"statement duplication")
        require(set(r["research"]["state"] for r in rows)==set(search.STATES),"durable evidence class coverage")
        bridges=[r for r in rows if r["research"]["certificate"] and r["research"]["certificate"]["rule"]=="bridge"]
        require(bool(bridges),"no durable lemma reuse")
        cert=journal.bundle(st,bridges[0]["node"])
        require(journal.verify_bundle(cert),"standalone proof bundle rejected")
        counts=Counter(r["research"]["state"] for r in rows)
        lanes=dict(st.db.execute("SELECT json_extract(data_json,'$.lane'),COUNT(*) FROM events WHERE type='frontier_dispatch_v1' GROUP BY 1"))
        require(st.budget_count()==st.db.execute("SELECT COUNT(*) FROM m_nodes").fetchone()[0],"shared quota")
    path=root/"certificate.json";path.write_text(json.dumps(cert,indent=2)+"\n")
    result=json.loads(subprocess.check_output([sys.executable,"-m","autogenesis","math","check","--source",str(path)],text=True))
    require(result["state"]=="proved","standalone checker")
    bad=json.loads(path.read_text());bad["dependencies"]=[]
    invalid=root/"tampered.json";invalid.write_text(json.dumps(bad))
    p=subprocess.run([sys.executable,"-m","autogenesis","math","check","--source",str(invalid)],capture_output=True,text=True)
    require(p.returncode==2,"mutated bundle accepted")
    snap=archive_habitat(home,root/"snapshot");require(verify_snapshot(snap)[0],"snapshot audit")
    restored=restore_snapshot(snap,root/"restored")
    with closing(Store(restored/"state.sqlite3")) as st:
        require(st.audit()[0] and journal.page(st,limit=50)["rows"]==rows,"restore changed proof evidence")
    report={"version":1,"processes":4,"unique_statements":16,"outcomes":dict(counts),"lemma_reuse":len(bridges),
            "fair_lanes":lanes,"prefixes":prefixes,"certificate_sha256":result["certificate_sha256"],
            "tampered_certificate":"rejected","archive_restore":"verified"}
    write(root/"durable.json",{**report,"rows":rows},report)


def child_crash(home,marker,mode):
    e=engine(home)
    try:
        # M expression and P share the original invention-family quota.
        for _ in range(8):
            w=e.frontier.claim();require(w is not None,"no claim")
            cp,done=advance(w)
            if w.candidate.space.name=="p_conjecture":break
            e.frontier.complete(w,cp,done)
        else:raise RuntimeError("no P lease")
        def mark():
            tmp=marker.with_suffix(".tmp")
            tmp.write_text(m.canonical({"node":w.node_id,"fence":w.fence,"candidate":w.candidate.key}))
            tmp.replace(marker);time.sleep(120)
        if mode=="lease":mark()
        else:
            original=journal.record
            def wrapped(*args):
                original(*args);mark()
            journal.record=wrapped
            e.frontier.complete(w,cp,done)
    finally:e.close()


def crash(root):
    root.mkdir(parents=True,exist_ok=False);home=root/"habitat";results=[]
    for mode,sig in (("lease",signal.SIGTERM),("transaction",signal.SIGKILL)):
        marker=root/(mode+".json")
        p=subprocess.Popen([sys.executable,"-m","scripts.campaign_p_acceptance","--mode","child-crash","--root",str(home),
                            "--marker",str(marker),"--child-mode",mode])
        try:
            deadline=time.monotonic()+60
            while not marker.exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.025)
            require(marker.exists(),"child never reached boundary")
            mark=json.loads(marker.read_text())
            p.send_signal(sig);require(p.wait(timeout=10)==-sig,"unexpected child exit")
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)
        e=engine(home)
        try:
            require(not journal._events(e.store,journal.RECORD,mark["node"]),"partial proof escaped")
            require(e.store.db.execute("SELECT state FROM m_nodes WHERE id=?",(mark["node"],)).fetchone()[0]=="interrupted","lease not recovered")
            for _ in range(12):
                require(e.frontier.step() is not None,"retry stalled")
                if journal._events(e.store,journal.RECORD,mark["node"]):break
            row=journal.get(e.store,mark["node"])
            require(row["candidate"]==mark["candidate"] and row["fence"]>mark["fence"],"stale proof retry")
            require(e.store.audit()[0],e.store.audit()[1])
            results.append({"mode":mode,"signal":sig.name,"node":mark["node"],"old_fence":mark["fence"],
                "new_fence":row["fence"],"exactly_one_result":True,"audit":"verified"})
        finally:e.close()
    write(root/"crash.json",{"version":1,"results":results})


OLD_SYMBOLIC=r'''from pathlib import Path
import json,sys
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
from autogenesis import invention_artifacts as a
home=Path(sys.argv[1])
e=Autogenesis(Config(home=home,enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,
                    max_experiments=None,daily_experiment_limit=5000))
try:
    e.cfg=__import__("dataclasses").replace(e.cfg,max_experiments=e.store.budget_count()+1)
    g=e.schedule_candidate(e.store.latest_tick()+1,e.store.agents()[0]["id"],
                           assemble("general_invention",{"version":1,"domain":3,"seed":998321,"effort":4}))
    for _ in range(40):
        e.cycle()
        if not e.scheduler.active_count():break
    pr=a.project(e.store,g)
    assert pr["exportable"] and pr["acceptance"]=="finite_conjecture_evidence",pr
    a.export(e.store,home/"artifacts",g)
    assert e.store.audit()[0]
    print(json.dumps({"goal":g,"project":pr},sort_keys=True))
finally:e.close()
'''


def migrate(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False);checkout=root/"o-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),O_BASE],check=True)
    try:
        fixture=root/"old-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_o_acceptance","--mode","migration","--root",str(fixture),
                        "--python-image",python_image,"--cpp-image",cpp_image],cwd=checkout,check=True,timeout=500)
        old=fixture/"upgraded"
        raw=subprocess.check_output([sys.executable,"-c",OLD_SYMBOLIC,str(old)],cwd=checkout,text=True,timeout=180)
        old_symbolic=json.loads(raw.strip().splitlines()[-1])
        old_n=cli(checkout,old,"synthesis","records","--limit","50",read=True)["rows"]
        old_o=cli(checkout,old,"hardware","records","--limit","50",read=True)["rows"]
        historical,quotas,n,prefix=capture(old);m_old=m_rows(old);old_artifacts=artifact_hashes(old)
        require(len(old_n)>=3 and old_o and bool(old_artifacts) and bool(quotas),"actual O evidence missing")
        cli(checkout,old,"archive","--destination",str(root/"before"))
        before=root/"before";hashes=snapshot_hashes(before);old_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded");e=engine(upgraded,only=False)
        try:
            rows=fill(e,4)
            require(any(r["research"]["state"]=="proved" for r in rows),"no checked P proof after migration")
            require(prefix_digest(e.store.db,n)==prefix,"old O prefix changed")
            require(synthesis.page(e.store,limit=50)["rows"]==old_n,"old N evidence changed")
            require(hardware.page(e.store,limit=50)["rows"]==old_o,"old O evidence changed")
            require(legacy.project(e.store,old_symbolic["goal"])==old_symbolic["project"],"old J symbolic meaning changed")
            require(e.store.audit()[0],e.store.audit()[1])
        finally:e.close()
        after,new_quotas,_,_=capture(upgraded);m_after=m_rows(upgraded)
        for t,rs in historical.items():require(set(rs)<=set(after[t]),"historical row changed: "+t)
        for t,rs in m_old.items():require(set(rs)<=set(m_after[t]),"old frontier row changed: "+t)
        require(quotas==new_quotas,"provider quota rows changed")
        require(old_artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after");restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as st:
            require(st.audit()[0] and prefix_digest(st.db,n)==prefix,"restored P audit")
            require(journal.page(st,limit=50)["rows"]==rows,"restored proof evidence changed")
            require(hardware.page(st,limit=50)["rows"]==old_o and synthesis.page(st,limit=50)["rows"]==old_n,"old N/O evidence changed")
            require(legacy.project(st,old_symbolic["goal"])==old_symbolic["project"],"restored J meaning changed")
        cli(checkout,root/"rollback","restore","--source",str(before));cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")== (historical,quotas,n,prefix),"old O rollback changed")
        require(m_rows(root/"rollback")==m_old,"old frontier rollback changed")
        require(artifact_hashes(root/"rollback")==old_artifacts,"old artifacts changed")
        require(snapshot_hashes(before)==hashes,"original snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_hash,"original O database mutated")
        write(root/"migration.json",{"version":1,"baseline":O_BASE,"historical_events":n,"prefix_sha256":prefix,
               "preserved_rows":{k:len(v) for k,v in historical.items()},"preserved_frontier":{k:len(v) for k,v in m_old.items()},
               "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(old_artifacts),"N_records":len(old_n),
               "O_records":len(old_o),"P_records":len(rows),"J_symbolic_goal":old_symbolic["goal"],
               "J_symbolic_acceptance":"finite_conjecture_evidence","upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--mode",choices=("comparison","durable","crash","migration","child-fill","child-crash"),required=True)
    p.add_argument("--cpp-image");p.add_argument("--python-image")
    p.add_argument("--marker",type=Path);p.add_argument("--child-mode",choices=("lease","transaction"))
    p.add_argument("--target",type=int)
    a=p.parse_args();root=a.root.resolve()
    if a.mode=="comparison":comparison(root)
    elif a.mode=="durable":durable(root)
    elif a.mode=="crash":crash(root)
    elif a.mode=="migration":migrate(root,a.python_image,a.cpp_image)
    elif a.mode=="child-fill":
        e=engine(root)
        try:fill(e,a.target);require(e.store.audit()[0],e.store.audit()[1])
        finally:e.close()
    else:child_crash(root,a.marker,a.child_mode)
