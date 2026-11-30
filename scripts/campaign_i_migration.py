"""Actual v1.2 -> v1.3 migration, project execution and archive/restore."""
from contextlib import closing
import argparse,inspect,json,random,sqlite3,subprocess,sys
from pathlib import Path
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.registry import REGISTRY,EXPANSION_FAMILIES
from autogenesis import director as d,director_graph as g,director_corpus as corpus
from scripts.campaign_g_migration import records,artifact_hashes
from scripts.operation_endurance import require,prefix_digest


def signatures():
    from autogenesis.brains import assemble
    from autogenesis.store import fingerprint
    from autogenesis.registry import REGISTRY
    import random
    return {f:{'candidate':assemble(f,p),'fingerprint':fingerprint(f,p)}
            for f,lab in REGISTRY.items() if f not in ('general_invention','software_invention','composed_lab') for p in (lab.sample(random.Random(1803)),)}


def run(cwd,home,limit,director=False):
    subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'run','--managed','--no-coding',
                    '--cognitive','--knowledge','--all-expansion-labs','--all-science-labs',
                    *(['--research-director'] if director else []),
                    '--max-experiments',str(limit),'--daily-limit','200','--cycles',str(10*limit+50)],
                   cwd=cwd,check=True,stdout=subprocess.DEVNULL,timeout=240)


def exercise(old,root):
    root.mkdir(parents=True,exist_ok=False)
    home=root/'habitat'
    prior=json.loads(subprocess.check_output([sys.executable,'-c','import json\n'+inspect.getsource(signatures)+'\nprint(json.dumps(signatures(),sort_keys=True))'],
                                               cwd=old,text=True))
    require(prior==signatures() and len(prior)==31,'existing family identity changed')
    run(old,home,80)
    subprocess.run([sys.executable,'-c',
        "from pathlib import Path; from autogenesis.store import Store; import sys; s=Store(Path(sys.argv[1])); "
        "i,why=s.reserve_inference(provider='gemini',model='simulated-old',now=1700000000,day_bucket='2023-11-14',reserved_tokens=123,day_limit=10,minute_limit=10,day_token_limit=10000,minute_token_limit=10000); "
        "assert i is not None and not why; s.finish_inference(i,'failed','simulated'); s.close()",
        str(home/'state.sqlite3')],cwd=old,check=True)
    with closing(sqlite3.connect(home/'state.sqlite3')) as db:
        require(db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]==80,'baseline goal count')
        require(db.execute("SELECT COUNT(*) FROM tasks WHERE state!='succeeded'").fetchone()[0]==0,'baseline unfinished')
        tables=('goals','tasks','task_dependencies','events','agents','knowledge_records','knowledge_terms','knowledge_hypotheses','knowledge_assessments')
        old_rows={t:records(db,t) for t in tables}
        quotas=records(db,'inference_attempts')
        require(len(quotas)==1,'simulated quota missing')
        count=len(old_rows['events']);digest=prefix_digest(db,count)
    artifacts=artifact_hashes(home)
    require(bool(artifacts),'old artifacts absent')
    archive_habitat(home,root/'before');require(verify_snapshot(root/'before')[0],'baseline snapshot')
    upgraded=root/'upgraded';restore_snapshot(root/'before',upgraded)
    run(None,upgraded,130,True)
    with closing(Store(upgraded/'state.sqlite3')) as s:
        require(s.count()==130 and s.scheduler.counts()=={'succeeded':260},f'upgrade tasks: {s.scheduler.counts()}')
        require(prefix_digest(s.db,count)==digest,'ledger prefix changed')
        for table,rows in old_rows.items():require(set(rows)<=set(records(s.db,table)),'historical row changed: '+table)
        require(quotas==records(s.db,'inference_attempts'),'quota changed')
        projects=g.projects(s,limit=50)
        completed=[p for p in projects if p['state']=='completed']
        require({p['data']['adapter'] for p in completed}==set(d.ADAPTERS),'missing completed cross-domain dataflow')
        doc=corpus.normalized({'title':'CI fixture','author':'AUTOGENESIS','license':'CC0-1.0',
            'version':'1','retrieved':'2026-11-30','kind':'full_text'},'Synthetic reference text.\n')
        sid=d.ingest(s,doc)
        h=d.scan(s,'hypothesis',limit=1)[0]['id']
        key=d.packet(s,'Structural test claim',[corpus.cite(doc,1,1)],[h])
        require(s.audit()[0],s.audit()[1])
        director_count=s.db.execute('SELECT COUNT(*) FROM director_records').fetchone()[0]
        all_director=records(s.db,'director_records')
    require(artifacts.items()<=artifact_hashes(upgraded).items(),'historical artifact changed')
    archive_habitat(upgraded,root/'after');require(verify_snapshot(root/'after')[0],'upgraded snapshot')
    restore_snapshot(root/'after',root/'restored')
    with closing(Store(root/'restored'/'state.sqlite3')) as s:
        require(s.audit()[0] and s.count()==130,'restored audit')
        require(records(s.db,'director_records')==all_director,'restored director records changed')
        require(d.get(s,'source',sid)==doc and d.get(s,'packet',key)['citations'][0]['source_id']==sid,'restored corpus missing')
        require(prefix_digest(s.db,count)==digest,'restored prefix changed')
    report={'old_goals':80,'new_goals':130,'historical_events':count,'historical_family_signatures':len(prior),
            'old_rows':{k:len(v) for k,v in old_rows.items()},'old_artifacts':len(artifacts),
            'quota_rows':len(quotas),'completed_cross_domain_projects':len(completed),
            'adapters':sorted({p['data']['adapter'] for p in completed}),'director_records':director_count,
            'restoration':'verified'}
    (root/'migration.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--old',type=Path,required=True);p.add_argument('--root',type=Path,required=True)
    a=p.parse_args();exercise(a.old.resolve(),a.root.resolve())
