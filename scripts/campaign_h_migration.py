"""Real v1.1 -> v1.2 upgrade, preserving all historical scientific and quota evidence."""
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
from autogenesis.registry import G_FAMILIES, SCIENCE_FAMILIES
from scripts.operation_endurance import require,prefix_digest
from scripts.campaign_g_migration import records,artifact_hashes


def signatures():
    from autogenesis.brains import assemble
    from autogenesis.store import fingerprint
    from autogenesis.registry import REGISTRY,NEW_FAMILIES
    import random
    names=tuple(f for f in REGISTRY if not REGISTRY[f].version)+tuple(NEW_FAMILIES)
    return {f:{'candidate':assemble(f,p),'fingerprint':fingerprint(f,p)}
            for f in names for p in (REGISTRY[f].sample(random.Random(1803)),)}


def run(cwd,home,limit,science=False):
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'run','--no-coding',
                    '--cognitive','--knowledge','--all-expansion-labs',
                    *(['--all-science-labs'] if science else []),
                    '--max-experiments',str(limit),'--daily-limit','200','--cycles',str(6*limit+20)],
                   cwd=cwd,check=True,stdout=subprocess.DEVNULL,timeout=240)


def exercise(old,root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/'habitat'
    import inspect
    prior=json.loads(subprocess.check_output([sys.executable,'-c','import json\n'+inspect.getsource(signatures)+'\nprint(json.dumps(signatures(),sort_keys=True))'],
                                               cwd=old,text=True))
    require(prior==signatures() and len(prior)==16,'legacy/G candidate identity changed')
    run(old,home,80)
    subprocess.run([sys.executable,'-c',
        "from pathlib import Path; from autogenesis.store import Store; import sys; s=Store(Path(sys.argv[1])); "
        "i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert i is not None and not why; s.finish_inference(i,'failed','simulated'); "
        "j,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000001,day_bucket='2023-11-14',reserved_tokens=456,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert j is not None and not why; s.close()",
        str(home/'state.sqlite3')],cwd=old,check=True)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        require(db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]==80,'baseline goal count')
        require(db.execute("SELECT COUNT(*) FROM tasks WHERE state!='succeeded'").fetchone()[0]==0,'baseline unfinished')
        require(set(G_FAMILIES)<=set(r[0] for r in db.execute('SELECT DISTINCT family FROM goals')),'baseline G coverage')
        required=('goals','tasks','task_dependencies','events','agents','knowledge_records','knowledge_terms','knowledge_hypotheses','knowledge_assessments')
        old_rows={t:records(db,t) for t in required}
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        quotas={t:records(db,t) for t in tables if 'inference' in t or 'reservation' in t or 'fleet_' in t or 'external' in t}
        require(len(quotas.get('inference_attempts',[]))==2,'old simulated reservations missing')
        count=len(old_rows['events']);digest=prefix_digest(db,count)
    artifacts=artifact_hashes(home)
    require(bool(artifacts),'missing old artifacts')
    archive_habitat(home,root/'before');require(verify_snapshot(root/'before')[0],'baseline archive')
    restore_snapshot(root/'before',root/'upgraded')
    upgraded=root/'upgraded'
    run(None,upgraded,180,True)
    with closing(Store(upgraded/'state.sqlite3')) as s:
        failed=[tuple(r) for r in s.db.execute(
            "SELECT id,family,verification_json FROM goals WHERE status IN ('rejected','blocked') LIMIT 8")]
        require(s.count()==180 and s.scheduler.counts()=={'succeeded':360},
                f'upgrade completion: goals={s.count()}, tasks={s.scheduler.counts()}, non-success={failed}')
        require(set(G_FAMILIES+SCIENCE_FAMILIES)<=set(s.counts_by_family()),'missing family coverage')
        require(prefix_digest(s.db,count)==digest,'ledger prefix changed')
        for table,rows in old_rows.items():
            require(set(rows)<=set(records(s.db,table)),'historical row changed: '+table)
        for table,rows in quotas.items():
            require(records(s.db,table)==rows,'offline quota ledger changed: '+table)
        ok,reason=s.audit();require(ok,reason)
    require(artifacts.items()<=artifact_hashes(upgraded).items(),'historical artifact changed')
    archive_habitat(upgraded,root/'after');require(verify_snapshot(root/'after')[0],'upgraded archive')
    restore_snapshot(root/'after',root/'restored')
    with closing(Store(root/'restored'/'state.sqlite3')) as s:
        require(s.audit()[0] and s.count()==180,'restored upgrade audit')
        require(prefix_digest(s.db,count)==digest,'restored prefix changed')
    require(artifacts.items()<=artifact_hashes(root/'restored').items(),'restored artifact changed')
    report={'old_goals':80,'new_goals':180,'historical_events':count,
            'historical_prefix_sha256':digest,'old_rows':{k:len(v) for k,v in old_rows.items()},
            'quota_rows':{k:len(v) for k,v in quotas.items()},'old_artifacts':len(artifacts),
            'legacy_and_g_signatures':len(prior),'restoration':'verified'}
    (root/'migration.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old',required=True,type=Path);p.add_argument('--root',required=True,type=Path)
    a=p.parse_args();exercise(a.old.resolve(),a.root.resolve())
