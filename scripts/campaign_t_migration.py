"""T4: historical runtime snapshots, direct upgrade, separate old rollback."""
from contextlib import closing
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot,digest_file
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store
from scripts.campaign_l_migration import capture,artifact_hashes,cli,run,RESERVE,DOSSIER,snapshot_hashes
from scripts.campaign_n_acceptance import m_rows
from scripts.operation_endurance import require,prefix_digest

VERSIONS=(
    ("2.0","c1612abf4fd7dba400cd61a3b486194a30a6395c"),
    ("M","205b7c26aaa28675a91818abfc76ec72bd6f9260"),
    ("N","96fa4edea9285f085ce92267ecb27a65910529e3"),
    ("O","5f5135f32bb7ef58f9f6ccb6f47411bc8d40e85b"),
    ("P","f66562c2b6cf44167738072f4329582a2726d211"),
    ("Q","4f69331ec0c54de719ea7d3d4a80e06fed2ae35a"),
    ("R","e6ba41fa41e20b551fff87dbfec7ac6b27629b75"),
    ("S","f8b8e98742e3a6a7d6e6190b64bd336e6005284e"),
)

def prepare(work,home,index):
    run(work,home,3,"--invention")
    cli(work,home,"invention-approve","1")
    run(work,home,8)
    subprocess.run([sys.executable,"-c",DOSSIER,str(home)],cwd=work,check=True,timeout=120)
    if index:
        flags=["--open-ended"]
        if index>=2:flags+=["--program-synthesis"]
        if index>=3:flags+=["--hardware-adaptive","--backend-policy","cpu"]
        if index>=4:flags+=["--mathematical-discovery"]
        if index>=7:flags+=["--distributed-workers","2"]
        cli(work,home,"run",*flags,"--no-coding","--cycles","24","--interval","0","--daily-limit","5000")
    if index>=5:
        cli(work,home,"run","--open-ended","--laboratory-evolution","--no-coding","--cycles","2","--interval","0","--daily-limit","5000")
        rows=cli(work,home,"lab-evolution","list",read=True)["rows"]
        it=next(x for x in rows if x["phase"]=="reviewed");key=it["digest"]
        cli(work,home,"lab-evolution","approve","--id",key,"--runs","2",read=True)
        cli(work,home,"run","--open-ended","--laboratory-evolution","--no-coding","--cycles","1","--interval","0","--daily-limit","5000")
        it=cli(work,home,"lab-evolution","show","--id",key,read=True)
        require(it["phase"]=="canary_pending","old Q canary absent")
        cli(work,home,"lab-evolution","disable","--id",key,read=True)
        cli(work,home,"lab-evolution","retire","--id",key,read=True)
        if index>=6:
            # Use actual old R corpus and its local API. No network or provider.
            code="""from pathlib import Path
import sys
from autogenesis.store import Store
from autogenesis import literature as l
from scripts.campaign_r_acceptance import corpus
s=Store(Path(sys.argv[1])/'state.sqlite3')
for doc in corpus():l.ingest(s,doc)
s.close()
"""
            subprocess.run([sys.executable,"-c",code,str(home)],cwd=work,check=True,timeout=60)
            cli(work,home,"run","--open-ended","--literature-research","--no-coding","--cycles","2","--interval","0","--daily-limit","5000")
    subprocess.run([sys.executable,"-c",RESERVE,str(home/"state.sqlite3")],cwd=work,check=True,timeout=30)
    cli(work,home,"audit")

def exercise(root,index,label,commit):
    root.mkdir(parents=True,exist_ok=False);work=root/"checkout";home=root/"old"
    subprocess.run(["git","worktree","add","--detach",str(work),commit],check=True)
    try:
        prepare(work,home,index)
        previous=capture(home);history,quotas,n,prefix=previous;artifacts=artifact_hashes(home)
        require(bool(artifacts),"historical artifact absent")
        frontier=m_rows(home) if index else None
        before=root/"before";cli(work,home,"archive","--destination",str(before))
        hashes=snapshot_hashes(before);original=digest_file(home/"state.sqlite3")
        require(verify_snapshot(before)[0],"historical snapshot rejected")
        started=time.perf_counter();up=restore_snapshot(before,root/"upgraded")
        e=Autogenesis(Config(home=up,open_ended=True,integrated_research=True,enable_coding=False,
              max_experiments=None,daily_experiment_limit=5000,interval_seconds=0))
        try:
            require(e.store.audit()[0],e.store.audit())
            for _ in range(5):e.cycle()
            require(prefix_digest(e.store.db,n)==prefix,"historical prefix altered")
            require(e.store.audit()[0],e.store.audit())
        finally:e.close()
        after,new_quotas,_,_=capture(up)
        for table,rows in history.items():
            if table not in ("goals","tasks"):require(set(rows)<=set(after[table]),"historical row changed: "+table)
        require(quotas==new_quotas,"historical quota changed")
        require(artifacts.items()<=artifact_hashes(up).items(),"artifact bytes changed")
        snap=archive_habitat(up,root/"after");require(verify_snapshot(snap)[0],"new snapshot invalid")
        restored=restore_snapshot(snap,root/"restored")
        with closing(Store(restored/"state.sqlite3")) as s:
            require(s.audit()[0] and prefix_digest(s.db,n)==prefix,"new restore failed")
        cli(work,root/"rollback","restore","--source",str(before));cli(work,root/"rollback","audit")
        require(capture(root/"rollback")==previous,"old-runtime rollback history changed")
        if index:require(m_rows(root/"rollback")==frontier,"old frontier rollback changed")
        require(artifact_hashes(root/"rollback")==artifacts,"old artifact rollback changed")
        require(snapshot_hashes(before)==hashes and digest_file(home/"state.sqlite3")==original,"source mutated")
        # Actual corrupt and incomplete snapshot rejection, on separate copies.
        corrupt=root/"corrupt";shutil.copytree(snap,corrupt)
        db=next(corrupt.rglob("state.sqlite3"));db.write_bytes(b"corrupt")
        require(not verify_snapshot(corrupt)[0],"corrupt snapshot accepted")
        incomplete=root/"incomplete";shutil.copytree(snap,incomplete)
        next(incomplete.rglob("state.sqlite3")).unlink()
        require(not verify_snapshot(incomplete)[0],"incomplete snapshot accepted")
        return {"release":label,"commit":commit,"historical_events":n,"prefix_sha256":prefix,
                "quota_rows":sum(len(x) for x in quotas.values()),"artifact_count":len(artifacts),
                "upgrade":"verified","restore":"verified","old_runtime_rollback":"verified",
                "corrupt_and_incomplete_rejection":"verified","seconds":time.perf_counter()-started}
    finally:subprocess.run(["git","worktree","remove","--force",str(work)],check=True)

def main(root):
    root.mkdir(parents=True,exist_ok=False);rows=[]
    for i,(label,commit) in enumerate(VERSIONS):
        rows.append(exercise(root/label,i,label,commit))
        (root/"migration.json").write_text(json.dumps({"version":1,"records":rows},indent=2)+"\n")
        print(json.dumps(rows[-1]),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True)
    main(p.parse_args().root.resolve())
