"""Actual v1.3 upgrade preserving E and I journals and quota evidence."""
import argparse,inspect,json,random,sqlite3,subprocess,sys
from contextlib import closing
from pathlib import Path
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis import invention, invention_artifacts as art
from scripts.campaign_g_migration import records,artifact_hashes
from scripts.operation_endurance import require,prefix_digest


def signatures():
    from autogenesis.brains import assemble
    from autogenesis.store import fingerprint
    from autogenesis.registry import REGISTRY
    import random
    return {f:{'candidate':assemble(f,p),'fingerprint':fingerprint(f,p)}
            for f,lab in REGISTRY.items() if f not in ('general_invention','software_invention','composed_lab')
            for p in (lab.sample(random.Random(1803)),)}


def run(cwd,home,limit,*flags):
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'run','--no-coding',
                   '--cognitive','--knowledge','--max-experiments',str(limit),'--daily-limit','200',
                   '--cycles',str(10*limit+50),'--interval','0',*flags],
                   cwd=cwd,check=True,stdout=subprocess.DEVNULL,timeout=240)


def exercise(old,root):
    root.mkdir(parents=True,exist_ok=False);home=root/'habitat'
    prior=json.loads(subprocess.check_output([sys.executable,'-c','import json\n'+inspect.getsource(signatures)+'\nprint(json.dumps(signatures(),sort_keys=True))'],cwd=old,text=True))
    require(prior==signatures() and len(prior)==31,'legacy family identity changed')
    run(old,home,3,'--invention')
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'invention-approve','1'],cwd=old,check=True,stdout=subprocess.DEVNULL)
    run(old,home,60,'--research-director','--all-expansion-labs','--all-science-labs')
    # Produce a genuine old-version structural dossier rather than merely
    # asserting preservation of an empty artifact directory.
    old_script='''from pathlib import Path
import sys
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,max_experiments=61,daily_experiment_limit=200))
try:
    a=e.store.agents()[0]['id'];gid=e.schedule_candidate(e.store.latest_tick()+1,a,assemble('deep_research',{'topic':0,'seed':888881}))
    for _ in range(40):
        e.cycle()
        if not e.scheduler.active_count():break
    assert e.store.db.execute('SELECT status FROM goals WHERE id=?',(gid,)).fetchone()[0]=='evidence_checked'
finally:e.close()
'''
    subprocess.run([sys.executable,'-c',old_script,str(home)],cwd=old,check=True,stdout=subprocess.DEVNULL)
    source=root/'licensed.txt';source.write_text('Old director corpus fixture.\n',encoding='utf-8')
    meta={'title':'Old fixture','author':'AUTOGENESIS','license':'CC0-1.0','version':'1','retrieved':'2026-11-30','kind':'full_text'}
    base=[sys.executable,'-m','autogenesis','--home',str(home),'director']
    sid=json.loads(subprocess.check_output([*base,'ingest','--file',str(source),'--json',json.dumps(meta)],cwd=old,text=True))['id']
    hypothesis=json.loads(subprocess.check_output([*base,'hypotheses','--limit','1'],cwd=old,text=True))[0]['id']
    subprocess.run([*base,'packet','--json',json.dumps({'claim':'Structural fixture','citations':[{'source_id':sid,'first':1,'last':1}],'hypotheses':[hypothesis]})],cwd=old,check=True,stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable,'-c',
        "from pathlib import Path; from autogenesis.store import Store; import sys; s=Store(Path(sys.argv[1])); "
        "i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert i is not None and not why; s.finish_inference(i,'failed','simulated'); s.close()",str(home/'state.sqlite3')],cwd=old,check=True)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        require(db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]==61,'baseline goal count')
        require(db.execute("SELECT COUNT(*) FROM tasks WHERE state!='succeeded'").fetchone()[0]==0,'baseline unfinished')
        tables=('goals','tasks','task_dependencies','events','agents','knowledge_records','knowledge_terms','knowledge_hypotheses','knowledge_assessments','director_records')
        old_rows={t:records(db,t) for t in tables}
        require(bool(old_rows['director_records']),'director baseline missing')
        quotas=records(db,'inference_attempts')
        require(len(quotas)==1,'simulated quota missing')
        count=len(old_rows['events']);digest=prefix_digest(db,count)
    artifacts=artifact_hashes(home)
    require(bool(artifacts),'old dossier artifacts missing')
    archive_habitat(home,root/'before');require(verify_snapshot(root/'before')[0],'baseline snapshot')
    upgraded=restore_snapshot(root/'before',root/'upgraded')
    run(None,upgraded,90,'--generalized-invention','--research-director','--all-expansion-labs','--all-science-labs')
    with closing(Store(upgraded/'state.sqlite3')) as st:
        require(st.count()==90 and st.scheduler.counts()=={'succeeded':180},f'upgrade tasks: {st.scheduler.counts()}')
        require(prefix_digest(st.db,count)==digest,'ledger prefix changed')
        for table,rows in old_rows.items():require(set(rows)<=set(records(st.db,table)),'historical row changed: '+table)
        require(quotas==records(st.db,'inference_attempts'),'quota changed')
        require(invention.projects(st)[0]['status']=='replicated','Campaign E replication lost')
        require(bool(invention.extensions(st)),'Campaign E approval history lost')
        catalog=art.catalog(st,limit=50)
        require({x['parameters']['domain'] for x in catalog}=={0,1,2,3},'invention domain coverage')
        exported=[]
        for item in catalog:
            if item['exportable']:
                exported.append(art.export(st,upgraded/'artifacts',item['goal_id']).name)
        require(bool(exported),'no accepted reusable artifacts')
        require(st.audit()[0],st.audit()[1])
    require(artifacts.items()<=artifact_hashes(upgraded).items(),'historical artifact changed')
    archive_habitat(upgraded,root/'after');require(verify_snapshot(root/'after')[0],'upgraded snapshot')
    restored=restore_snapshot(root/'after',root/'restored')
    with closing(Store(restored/'state.sqlite3')) as st:
        require(st.audit()[0] and st.count()==90,'restored audit')
        require(prefix_digest(st.db,count)==digest,'restored prefix changed')
        art.verify_exports(st,restored/'artifacts')
    base=[sys.executable,'-m','autogenesis','--home',str(restored),'general-invention']
    selected=next(x for x in catalog if x['exportable'])
    path=Path(json.loads(subprocess.check_output([*base,'export','--goal',str(selected['goal_id'])],text=True))['path'])
    reused=json.loads(subprocess.check_output([*base,'reuse','--id',path.name,'--domain',selected['observation']['domain']],text=True))
    require(reused['parent_goal']==selected['goal_id'],'CLI artifact provenance mismatch')
    replay=json.loads(subprocess.check_output([*base,'replay-artifact','--id',path.name,'--domain',selected['observation']['domain']],text=True))
    require(replay['replayed'],'CLI recipe replay failed')
    report={'old_goals':61,'new_goals':90,'historical_events':count,'historical_family_signatures':len(prior),
            'old_rows':{k:len(v) for k,v in old_rows.items()},'old_artifacts':len(artifacts),
            'quota_rows':len(quotas),'new_invention_projects':len(catalog),'exported_bundles':len(exported),
            'restoration':'verified'}
    (root/'migration.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--old',type=Path,required=True);p.add_argument('--root',type=Path,required=True)
    a=p.parse_args();exercise(a.old.resolve(),a.root.resolve())
