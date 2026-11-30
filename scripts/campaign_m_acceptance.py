"""Actual local processes, finite open-ended endurance, crash and migration evidence."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import time

from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier import inspect_frontier
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store, canon
from scripts.campaign_l_migration import (
    capture, artifact_hashes, run, cli, RESERVE, DOSSIER, snapshot_hashes,
)
from scripts.operation_endurance import require, prefix_digest

BASELINE="c1612abf4fd7dba400cd61a3b486194a30a6395c"


def engine(home):
    e=Autogenesis(Config(home=home,open_ended=True,enable_coding=False,
                         max_experiments=None,daily_experiment_limit=5000,max_pending_tasks=8))
    return e


def child(home,slices,marker=None,mode=None):
    e=engine(home)
    try:
        e.frontier.loop_control=True
        if mode=="transaction":
            with e.store.atomic():
                require(e.frontier.claim() is not None,"no crash work")
                marker.write_text("uncommitted")
                time.sleep(120)
            return
        if mode=="lease":
            require(e.frontier.claim() is not None,"no crash work")
            marker.write_text("leased")
            time.sleep(120)
            return
        start=time.perf_counter()
        peak_hot=0
        for _ in range(slices):
            work=e.frontier.claim()
            require(work is not None,"unexpected frontier starvation")
            peak_hot=max(peak_hot,e.store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='leased'").fetchone()[0])
            from autogenesis.frontier_spaces import advance
            cp,done=advance(work)
            state=e.frontier.complete(work,cp,done)
            require(state in ("ready","verified"),"unexpected verifier outcome")
        elapsed=time.perf_counter()-start
        start=time.perf_counter()
        ok,reason=e.store.audit()
        audit_time=time.perf_counter()-start
        require(ok,reason)
        print(json.dumps({"pid":os.getpid(),"slices":slices,"wall_seconds":elapsed,
                          "audit_seconds":audit_time,"peak_hot":peak_hot,
                          "peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,
                          "coverage":e.frontier.status(limit=1)["coverage"]}),flush=True)
    finally:e.close()


def cmd(home,slices):
    return [sys.executable,"-m","scripts.campaign_m_acceptance","--child","--root",str(home),"--slices",str(slices)]


def crash(home,mode,sig):
    marker=home.parent/(mode+".marker")
    p=subprocess.Popen(cmd(home,0)+["--mode",mode,"--marker",str(marker)],stdout=subprocess.DEVNULL)
    try:
        end=time.monotonic()+15
        while not marker.exists() and p.poll() is None and time.monotonic()<end:
            time.sleep(.025)
        require(marker.exists(),"worker never reached crash boundary")
        p.send_signal(sig)
        require(p.wait(timeout=10)==-sig,"unexpected crash exit")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=5)


def evidence(store):
    rows=[json.loads(r[0]) for r in store.db.execute(
        "SELECT data_json FROM events WHERE type='frontier_dispatch_v1' ORDER BY seq")]
    keys={(r["candidate"],canon(r["checkpoint"])) for r in rows}
    return {"dispatches":len(rows),"unique_work":len(keys),"duplicated_attempts":len(rows)-len(keys),
            "completed":store.db.execute("SELECT COUNT(*) FROM m_receipts").fetchone()[0],
            "coverage":inspect_frontier(store,limit=1)["coverage"],
            "lane_service":inspect_frontier(store,limit=1)["lanes"]}


def benchmark(root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/"multi"
    observations=[]
    start=time.perf_counter()
    for _ in range(5):
        row=json.loads(subprocess.check_output(cmd(home,200),text=True,timeout=240))
        observations.append(row)
    duration=time.perf_counter()-start
    with closing(Store(home/"state.sqlite3")) as s:
        before=evidence(s)
        require(before["dispatches"]==1000 and before["completed"]==1000,"1000-slice contract")
        require(before["unique_work"]==1000 and before["duplicated_attempts"]==0,"duplicate normal work")
        require(s.audit()[0],s.audit()[1])
        require(len({x["space"] for x in before["coverage"]})==5,"coverage missing")
        require(s.db.execute("SELECT cost FROM m_nodes WHERE space='loop'").fetchone()[0]>32,"loop starved")
        require(s.db.execute("SELECT MAX(rank) FROM m_nodes WHERE space='graph'").fetchone()[0]>16,"graph not expanding")
        prefix=s.latest_tick()
    # Actual SIGTERM after durable lease and SIGKILL within an uncommitted transaction.
    crash(home,"lease",signal.SIGTERM)
    e=engine(home)
    try:
        require(e.store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='interrupted'").fetchone()[0]==1,"lease not recovered")
        require(e.store.audit()[0],e.store.audit()[1])
        require(evidence(e.store)["dispatches"]==1001,"lost committed dispatch")
        for _ in range(5):
            require(e.frontier.step(supervised=False) is not None,"recovery stalled")
        after_lease=evidence(e.store)
    finally:e.close()
    crash(home,"transaction",signal.SIGKILL)
    e=engine(home)
    try:
        require(evidence(e.store)==after_lease,"uncommitted crash changed evidence")
        require(e.store.audit()[0],e.store.audit()[1])
        page=e.frontier.status(limit=20)
        require(len(page["rows"])<=20,"page unbounded")
    finally:e.close()
    snapshot=archive_habitat(home,root/"archive")
    require(verify_snapshot(snapshot)[0],"frontier snapshot invalid")
    restored=restore_snapshot(snapshot,root/"restored")
    with closing(Store(restored/"state.sqlite3")) as s:
        require(evidence(s)==after_lease,"restored frontier changed evidence")
        require(s.audit()[0],s.audit()[1])
    result={"scope":"five successive independent coordinator processes; reviewed CPU kernel, no model/GPU",
            "normal_run":before,"rounds":observations,"elapsed_seconds":duration,
            "slices_per_second":1000/duration,"peak_rss_bytes":max(r["peak_rss_bytes"] for r in observations),
            "hot_peak":max(r["peak_hot"] for r in observations),
            "database_bytes":(home/"state.sqlite3").stat().st_size,
            "snapshot_bytes":sum(p.stat().st_size for p in snapshot.rglob("*") if p.is_file()),
            "after_crash_recovery":after_lease,"sigterm_lease_recovery":"verified",
            "sigkill_transaction_rollback":"verified","archive_restore":"verified"}
    (root/"endurance.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2),flush=True)


def migrate(root):
    root.mkdir(parents=True,exist_ok=False)
    old=root/"v2-home"
    work=root/"v2-checkout"
    subprocess.run(["git","worktree","add","--detach",str(work),BASELINE],check=True)
    try:
        run(work,old,3,"--invention")
        cli(work,old,"invention-approve","1")
        run(work,old,40,"--all-expansion-labs","--all-science-labs","--research-director","--generalized-invention")
        subprocess.run([sys.executable,"-c",DOSSIER,str(old)],cwd=work,check=True,timeout=120)
        catalog=cli(work,old,"general-invention","catalog","--limit","50",read=True)
        selected=next(x for x in catalog if x["exportable"])
        cli(work,old,"general-invention","export","--goal",str(selected["goal_id"]),read=True)
        subprocess.run([sys.executable,"-c",RESERVE,str(old/"state.sqlite3")],cwd=work,check=True,timeout=30)
        historical,quotas,n,prefix=capture(old)
        artifacts=artifact_hashes(old)
        require(bool(artifacts) and bool(quotas["inference_attempts"]),"historical fixture incomplete")
        cli(work,old,"archive","--destination",str(root/"before"))
        before=root/"before"
        archive_hashes=snapshot_hashes(before)
        old_db_hash=hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()
        upgraded=restore_snapshot(before,root/"upgraded")
        e=engine(upgraded)
        try:
            for _ in range(60):
                require(e.frontier.step(supervised=False) is not None,"migration frontier stopped")
            require(e.store.audit()[0],e.store.audit()[1])
            require(prefix_digest(e.store.db,n)==prefix,"historical journal changed")
            require(e.store.count()==len(historical["goals"]),"historical goal count changed")
            require(e.store.budget_count()>e.store.count(),"frontier quota not shared")
            frontier_before=evidence(e.store)
        finally:e.close()
        after,after_quota,_,_=capture(upgraded)
        for t,rows in historical.items():
            require(set(rows)<=set(after[t]),"historical state changed: "+t)
        require(quotas==after_quota,"provider quotas changed")
        require(artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        snap=archive_habitat(upgraded,root/"after")
        restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(evidence(s)==frontier_before and s.audit()[0],"restored frontier invalid")
            require(prefix_digest(s.db,n)==prefix,"restored journal prefix changed")
        cli(work,root/"rollback","restore","--source",str(before))
        cli(work,root/"rollback","audit")
        rolled,rolled_quota,rolled_n,rolled_prefix=capture(root/"rollback")
        require((rolled,rolled_quota,rolled_n,rolled_prefix)==(historical,quotas,n,prefix),"old rollback changed")
        require(artifact_hashes(root/"rollback")==artifacts,"rollback artifacts changed")
        require(snapshot_hashes(before)==archive_hashes,"old snapshot mutated")
        require(hashlib.sha256((old/"state.sqlite3").read_bytes()).hexdigest()==old_db_hash,"old database mutated")
        result={"baseline":BASELINE,"historical_prefix_sha256":prefix,"historical_events":n,
                "preserved_rows":{k:len(v) for k,v in historical.items()},
                "quota_rows":sum(len(v) for v in quotas.values()),"artifacts":len(artifacts),
                "frontier":frontier_before,"upgrade":"verified","separate_path_rollback":"verified"}
        (root/"migration.json").write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result,indent=2),flush=True)
    finally:
        subprocess.run(["git","worktree","remove","--force",str(work)],check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--child",action="store_true")
    p.add_argument("--slices",type=int,default=200)
    p.add_argument("--mode",choices=("transaction","lease"))
    p.add_argument("--marker",type=Path)
    p.add_argument("--migration",action="store_true")
    a=p.parse_args()
    if a.child:child(a.root,a.slices,a.marker,a.mode)
    elif a.migration:migrate(a.root.resolve())
    else:benchmark(a.root.resolve())
