"""Actual direct upgrades from every historical release and rollback on separate copies."""
from contextlib import closing
import argparse,hashlib,json,sqlite3,subprocess,sys,time
from pathlib import Path
from autogenesis.store import Store,canon
from autogenesis.habitat import archive_habitat,verify_snapshot,digest_file
from autogenesis.operations import restore_snapshot
from autogenesis import portfolio as p,lab_synthesis as k,invention,invention_artifacts as art
from scripts.campaign_g_migration import records,artifact_hashes
from scripts.operation_endurance import require,prefix_digest

VERSIONS=(
 ('1.0','1a58579d6bc2389fdf697edd4e072e4819c70291',()),
 ('1.1','fd145badc01a49eb3652c6d7c85cafc0130cd8fd',('--all-expansion-labs',)),
 ('1.2','08ceabf799a72bd9a5759a5e0d44e60ad87d5d93',('--all-expansion-labs','--all-science-labs')),
 ('1.3','d23add02620d6735b8075a8a5fc12c7635a455e3',('--all-expansion-labs','--all-science-labs','--research-director')),
 ('1.4','d161fa19795d0f71b6f329f5c6c62b281b78b639',('--all-expansion-labs','--all-science-labs','--research-director','--generalized-invention')),
 ('1.5','1fe532128ead076298a47e6b36f4525db8b46f93',('--all-expansion-labs','--all-science-labs','--research-director','--generalized-invention')),
)
HISTORICAL=('goals','tasks','task_dependencies','events','agents','knowledge_records','knowledge_terms',
            'knowledge_hypotheses','knowledge_assessments','director_records')
RESERVE="""from pathlib import Path
from autogenesis.store import Store
import sys
s=Store(Path(sys.argv[1]))
i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000)
assert i is not None and not why
s.finish_inference(i,'failed','simulated')
s.close()
"""
DOSSIER="""from pathlib import Path
import sys
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,max_experiments=41,daily_experiment_limit=200))
try:
    a=e.store.agents()[0]['id'];gid=e.schedule_candidate(e.store.latest_tick()+1,a,assemble('deep_research',{'topic':0,'seed':888881}))
    for _ in range(40):
        e.cycle()
        if not e.scheduler.active_count():break
    assert e.store.db.execute('SELECT status FROM goals WHERE id=?',(gid,)).fetchone()[0]=='evidence_checked'
finally:e.close()
"""


def cli(cwd,home,*args,read=False):
    cmd=[sys.executable,'-m','autogenesis','--home',str(home),*args]
    if read:return json.loads(subprocess.check_output(cmd,cwd=cwd,text=True,timeout=240))
    subprocess.run(cmd,cwd=cwd,check=True,stdout=subprocess.DEVNULL,timeout=240)


def run(cwd,home,limit,*flags,cycles=None):
    cli(cwd,home,'run','--no-coding','--cognitive','--knowledge','--max-experiments',str(limit),
        '--daily-limit','200','--cycles',str(cycles or 10*limit+50),'--interval','0',*flags)


def snapshot_hashes(root):
    return {f.relative_to(root).as_posix():digest_file(f) for f in root.rglob('*') if f.is_file()}


def capture(path):
    with closing(sqlite3.connect(path/'state.sqlite3')) as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        historical={t:records(db,t) for t in HISTORICAL if t in tables}
        quotas={t:records(db,t) for t in sorted(tables) if 'inference' in t or 'reservation' in t or 'fleet_' in t or 'external_lookup' in t}
        count=len(historical['events'])
        return historical,quotas,count,prefix_digest(db,count)


def exercise_one(root,version,commit,flags):
    work=root/'checkout'
    subprocess.run(['git','worktree','add','--detach',str(work),commit],check=True,stdout=subprocess.DEVNULL)
    try:
        home=root/'old';run(work,home,3,'--invention')
        cli(work,home,'invention-approve','1')
        run(work,home,40,*flags)
        subprocess.run([sys.executable,'-c',DOSSIER,str(home)],cwd=work,check=True,stdout=subprocess.DEVNULL,timeout=120)
        limit=41;old_composition=None
        if version in ('1.4','1.5'):
            catalog=cli(work,home,'general-invention','catalog','--limit','50',read=True)
            selected=next(x for x in catalog if x['exportable'])
            cli(work,home,'general-invention','export','--goal',str(selected['goal_id']),read=True)
        if version=='1.5':
            run(work,home,42,'--lab-synthesis',cycles=1)
            item=cli(work,home,'lab-synthesis','list',read=True)[0];key=item['digest']
            require(item['phase']=='reviewed','old K proposal not reviewed')
            cli(work,home,'lab-synthesis','approve','--id',key,'--runs','1')
            run(work,home,42,'--lab-synthesis')
            item=cli(work,home,'lab-synthesis','show','--id',key,read=True)
            require(item['phase']=='canary_passed','old K canary failed')
            cli(work,home,'lab-synthesis','disable','--id',key)
            cli(work,home,'lab-synthesis','retire','--id',key)
            old_composition=(key,item['runs'][0]);limit=42
        subprocess.run([sys.executable,'-c',RESERVE,str(home/'state.sqlite3')],cwd=work,check=True,timeout=30)
        old,quotas,count,prefix=capture(home)
        require(len(old['goals'])==limit and len(old['tasks'])==2*limit,'old goals/tasks mismatch')
        require(len(quotas['inference_attempts'])==1,'old quota reservation missing')
        artifacts=artifact_hashes(home);require(bool(artifacts),'old artifacts missing')
        # Snapshot is created by the original runtime, before current runtime opens it.
        cli(work,home,'archive','--destination',str(root/'before'))
        before=root/'before';before_hash=snapshot_hashes(before);original_hash=digest_file(home/'state.sqlite3')
        require(verify_snapshot(before)[0],'old snapshot rejected')
        start=time.perf_counter();up=restore_snapshot(before,root/'upgraded');restore_time=time.perf_counter()-start
        prof=p.Portfolio('migration',tuple(p.Rule(f,1,None) for f in ('prime_gaps','graph_invariants','knapsack','general_invention')),True,'adaptive_v1')
        profile=root/'profile.json';profile.write_text(canon(prof.as_dict()))
        run(None,up,limit+12,'--profile',str(profile))
        with closing(Store(up/'state.sqlite3')) as s:
            require(s.count()==limit+12 and s.scheduler.counts()=={'succeeded':2*(limit+12)},'upgrade count')
            require(prefix_digest(s.db,count)==prefix,'historical ledger prefix changed')
            for table,rows in old.items():require(set(rows)<=set(records(s.db,table)),'historical row changed: '+table)
            for table,rows in quotas.items():require(records(s.db,table)==rows,'quota ledger changed: '+table)
            require(invention.projects(s)[0]['status']=='replicated','E evidence lost')
            require(bool(invention.extensions(s)),'E approval history lost')
            if old_composition:
                key,gid=old_composition
                require(k.lookup(s,key)['phase']=='retired' and k.replay(s,gid)['independent_replay'],'K historical replay failed')
            require(s.audit()[0],s.audit()[1]);art.verify_exports(s,up/'artifacts')
        require(artifacts.items()<=artifact_hashes(up).items(),'historical artifact changed')
        snap=archive_habitat(up,root/'after');require(verify_snapshot(snap)[0],'new snapshot rejected')
        restored=restore_snapshot(snap,root/'restored')
        with closing(Store(restored/'state.sqlite3')) as s:
            require(s.count()==limit+12 and prefix_digest(s.db,count)==prefix and s.audit()[0],'restored upgrade evidence')
        # Offline rollback is the original executable + its original immutable
        # snapshot, not unsupported downgrade of a v2-written database.
        cli(work,root/'rollback','restore','--source',str(before))
        cli(work,root/'rollback','audit')
        rolled,rolled_quota,rolled_count,rolled_prefix=capture(root/'rollback')
        require(rolled==old and rolled_quota==quotas and rolled_count==count and rolled_prefix==prefix,'rollback mismatch')
        require(artifact_hashes(root/'rollback')==artifacts,'rollback artifact mismatch')
        require(snapshot_hashes(before)==before_hash and digest_file(home/'state.sqlite3')==original_hash,'original state mutated')
        return {'old_version':version,'old_commit':commit,'old_goals':limit,'new_goals':limit+12,'old_events':count,
            'historical_prefix_sha256':prefix,'preserved_rows':{t:len(r) for t,r in old.items()},
            'old_artifacts':len(artifacts),'quota_rows':sum(len(r) for r in quotas.values()),'restore_seconds':restore_time,
            'historical_composition_replay':bool(old_composition),'upgrade':'verified','old_runtime_rollback':'verified'}
    finally:
        subprocess.run(['git','worktree','remove','--force',str(work)],check=True,stdout=subprocess.DEVNULL)


def exercise(root):
    root.mkdir(parents=True,exist_ok=False);rows=[]
    for version,commit,flags in VERSIONS:
        target=root/('v'+version);target.mkdir()
        row=exercise_one(target,version,commit,flags);rows.append(row);print(json.dumps(row,indent=2),flush=True)
        (root/'migration.json').write_text(json.dumps(rows,indent=2)+'\n')
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    a=parser.parse_args();exercise(a.root.resolve())
