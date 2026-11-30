"""O6: real CPU/native and isolated C++ evidence, migration and kill recovery.

No GPU fixture is allowed into physical performance evidence. A separate
explicitly provisioned GPU operator benchmark is the physical CUDA gate.
"""
import argparse
from contextlib import closing
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import os
import signal
import subprocess
import sys
import time

from autogenesis import hardware_backend as hb,hardware_profile as hp,hardware_kernels as k
from autogenesis import hardware_evidence as he,hardware_cli
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import advance,Checkpoint
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio,Rule
from autogenesis.store import Store
from autogenesis import synthesis_store as n_journal
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

N_BASE="96fa4edea9285f085ce92267ecb27a65910529e3"


def write(path,result):
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2,allow_nan=False),flush=True)


def engine(home,*,only=False,mode="auto",cpp=None):
    portfolio=Portfolio("hardware_only",(Rule("modular_permutation",1,100),),False,"fair_v1") if only else None
    return Autogenesis(Config(home=home,open_ended=True,hardware_adaptive=True,backend_policy=mode,
        cpp_image=cpp,enable_coding=False,max_experiments=None,daily_experiment_limit=5000,portfolio=portfolio))


def cpu_gate(root,cpp_image=None,python_image=None,require_arch=None):
    root.mkdir(parents=True,exist_ok=False)
    p=hp.inspect(root)
    if require_arch:require(p.architecture.lower() in require_arch.split(","),"wrong actual runner architecture")
    # These are CPU-only claims. Do not initialize, compile or run CUDA even
    # if an accelerator were visible in the environment.
    require(p.gpu_visibility!="observed","CPU-only CI unexpectedly has an observed NVIDIA GPU")
    pol=hb.Policy("cpu",cpp_image=cpp_image)
    from scripts.docker_diagnostics import diagnostic
    with diagnostic(hb):
        result=hardware_cli.benchmark(root,pol,3)
    require(result["cuda_physical_qualification"]=="UNVERIFIED","mocked/absent GPU became verified")
    require(result["observed_cuda_crossover_items"] is None,"invented GPU crossover")
    if any(r["state"]!="verified" for r in result["rows"]):
        failures=[]
        for row in result["rows"]:
            if row["state"]=="verified":continue
            for phase,record in [("warmup",row["warmup"]),*((f"trial-{i}",r) for i,r in enumerate(row["trials"]))]:
                if record["state"]!="verified":
                    failures.append({"phase":phase,"backend":row["backend"],"n":row["task"]["n"],
                        "state":record["state"],"selection":record["selection"],
                        "capability":record["capabilities"].get(row["backend"]),
                        "attempts":record["attempts"]})
        write(root/"cpu-evidence.json",result)
        raise RuntimeError("real CPU benchmark failed: "+json.dumps(failures,allow_nan=False))
    for row in result["rows"]:
        require(row["end_to_end"]["p50_ns"]>0 and row["end_to_end"]["p95_ns"]>0,"invalid timing")
        require(all(he.verify_record(x) for x in row["trials"]),"benchmark evidence mismatch")
        require(all(x["capabilities"]["cuda"]["smoke"]=="not-run" for x in row["trials"]),"CPU-only attempted CUDA")
        require(all(x["attempts"][-1]["backend"]==row["backend"] for x in row["trials"]),"unexpected fallback")
    # Test extreme boundaries on actual compiled CPU, including non-tile sizes.
    compiled=[]
    if cpp_image:
        ctrl=hb.Controller(root,pol)
        for t in (k.Task(0,1,0,0,0),k.Task(2**32-1031,1031,65520,65520,65521),
                  k.Task(2**32-262144,262144,65520,65520,32761)):
            r=ctrl.run(t);require(r["state"]=="verified" and he.verify_record(r,t),"C++ boundary parity")
            compiled.append(r)
        require(python_image is not None,"negative compiler fixture requires minimal Python image")
        negative=hb.Controller(root,hb.Policy("cpu",cpp_image=python_image)).run(k.Task(0,1024,1,1,1))
        require(negative["state"]=="capability-unavailable" and not negative["attempts"] and he.verify_record(negative),
                "missing compiler did not fail closed")
        from unittest.mock import patch
        with patch.object(k,"CPP_SOURCE","int main( {\n"):
            try:hb.Isolated(cpp_image).run(k.Task(0,1024,1,1,1),"cpp")
            except hb.WorkerFailure as exc:require(exc.state=="unknown","invalid compiler error misclassified")
            else:raise RuntimeError("invalid C++ compiled")
        result["missing_compiler"]=negative
        result["invalid_compilation"]="rejected in real isolated compiler"
    result["compiled_boundaries"]=compiled
    e=engine(root/"habitat",only=True,mode="cpu",cpp=cpp_image)
    try:
        for _ in range(3):require(e.frontier.step()=="verified","real hardware frontier failure")
        rows=he.page(e.store)["rows"]
        require(len(rows)==3 and e.store.budget_count()==3,"shared quota mismatch")
        require(all(x["record"]["state"]=="verified" and he.verify_record(x["record"]) for x in rows),"sealed record mismatch")
        ok,why=e.store.audit();require(ok,why)
    finally:e.close()
    snap=archive_habitat(root/"habitat",root/"snapshot")
    require(verify_snapshot(snap)[0],"hardware snapshot invalid")
    restored=restore_snapshot(snap,root/"restored")
    with closing(Store(restored/"state.sqlite3")) as s:
        require(s.audit()[0] and he.page(s)["rows"]==rows,"hardware restore changed evidence")
    result["frontier_records"]=rows;result["snapshot_restore"]="verified"
    result["actual_profile"]=asdict(p)
    write(root/"cpu-evidence.json",result)


def migrate(root,python_image,cpp_image):
    root.mkdir(parents=True,exist_ok=False)
    checkout=root/"n-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),N_BASE],check=True)
    try:
        fixture=root/"old-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_n_acceptance","--mode","migration","--root",str(fixture)],
                       cwd=checkout,check=True,timeout=300)
        old=fixture/"upgraded"
        # A real N source artifact qualifies in the actual old executable.
        old_n=cli(checkout,old,"synthesis","records","--limit","50",read=True)["rows"]
        chosen=next(x for x in old_n if x["state"]=="verified")
        cli(checkout,old,"synthesis","export","--node",str(chosen["node"]),"--python-image",python_image,"--cpp-image",cpp_image)
        cli(checkout,old,"audit")
        historical,quotas,n,prefix=capture(old);m_old=m_rows(old);old_artifacts=artifact_hashes(old)
        require(len(m_old["m_nodes"])>=60 and len(old_n)>=3 and any(x.startswith("artifacts/synthesis/") or "/synthesis/" in x for x in old_artifacts),"old N fixture lacks real evidence")
        cli(checkout,old,"archive","--destination",str(root/"before"))
        before=root/"before";hashes=snapshot_hashes(before)
        old_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded")
        e=engine(upgraded)
        try:
            require(prefix_digest(e.store.db,n)==prefix,"old N prefix changed")
            for _ in range(24):
                require(e.frontier.step(supervised=False) is not None,"O migration stalled")
                if he.page(e.store)["rows"]:break
            records=he.page(e.store)["rows"]
            require(records and records[-1]["record"]["state"]=="verified","no verified O migration record")
            require(n_journal.page(e.store,limit=50)["rows"]==old_n,"old N records changed")
            require(prefix_digest(e.store.db,n)==prefix,"old prefix changed")
            require(e.store.audit()[0],e.store.audit()[1])
        finally:e.close()
        after,new_quotas,_,_=capture(upgraded);m_after=m_rows(upgraded)
        for t,rows in historical.items():require(set(rows)<=set(after[t]),"historical row changed: "+t)
        for t,rows in m_old.items():require(set(rows)<=set(m_after[t]),"M/N row changed: "+t)
        require(quotas==new_quotas,"provider quota rows changed")
        require(old_artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after")
        restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(s.audit()[0] and prefix_digest(s.db,n)==prefix,"restored O journal invalid")
            require(he.page(s)["rows"]==records,"O restore evidence changed")
            require(n_journal.page(s,limit=50)["rows"]==old_n,"N restore evidence changed")
        cli(checkout,root/"rollback","restore","--source",str(before))
        cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")== (historical,quotas,n,prefix),"old N runtime rollback changed")
        require(m_rows(root/"rollback")==m_old,"M/N rollback state changed")
        require(artifact_hashes(root/"rollback")==old_artifacts,"N rollback artifacts changed")
        require(snapshot_hashes(before)==hashes,"original snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_hash,"original N database mutated")
        write(root/"migration.json",{"version":1,"baseline":N_BASE,"historical_events":n,"prefix_sha256":prefix,
               "preserved_rows":{k:len(v) for k,v in historical.items()},"preserved_frontier":{k:len(v) for k,v in m_old.items()},
               "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(old_artifacts),"N_records":len(old_n),
               "O_records":len(records),"upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:
        subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)


def child(home,marker,mode):
    e=engine(home,only=True)
    try:
        w=e.frontier.claim();require(w is not None and w.candidate.space.name==he.SPACE,"no hardware lease")
        def mark():
            tmp=marker.with_suffix(".tmp")
            tmp.write_text(hb.canonical({"node":w.node_id,"fence":w.fence,"candidate":w.candidate.key}))
            tmp.replace(marker);time.sleep(120)
        if mode=="lease":mark()
        else:
            original=he.seal
            def wrapped(*args):
                original(*args);mark()
            he.seal=wrapped
            r=e.frontier.hardware_controller.run(k.task_for(w.candidate.rank))
            require(r["state"]=="verified","child CPU failure")
            e.frontier.complete(w,Checkpoint(1,1,1),True,hardware_result=r)
    finally:e.close()


def crash(root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/"habitat";results=[]
    for mode,sig in (("lease",signal.SIGTERM),("transaction",signal.SIGKILL)):
        marker=root/(mode+".json")
        p=subprocess.Popen([sys.executable,"-m","scripts.campaign_o_acceptance","--mode","child","--root",str(home),
                           "--marker",str(marker),"--child-mode",mode])
        try:
            deadline=time.monotonic()+60
            while not marker.exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.025)
            require(marker.exists(),"child never reached crash boundary")
            mark=json.loads(marker.read_text())
            p.send_signal(sig);require(p.wait(timeout=10)==-sig,"unexpected child exit")
        finally:
            if p.poll() is None:p.kill();p.wait(timeout=5)
        e=engine(home,only=True,mode="cpu")
        try:
            require(he.existing(e.store,mark["fence"]) is None,"partial O evidence escaped")
            require(e.store.db.execute("SELECT state FROM m_nodes WHERE id=?",(mark["node"],)).fetchone()[0]=="interrupted","lease not recovered")
            require(e.frontier.step()=="verified","hardware retry failed")
            r=he.page(e.store)["rows"][-1]
            require(r["node"]==mark["node"] and r["candidate"]==mark["candidate"] and r["fence"]>mark["fence"],"stale retry")
            require(r["record"]["policy"]["mode"]=="cpu","old authority persisted")
            require(e.store.audit()[0],e.store.audit()[1])
            results.append({"mode":mode,"signal":sig.name,"node":mark["node"],"old_fence":mark["fence"],
                "new_fence":r["fence"],"exactly_one_result":True,"audit":"verified"})
        finally:e.close()
    write(root/"crash.json",{"version":1,"results":results})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--mode",choices=("cpu","migration","crash","child"),required=True)
    p.add_argument("--cpp-image")
    p.add_argument("--python-image")
    p.add_argument("--require-arch")
    p.add_argument("--marker",type=Path)
    p.add_argument("--child-mode",choices=("lease","transaction"))
    a=p.parse_args()
    if a.mode=="cpu":cpu_gate(a.root.resolve(),a.cpp_image,a.python_image,a.require_arch)
    elif a.mode=="migration":migrate(a.root.resolve(),a.python_image,a.cpp_image)
    elif a.mode=="crash":crash(a.root.resolve())
    else:child(a.root.resolve(),a.marker,a.child_mode)
