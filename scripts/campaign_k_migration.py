"""Actual v1.4 migration, stopped-owner CLI approvals and composed lab replay."""
import argparse,inspect,json,sqlite3,subprocess,sys
from contextlib import closing
from pathlib import Path
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis import lab_synthesis as k,composition as c,invention,invention_artifacts as art
from scripts.campaign_g_migration import records,artifact_hashes
from scripts.operation_endurance import require,prefix_digest


def signatures():
    from autogenesis.brains import assemble
    from autogenesis.store import fingerprint
    from autogenesis.registry import REGISTRY
    import random
    return {f:{'candidate':assemble(f,p),'fingerprint':fingerprint(f,p)}
            for f,lab in REGISTRY.items() if f!='composed_lab'
            for p in (lab.sample(random.Random(1803)),)}


def cli(cwd,home,*args,read=False):
    cmd=[sys.executable,'-m','autogenesis','--home',str(home),*args]
    if read:return json.loads(subprocess.check_output(cmd,cwd=cwd,text=True,timeout=240))
    subprocess.run(cmd,cwd=cwd,check=True,stdout=subprocess.DEVNULL,timeout=240)


def run(cwd,home,limit,*flags,cycles=None):
    cli(cwd,home,'run','--no-coding','--cognitive','--knowledge',
        '--max-experiments',str(limit),'--daily-limit','200',
        '--cycles',str(cycles or 10*limit+50),'--interval','0',*flags)


def exercise(old,root):
    root.mkdir(parents=True,exist_ok=False);home=root/'habitat'
    prior=json.loads(subprocess.check_output([sys.executable,'-c','import json\n'+inspect.getsource(signatures)+'\nprint(json.dumps(signatures(),sort_keys=True))'],cwd=old,text=True))
    require(prior==signatures() and len(prior)==33,'historical family identity changed')
    run(old,home,3,'--invention')
    cli(old,home,'invention-approve','1')
    run(old,home,40,'--generalized-invention','--research-director','--all-expansion-labs','--all-science-labs')
    old_catalog=cli(old,home,'general-invention','catalog','--limit','50',read=True)
    selected=next(x for x in old_catalog if x['exportable'])
    exported=cli(old,home,'general-invention','export','--goal',str(selected['goal_id']),read=True)
    artifact_id=Path(exported['path']).name
    old_manifest=cli(old,home,'general-invention','reuse','--id',artifact_id,'--domain',selected['observation']['domain'],read=True)
    subprocess.run([sys.executable,'-c',
        "from pathlib import Path; from autogenesis.store import Store; import sys; s=Store(Path(sys.argv[1])); "
        "i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert i is not None and not why; s.finish_inference(i,'failed','simulated'); s.close()",str(home/'state.sqlite3')],cwd=old,check=True)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        require(db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]==40,'old goals')
        require(db.execute("SELECT COUNT(*) FROM tasks WHERE state!='succeeded'").fetchone()[0]==0,'old tasks unfinished')
        tables=('goals','tasks','task_dependencies','events','agents','knowledge_records','knowledge_terms','knowledge_hypotheses','knowledge_assessments','director_records')
        old_rows={t:records(db,t) for t in tables}
        require(bool(old_rows['director_records']),'old director evidence absent')
        quotas=records(db,'inference_attempts')
        count=len(old_rows['events']);digest=prefix_digest(db,count)
    artifacts=artifact_hashes(home)
    require(len(artifacts)>=3,'old J artifact missing')
    cli(old,home,'archive','--destination',str(root/'before'))
    require(verify_snapshot(root/'before')[0],'old snapshot rejected')
    upgraded=restore_snapshot(root/'before',root/'upgraded')
    run(None,upgraded,41,'--lab-synthesis',cycles=1)
    item=cli(None,upgraded,'lab-synthesis','list',read=True)[0]
    proposal_id=item['digest']
    require(item['phase']=='reviewed' and item['origin']=='procedural','running system did not propose a reviewed inert lab')
    require(item['runs']==[],'proposal granted itself execution')
    spec=cli(None,upgraded,'lab-synthesis','export','--id',proposal_id,read=True)
    require(spec=={'sha256':proposal_id,'proposal':item['proposal']} and c.digest(spec['proposal'])==proposal_id,'proposal export mismatch')
    cli(None,upgraded,'lab-synthesis','approve','--id',proposal_id,'--runs','3')
    run(None,upgraded,41,'--lab-synthesis')
    canary=cli(None,upgraded,'lab-synthesis','show','--id',proposal_id,read=True)
    require(canary['phase']=='canary_passed' and len(canary['runs'])==1,'canary not independently verified')
    cli(None,upgraded,'lab-synthesis','activate','--id',proposal_id)
    run(None,upgraded,43,'--lab-synthesis')
    item=cli(None,upgraded,'lab-synthesis','show','--id',proposal_id,read=True)
    require(item['phase']=='exhausted' and len(item['runs'])==3,'scope not consumed exactly')
    replays=[cli(None,upgraded,'lab-synthesis','replay','--goal',str(g),read=True) for g in item['runs']]
    require(all(x['independent_replay'] and x['digest']==proposal_id for x in replays),'CLI replay failed')
    cli(None,upgraded,'lab-synthesis','disable','--id',proposal_id)
    cli(None,upgraded,'lab-synthesis','retire','--id',proposal_id)
    with closing(Store(upgraded/'state.sqlite3')) as st:
        require(st.count()==43 and st.scheduler.counts()=={'succeeded':86},'K scheduler count')
        require(prefix_digest(st.db,count)==digest,'ledger prefix changed')
        for table,rows in old_rows.items():require(set(rows)<=set(records(st.db,table)),'old row changed: '+table)
        require(quotas==records(st.db,'inference_attempts'),'old quota row changed')
        require(invention.projects(st)[0]['status']=='replicated','E project lost')
        require(art.catalog(st,limit=50)==old_catalog,'J catalog changed')
        require(art.reuse(st,upgraded/'artifacts',artifact_id,selected['observation']['domain'])==old_manifest,'J artifact changed')
        require(st.audit()[0],st.audit()[1])
    require(artifacts.items()<=artifact_hashes(upgraded).items(),'old artifact bytes changed')
    archive_habitat(upgraded,root/'after');require(verify_snapshot(root/'after')[0],'new snapshot rejected')
    restored=restore_snapshot(root/'after',root/'restored')
    with closing(Store(restored/'state.sqlite3')) as st:
        require(st.audit()[0] and st.count()==43,'restored audit')
        require(k.lookup(st,proposal_id)['phase']=='retired','retired state lost')
        require(all(k.replay(st,g)['independent_replay'] for g in item['runs']),'restored replay failed')
        require(prefix_digest(st.db,count)==digest,'restored historical prefix changed')
        art.verify_exports(st,restored/'artifacts')
    report={'old_goals':40,'new_goals':43,'historical_events':count,'historical_family_signatures':len(prior),
        'old_rows':{t:len(v) for t,v in old_rows.items()},'old_artifacts':len(artifacts),'quota_rows':len(quotas),
        'proposal_digest':proposal_id,'review_fixtures':item['review']['report']['fixtures'],
        'review_mutations':item['review']['report']['mutations'],'canary_goal':item['runs'][0],
        'verified_composition_runs':len(item['runs']),'discovery_cases':sum(x['observation']['cases'] for x in replays),
        'hidden_cases':sum(x['observation']['cases'] for x in replays),'final_phase':'retired','restoration':'verified'}
    (root/'migration.json').write_text(json.dumps(report,indent=2)+'\n')
    (root/'proposal.json').write_text(json.dumps(spec,indent=2)+'\n')
    (root/'replays.json').write_text(json.dumps(replays,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--old',type=Path,required=True);p.add_argument('--root',type=Path,required=True)
    a=p.parse_args();exercise(a.old.resolve(),a.root.resolve())
