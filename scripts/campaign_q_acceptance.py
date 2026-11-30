"""Q5 actual stopped-owner operator CLI, four composed labs, crash and migration."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time
from autogenesis import lab_evolution as q,lab_evolution_dsl as d,lab_synthesis as k
from autogenesis import math_store as math,hardware_evidence as hardware,synthesis_store as synthesis
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot,exclusive_habitat
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

P_BASE="f66562c2b6cf44167738072f4329582a2726d211"

def write(path,result):
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("records","replays")},indent=2),flush=True)

def engine(home):
    return Autogenesis(Config(home=home,open_ended=True,laboratory_evolution=True,
        enable_coding=False,max_experiments=None,daily_experiment_limit=5000,interval_seconds=0))

def op(home,action,*args):
    return cli(None,home,"lab-evolution",action,*args,read=True)

def run(home,cycles=1):
    cli(None,home,"run","--open-ended","--laboratory-evolution","--managed","--no-coding",
        "--cycles",str(cycles),"--interval","0","--daily-limit","5000")

def promote(home,key):
    # Every authority-changing transition goes through the explicit stopped-
    # owner CLI; no model, proposal or running engine can issue these actions.
    op(home,"approve","--id",key,"--runs","2")
    require(op(home,"show","--id",key)["phase"]=="approved","approval not sealed")
    run(home)
    it=op(home,"show","--id",key)
    require(it["phase"]=="canary_pending" and len(it["runs"])==1,"canary failure: "+str(it["phase"]))
    require(it["runs"][0]["state"]=="verified","canary not verified")
    require(key not in op(home,"list")["active_registry"],"canary self-activated")
    op(home,"activate","--id",key)
    require(key in op(home,"list")["active_registry"],"activation absent")
    run(home)
    it=op(home,"show","--id",key)
    require(it["phase"]=="exhausted" and len(it["runs"])==2 and it["runs"][1]["state"]=="verified",
            "dependent research failed")
    require(it["runs"][1]["previous_result_seq"]==it["runs"][0]["result_seq"],"dependency lineage missing")
    op(home,"disable","--id",key);op(home,"retire","--id",key)
    require(op(home,"show","--id",key)["phase"]=="retired","retirement absent")
    return [op(home,"replay","--id",key,"--run",str(i)) for i in range(2)]

def lifecycle(root):
    root.mkdir(parents=True,exist_ok=False);home=root/"habitat"
    run(home,2)
    rows=op(home,"list")["rows"]
    require(len(rows)==1 and rows[0]["origin"]=="procedural" and rows[0]["phase"]=="reviewed",
            "running typed proposal not reviewed")
    first=rows[0];replays={first["digest"]:promote(home,first["digest"])}
    for domain in d.DOMAINS:
        if domain==first["domain"]:continue
        key=op(home,"submit","--domain",domain,"--scale","3")["digest"]
        require(op(home,"review","--id",key)["state"]=="reviewed","review failed: "+domain)
        replays[key]=promote(home,key)
    catalog=op(home,"list");require(len(catalog["rows"])==4 and not catalog["active_registry"],"registry mismatch")
    # Real rejected greedy plan and immutable corrected revision; no execution
    # authority is inherited from the rejected parent.
    bad=d.proposal("graph_optimization",variant=1,scale=8)
    path=root/"greedy.json";path.write_text(d.canonical(bad))
    rejected=op(home,"submit","--source",str(path))["digest"]
    report=op(home,"review","--id",rejected)
    require(report["state"]=="rejected" and report["witness"],"greedy counterexample missing")
    op(home,"retire","--id",rejected)
    revised=d.proposal("graph_optimization",scale=8,parent=rejected)
    path=root/"revision.json";path.write_text(d.canonical(revised))
    revision=op(home,"submit","--source",str(path))["digest"]
    require(revision!=rejected and op(home,"review","--id",revision)["state"]=="reviewed","revision failed")
    require(op(home,"show","--id",revision)["approval"] is None,"revision inherited authority")
    op(home,"retire","--id",revision)
    with closing(Store(home/"state.sqlite3")) as s:
        ok,why=s.audit();require(ok,why);require(q.count(s)==8 and s.budget_count()==8,"Q quota mismatch")
        require(s.budget_family_counts()=={"composed_lab":8},"family quota mismatch")
    before=op(home,"list")
    snap=archive_habitat(home,root/"snapshot");require(verify_snapshot(snap)[0],"snapshot invalid")
    restored=restore_snapshot(snap,root/"restored")
    for key,rs in replays.items():
        require([op(restored,"replay","--id",key,"--run",str(i)) for i in range(2)]==rs,"retired replay changed")
    require(op(restored,"list")==before,"restored catalog differs")
    write(root/"lifecycle.json",{"version":1,"domains":list(d.DOMAINS),"actual_canaries":4,"actual_dependent_runs":4,
        "retired_replays":8,"procedural_proposal":first,"utility":before["utility"],
        "rejected_greedy":report,"revision":revision,"replays":replays,
        "shared_budget_count":8,"snapshot_restore":"verified"})

def child(home,marker,mode,key):
    e=engine(home)
    try:
        if mode=="dispatch":
            it,dispatch=q.claim(e)
            payload={"digest":it["digest"],"dispatch":dispatch["seq"]}
            marker.write_text(d.canonical(payload));time.sleep(120)
        else:
            with e.store.atomic():
                q.operator_action(e.store,key,"activate")
                marker.write_text(d.canonical({"digest":key,"phase":"active","transaction":"uncommitted"}))
                time.sleep(120)
    finally:e.close()

def kill_child(home,root,mode,key,sig):
    marker=root/(mode+".json")
    p=subprocess.Popen([sys.executable,"-m","scripts.campaign_q_acceptance","--mode","child","--root",str(home),
                       "--marker",str(marker),"--child-mode",mode,"--key",key])
    try:
        deadline=time.monotonic()+60
        while not marker.exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.025)
        require(marker.exists(),"child did not reach failure boundary")
        try:
            with exclusive_habitat(home):pass
        except RuntimeError:pass
        else:raise RuntimeError("concurrent habitat owner admitted")
        p.send_signal(sig);require(p.wait(timeout=10)==-sig,"unexpected child exit")
        return json.loads(marker.read_text())
    finally:
        if p.poll() is None:p.kill();p.wait(timeout=5)

def crash(root):
    root.mkdir(parents=True,exist_ok=False);home=root/"habitat"
    e=engine(home)
    try:
        key=q.submit(e.store,d.proposal("graph_optimization"))
        require(q.review(e.store,key)["state"]=="reviewed","review")
        q.approve(e.store,key,2)
    finally:e.close()
    dispatch=kill_child(home,root,"dispatch",key,signal.SIGTERM)
    e=engine(home)
    try:
        item=q.lookup(e.store,key)
        require(item["phase"]=="quarantined" and item["runs"][0]["state"]=="interrupted","interruption not quarantined")
        require(q.count(e.store)==1 and q.claim(e) is None,"interrupted run repeated or lost budget")
        second=q.submit(e.store,d.proposal("simulation_statistics"))
        require(q.review(e.store,second)["state"]=="reviewed","review");q.approve(e.store,second,2)
        require(q.step(e)=="laboratory run: verified","canary")
    finally:e.close()
    activation=kill_child(home,root,"activation",second,signal.SIGKILL)
    e=engine(home)
    try:
        require(q.lookup(e.store,second)["phase"]=="canary_pending","uncommitted activation escaped")
        require(q.claim(e) is None,"dependent ran before explicit activation")
        q.operator_action(e.store,second,"activate")
        require(q.step(e)=="laboratory run: verified","dependent run")
        require(e.store.audit()[0],e.store.audit()[1])
    finally:e.close()
    write(root/"crash.json",{"version":1,"dispatch":dispatch,"activation":activation,
        "SIGTERM":"interrupted charged run quarantined","SIGKILL":"uncommitted activation rolled back",
        "concurrent_owner":"rejected","dependent_after_reapproval":"verified"})

OLD_K="""from pathlib import Path
import json,sys
from autogenesis import lab_synthesis as k,composition as c
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,cognitive=True,knowledge=True,
    lab_synthesis=True,max_experiments=None,daily_experiment_limit=5000,interval_seconds=0))
try:
    key=k.submit(e.store,c.proposal(metric=1,lo=2,hi=4,cases=2))
    assert k.review(e.store,key)['state']=='passed'
    k.approve(e.store,key,2)
    founder=e.store.agents()[0]['id']
    def execute():
        gid=k.dispatch(e,e.store.latest_tick()+1,founder)
        assert gid is not None
        for _ in range(40):
            if k.verified_goal(e.store,gid):return gid
            e._cycle(drain_only=True)
        raise RuntimeError('old K research did not verify')
    a=execute();k.operator_action(e.store,key,'activate')
    b=execute();k.operator_action(e.store,key,'disable');k.operator_action(e.store,key,'retire')
    assert e.store.audit()[0],e.store.audit()
    print(json.dumps({'digest':key,'goals':[a,b]}))
finally:e.close()
"""

def migrate(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False);checkout=root/"p-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),P_BASE],check=True)
    try:
        fixture=root/"old-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_p_acceptance","--mode","migration","--root",str(fixture),
                        "--python-image",python_image,"--cpp-image",cpp_image],cwd=checkout,check=True,timeout=700)
        old=fixture/"upgraded"
        raw=subprocess.check_output([sys.executable,"-c",OLD_K,str(old)],cwd=checkout,text=True,timeout=180)
        old_k=json.loads(raw.strip().splitlines()[-1])
        old_replays=[cli(checkout,old,"lab-synthesis","replay","--goal",str(g),read=True) for g in old_k["goals"]]
        old_p=cli(checkout,old,"math","records","--limit","50",read=True)["rows"]
        old_n=cli(checkout,old,"synthesis","records","--limit","50",read=True)["rows"]
        old_o=cli(checkout,old,"hardware","records","--limit","50",read=True)["rows"]
        historical,quotas,n,prefix=capture(old);m_old=m_rows(old);old_artifacts=artifact_hashes(old)
        require(old_p and old_n and old_o and bool(old_artifacts) and bool(quotas),"actual P history absent")
        cli(checkout,old,"archive","--destination",str(root/"before"))
        before=root/"before";hashes=snapshot_hashes(before);old_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded")
        e=engine(upgraded)
        try:
            require(prefix_digest(e.store.db,n)==prefix,"old P ledger prefix changed")
            key=q.propose_running(e)
            require(key is not None,"no typed proposal")
            it=q.lookup(e.store,key)
            require(it["origin"]=="procedural" and it["source"] is not None,"missing evidence-supported transfer")
            require(q.review(e.store,key)["state"]=="reviewed","review after migration")
        finally:e.close()
        replays=promote(upgraded,key)
        with closing(Store(upgraded/"state.sqlite3")) as s:
            require(s.audit()[0],s.audit()[1])
            require(prefix_digest(s.db,n)==prefix,"old prefix changed")
            require(math.page(s,limit=50)["rows"]==old_p,"P proof history changed")
            require(synthesis.page(s,limit=50)["rows"]==old_n and hardware.page(s,limit=50)["rows"]==old_o,"N/O evidence changed")
            require([k.replay(s,g) for g in old_k["goals"]]==old_replays,"K replay semantics changed")
        after,new_quotas,_,_=capture(upgraded);m_after=m_rows(upgraded)
        for t,rs in historical.items():require(set(rs)<=set(after[t]),"historical row changed: "+t)
        for t,rs in m_old.items():require(set(rs)<=set(m_after[t]),"old frontier row changed: "+t)
        require(quotas==new_quotas,"provider quota rows changed")
        require(old_artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after");restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(s.audit()[0] and prefix_digest(s.db,n)==prefix,"restored Q history invalid")
            require([q.replay(s,key,i) for i in range(2)]==replays,"Q retired replay changed")
            require([k.replay(s,g) for g in old_k["goals"]]==old_replays,"restored K replay changed")
            require(math.page(s,limit=50)["rows"]==old_p,"restored P evidence changed")
            require(synthesis.page(s,limit=50)["rows"]==old_n and hardware.page(s,limit=50)["rows"]==old_o,"restored N/O evidence changed")
        cli(checkout,root/"rollback","restore","--source",str(before));cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")== (historical,quotas,n,prefix),"old P rollback changed")
        require(m_rows(root/"rollback")==m_old,"old frontier rollback changed")
        require(artifact_hashes(root/"rollback")==old_artifacts,"old artifacts changed")
        require(snapshot_hashes(before)==hashes,"original snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_hash,"original database mutated")
        write(root/"migration.json",{"version":1,"baseline":P_BASE,"historical_events":n,"prefix_sha256":prefix,
              "preserved_rows":{k:len(v) for k,v in historical.items()},"preserved_frontier":{k:len(v) for k,v in m_old.items()},
              "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(old_artifacts),
              "P_records":len(old_p),"N_records":len(old_n),"O_records":len(old_o),"K_replayed_goals":old_k["goals"],
              "Q_evidence_transfer":it["source"],"Q_domain":it["plan"]["domain"],"Q_completed_runs":2,
              "upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--mode",choices=("lifecycle","crash","migration","child"),required=True)
    p.add_argument("--python-image");p.add_argument("--cpp-image")
    p.add_argument("--marker",type=Path);p.add_argument("--child-mode",choices=("dispatch","activation"));p.add_argument("--key")
    a=p.parse_args();root=a.root.resolve()
    if a.mode=="lifecycle":lifecycle(root)
    elif a.mode=="crash":crash(root)
    elif a.mode=="migration":migrate(root,a.python_image,a.cpp_image)
    else:child(root,a.marker,a.child_mode,a.key)
