"""S5: matched budgets, actual crash-boundary tests and R migration."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import signal
import statistics
import subprocess
import sys
import time

from autogenesis import distributed as d, distributed_protocol as p
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import SearchSpace,Checkpoint,WorkSlice,check
from autogenesis.habitat import archive_habitat,verify_snapshot,digest_file
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store
from scripts.campaign_l_migration import capture,artifact_hashes,cli,snapshot_hashes,RESERVE
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

R_BASE="e6ba41fa41e20b551fff87dbfec7ac6b27629b75"


def write(path,result):
    path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="raw"},indent=2),flush=True)


def config(home,workers):
    return Config(home=home,open_ended=True,enable_coding=False,interval_seconds=0,
                  max_experiments=None,daily_experiment_limit=5000,distributed_workers=workers)


def inputs(n):
    for i in range(n):
        c=SearchSpace(("graph","recurrence","expression","algorithm")[i%4]).candidate(i//4)
        yield WorkSlice(i+1,c,Checkpoint.initial(c),i+1,"fair")


def fixed(n):
    tasks=list(inputs(n));arms={}
    # Fixed workload and independent reference checks; serial and parallel
    # consume exactly the same finite fuel, not different discovery inputs.
    for workers in (1,2):
        raw=[]
        for _ in range(3):
            start=time.perf_counter_ns()
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results=list(pool.map(d.run_local,tasks))
            elapsed=time.perf_counter_ns()-start
            require(all(not isinstance(r[0],str) and check(w,*r[0]) for w,r in zip(tasks,results)),
                    "independent fixed-slice oracle failure")
            raw.append({"wall_ns":elapsed,"pids":len({pid for _,pid in results}),"result_sha256":p.digest(
                [{"checkpoint":asdict(r[0][0]),"done":r[0][1]} for r in results])})
        arms[str(workers)]={"work_slices":n,"fuel":n*32,"raw":raw,
            "median_wall_ns":statistics.median(r["wall_ns"] for r in raw)}
    require(len({r["result_sha256"] for a in arms.values() for r in a["raw"]})==1,"matched results differ")
    return arms


def benchmark(root):
    root.mkdir(parents=True,exist_ok=False)
    from autogenesis.hardware_profile import inspect
    profile=inspect(root)
    require(d.local_slots(profile,2,128*1024**2)>=2,"real acceptance runner needs two CPU slots")
    arms={}
    for workers in (1,2):
        home=root/("workers-"+str(workers))
        e=Autogenesis(config(home,workers))
        try:
            # Even the one-worker arm uses the S coordinator path.
            if e.distributed is None:e.distributed=d.Coordinator(e.frontier)
            started=time.perf_counter_ns()
            budget=128;count=0;peak_queue=0
            while count<budget:
                results=e.distributed.batch(max_slices=min(workers,budget-count))
                require(bool(results),"finite budget stalled")
                count+=len(results)
                peak_queue=max(peak_queue,e.store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state!='verified'").fetchone()[0])
            elapsed=time.perf_counter_ns()-started
            audit_started=time.perf_counter_ns();ok,reason=e.store.audit()
            audit_ns=time.perf_counter_ns()-audit_started;require(ok,reason)
            r=d.status(e.store,limit=1)
            require(r["dispatches"]==r["returns"]==budget,"S dispatch budget mismatch")
            require(r["inflight"]==0,"undrained leases")
            require(set(r["result_states"])<={"verified","ready"},"unexpected incomplete results")
            workers_seen=[x[0] for x in e.store.db.execute("SELECT DISTINCT json_extract(data_json,'$.worker') FROM events WHERE type=?",(d.DISPATCH,))]
            pids=e.store.db.execute("SELECT COUNT(DISTINCT json_extract(data_json,'$.local_pid')) FROM events WHERE type=?",(d.RETURN,)).fetchone()[0]
            require(len(workers_seen)==workers and pids>=workers,"real local process coverage")
            raw=[json.loads(x[0])["elapsed_ns"] for x in e.store.db.execute("SELECT data_json FROM events WHERE type=? ORDER BY seq",(d.RETURN,))]
            arms[str(workers)]={"budget":budget,"wall_ns":elapsed,"slices_per_second":budget/(elapsed/1e9),
                "audit_ns":audit_ns,"workers":workers_seen,"distinct_child_pids":pids,
                "peak_nonterminal_nodes":peak_queue,"queue_states":r["queue_states"],
                "worker_observed_wall_ns_sum":sum(raw),"worker_observed_wall_ns_median":statistics.median(raw),
                "raw":raw,"slices_by_state":r["result_states"]}
        finally:e.close()
        arms[str(workers)]["database_bytes"]=sum(x.stat().st_size for x in home.glob("state.sqlite3*"))
    write(root/"benchmark.json",{"version":1,"fixed_matched_workload":fixed(32),"integrated_equal_slice_budget":arms,
        "profile":asdict(profile),"interpretation":"finite local subprocess trial; integrated candidate order can differ; wall time includes coordination and verification; no guaranteed speedup",
        "physical_multi_host":"UNVERIFIED","physical_cuda":"UNVERIFIED"})


CRASH_CODE="""import os,signal,sys
from pathlib import Path
from autogenesis.engine import Autogenesis
from autogenesis import distributed as d
from scripts.campaign_s_acceptance import config
e=Autogenesis(config(Path(sys.argv[1]),2))
stage=sys.argv[2]
def die():os.kill(os.getpid(),signal.SIGKILL)
if stage=='dispatch':
    def killed(*a,**k):die()
    d.run_local=killed
elif stage=='commit':
    old=e.store.event
    def killed(tick,kind,data,**kw):
        if kind==d.RETURN:die()
        return old(tick,kind,data,**kw)
    e.store.event=killed
elif stage=='after':
    old=e.distributed.commit
    def killed(*a,**kw):
        old(*a,**kw);die()
    e.distributed.commit=killed
e.distributed.batch()
raise SystemExit(13)
"""


def crash(root):
    root.mkdir(parents=True,exist_ok=False);out=[]
    for stage in ("dispatch","commit","after"):
        home=root/stage
        proc=subprocess.run([sys.executable,"-c",CRASH_CODE,str(home),stage],timeout=45)
        require(proc.returncode==-signal.SIGKILL,"coordinator was not killed at "+stage)
        with closing(Store(home/"state.sqlite3")) as s:
            ok,reason=s.audit();require(ok,reason)
            status=d.status(s,limit=1)
            require(status["dispatches"]>=1,"missing pre-crash durable lease")
            require(status["returns"]==(1 if stage=="after" else 0),"incorrect atomic commit boundary")
            n=s.db.execute("SELECT COUNT(*) FROM events").fetchone()[0];prefix=prefix_digest(s.db,n)
            maxf=s.db.execute("SELECT dispatches FROM m_meta").fetchone()[0]
        e=Autogenesis(config(home,2))
        try:
            require(e.store.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='leased'").fetchone()[0]==0,"stale lease survived")
            result=e.distributed.batch()
            require(bool(result) and e.store.db.execute("SELECT dispatches FROM m_meta").fetchone()[0]>maxf,"new fence missing")
            require(prefix_digest(e.store.db,n)==prefix,"old journal prefix mutated")
            require(e.store.audit()[0],e.store.audit())
            out.append({"boundary":stage,"before":status["returns"],"old_fence":maxf,
                        "new_fence":e.store.db.execute("SELECT dispatches FROM m_meta").fetchone()[0],
                        "prefix_sha256":prefix,"recovery":"verified"})
        finally:e.close()
    write(root/"crash.json",{"version":1,"cases":out})


def migrate(root):
    root.mkdir(parents=True,exist_ok=False);checkout=root/"r-checkout"
    subprocess.run(["git","worktree","add","--detach",str(checkout),R_BASE],check=True)
    try:
        fixture=root/"r-fixture"
        subprocess.run([sys.executable,"-m","scripts.campaign_r_acceptance","--mode","benchmark","--root",str(fixture)],
                       cwd=checkout,check=True,timeout=240)
        old=fixture/"habitat"
        cli(checkout,old,"run","--open-ended","--no-coding","--cycles","8","--interval","0","--daily-limit","5000")
        subprocess.run([sys.executable,"-c",RESERVE,str(old/"state.sqlite3")],cwd=checkout,check=True,timeout=30)
        previous=capture(old);historical,quotas,n,prefix=previous
        frontier=m_rows(old);artifacts=artifact_hashes(old)
        literature=cli(checkout,old,"literature","list","--kind","opportunities",read=True)
        cli(checkout,old,"archive","--destination",str(root/"before"));before=root/"before"
        hashes=snapshot_hashes(before);old_hash=digest_file(old/"state.sqlite3")
        upgraded=restore_snapshot(before,root/"upgraded")
        e=Autogenesis(config(upgraded,2))
        try:
            require(e.store.audit()[0],e.store.audit())
            for _ in range(4):require(bool(e.distributed.batch()),"S migration frontier stalled")
            require(prefix_digest(e.store.db,n)==prefix,"historical prefix changed")
            require(e.store.audit()[0],e.store.audit())
        finally:e.close()
        # Existing frontier nodes may advance; all historical dispatches and
        # receipts remain sealed in the old journal and must remain present.
        after,new_quotas,_,_=capture(upgraded)
        for table,rows in historical.items():
            if table not in ("goals","tasks"):require(set(rows)<=set(after[table]),"historical record changed: "+table)
        require(quotas==new_quotas,"historical quota changed")
        require(artifacts.items()<=artifact_hashes(upgraded).items(),"historical artifact changed")
        require(cli(None,upgraded,"literature","list","--kind","opportunities",read=True)==literature,"R lineage changed")
        snap=archive_habitat(upgraded,root/"after")
        require(verify_snapshot(snap)[0],"S snapshot rejected")
        restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as store:
            require(store.audit()[0] and prefix_digest(store.db,n)==prefix,"S restore")
            require(d.status(store)["returns"]>0,"S evidence lost on restore")
        cli(checkout,root/"rollback","restore","--source",str(before));cli(checkout,root/"rollback","audit")
        require(capture(root/"rollback")==previous and m_rows(root/"rollback")==frontier,"old R rollback changed")
        require(artifact_hashes(root/"rollback")==artifacts,"old artifact rollback changed")
        require(snapshot_hashes(before)==hashes and digest_file(old/"state.sqlite3")==old_hash,"source altered")
        write(root/"migration.json",{"version":1,"baseline":R_BASE,"historical_events":n,"prefix_sha256":prefix,
              "quota_rows":sum(len(x) for x in quotas.values()),"artifacts":len(artifacts),
              "literature_preserved":True,"upgrade":"verified","restore":"verified","separate_path_rollback":"verified"})
    finally:subprocess.run(["git","worktree","remove","--force",str(checkout)],check=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("benchmark","crash","migration"),required=True)
    parser.add_argument("--root",type=Path,required=True)
    args=parser.parse_args()
    {"benchmark":benchmark,"crash":crash,"migration":migrate}[args.mode](args.root.resolve())
