"""Exercise a real v1.0 checkout and preserve original rows and quota reservations."""
from contextlib import closing
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.registry import NEW_FAMILIES
from scripts.operation_endurance import require,prefix_digest


def records(db,table,where=''):
    # Table names come only from the fixed trusted list below.
    return list(map(tuple,db.execute('SELECT * FROM '+table+' '+where)))


def exercise(old,root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/'habitat'
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),
                    'run','--no-coding','--cognitive','--knowledge',
                    '--max-experiments','40','--daily-limit','100','--cycles','220'],
                   cwd=old,check=True,stdout=subprocess.DEVNULL,timeout=120)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        require(db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]==40,'old baseline count')
        require(db.execute("SELECT COUNT(*) FROM tasks WHERE state!='succeeded'").fetchone()[0]==0,'old pending tasks')
        # Capture historical rows before opening the habitat with the new runtime.
    subprocess.run([sys.executable,'-c',
        "from pathlib import Path; from autogenesis.store import Store; import sys; s=Store(Path(sys.argv[1])); "
        "i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert i is not None and not why; s.finish_inference(i,'failed','simulated'); s.close()",
        str(home/'state.sqlite3')],cwd=old,check=True)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        historical={t:records(db,t) for t in ('goals','tasks','task_dependencies','events') if t in tables}
        quotas={t:records(db,t) for t in tables if 'inference' in t or 'reservation' in t or 'fleet_' in t}
        require(len(quotas.get('inference_attempts',[]))==1,'historical simulated reservation missing')
        count=len(historical['events']); digest=prefix_digest(db,count)
    archive_habitat(home,root/'before');require(verify_snapshot(root/'before')[0],'preupgrade archive')
    restore_snapshot(root/'before',root/'upgraded')
    upgraded=root/'upgraded'
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(upgraded),
                    'run','--no-coding','--cognitive','--knowledge','--all-expansion-labs',
                    '--max-experiments','100','--daily-limit','100','--cycles','500'],
                   check=True,stdout=subprocess.DEVNULL,timeout=240)
    with closing(Store(upgraded/'state.sqlite3')) as s:
        require(s.count()==100,'upgraded count')
        require(s.scheduler.counts()=={'succeeded':200},'upgraded task states')
        require(set(NEW_FAMILIES)<=set(s.counts_by_family()),'new family coverage')
        require(prefix_digest(s.db,count)==digest,'ledger prefix changed')
        for table,rows in historical.items():
            current=records(s.db,table)
            require(set(rows)<=set(current),'historical row changed: '+table)
        for table,rows in quotas.items():
            require(records(s.db,table)==rows,'offline quota ledger changed: '+table)
        ok,reason=s.audit();require(ok,reason)
    archive_habitat(upgraded,root/'after');require(verify_snapshot(root/'after')[0],'postupgrade archive')
    restore_snapshot(root/'after',root/'restored')
    with closing(Store(root/'restored'/'state.sqlite3')) as s:
        require(s.audit()[0] and s.count()==100,'restored upgraded audit')
        require(prefix_digest(s.db,count)==digest,'restored original prefix changed')
    print(json.dumps({'old_goals':40,'new_goals':100,'old_events':count,
                      'old_prefix_sha256':digest,'historical_tables':sorted(historical),
                      'quota_tables':sorted(quotas),'restore':'verified'},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old',required=True,type=Path)
    p.add_argument('--root',required=True,type=Path)
    a=p.parse_args();exercise(a.old.resolve(),a.root.resolve())
