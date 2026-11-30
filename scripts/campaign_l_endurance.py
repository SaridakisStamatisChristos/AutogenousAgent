"""Unified operator-approved offline research, resource observation and actual restarts."""
from contextlib import closing
import argparse,json,platform,subprocess,sys,time
from pathlib import Path
from autogenesis import portfolio as p,lab_synthesis as k,director_graph as g,invention,invention_artifacts as art
from autogenesis.registry import REGISTRY,EXPANSION_FAMILIES
from autogenesis.store import Store,canon
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import read_status,restore_snapshot
from scripts.operation_endurance import require,prefix_digest


def cli(home,*args,read=False,timeout=600):
    cmd=[sys.executable,'-m','autogenesis','--home',str(home),*args]
    if read:return json.loads(subprocess.check_output(cmd,text=True,timeout=timeout))
    subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,timeout=timeout)


def bytes_total(path):
    return sum(f.stat().st_size for f in path.rglob('*') if f.is_file() and not f.is_symlink())


def run(home,profile,limit,daily,cycles):
    cli(home,'run','--managed','--no-coding','--profile',str(profile),'--interval','0',
        '--max-experiments',str(limit),'--daily-limit',str(daily),'--cycles',str(cycles))


def exercise(root,goals,rounds):
    require(1000<=goals<=5000 and 4<=rounds<=12,'release endurance bounds')
    root.mkdir(parents=True,exist_ok=False);home=root/'habitat'
    prof=p.example();profile=root/'profile.json';profile.write_text(canon(prof.as_dict()))
    # Explicit fixture approval, not automatic engine authority.
    run(home,profile,1,goals,1)
    item=cli(home,'lab-synthesis','list',read=True)[0];key=item['digest']
    require(item['phase']=='reviewed' and item['runs']==[],'inert proposal missing')
    cli(home,'lab-synthesis','approve','--id',key,'--runs','3')
    run(home,profile,1,goals,40)
    require(cli(home,'lab-synthesis','show','--id',key,read=True)['phase']=='canary_passed','canary not verified')
    cli(home,'lab-synthesis','activate','--id',key)
    samples=[];previous_count=0;previous_hash=prefix_digest_empty()
    for i in range(1,rounds+1):
        target=goals*i//rounds;started=time.monotonic()
        run(home,profile,target,goals,10*target+100)
        wall=time.monotonic()-started;state=read_status(home)
        require(state['health']=='completed','process not completed')
        status=state['status'];resources=status['resource_observations']
        require(status['portfolio']['sha256']==prof.digest,'profile identity mismatch')
        require(resources['pending_boundary_peak']<=status['pending_limit'],'queue capacity exceeded')
        with closing(Store(home/'state.sqlite3')) as s:
            require(s.count()==target,'goal count mismatch: '+str(s.count()))
            require(s.scheduler.counts()=={'succeeded':2*target},'task state mismatch: '+str(s.scheduler.counts()))
            require(prefix_digest(s.db,previous_count)==previous_hash,'historical ledger prefix changed')
            t=time.perf_counter();ok,reason=s.audit();audit_seconds=time.perf_counter()-t;require(ok,reason)
            previous_count=s.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
            previous_hash=prefix_digest(s.db,previous_count)
            require(s.db.execute('PRAGMA integrity_check').fetchone()[0]=='ok','SQLite integrity')
            samples.append({'goals':target,'events':previous_count,'wall_seconds':wall,'audit_seconds':audit_seconds,
                'peak_rss_bytes':status['peak_rss_bytes'],'owner_cpu_seconds':status['process_cpu_seconds'],
                'disk_free_bytes':status['disk_free_bytes'],'habitat_bytes':bytes_total(home),'resources':resources})
    with closing(Store(home/'state.sqlite3')) as s:
        counts=s.counts_by_family();required={r.family for r in prof.rules}
        require(required<=set(counts),'missing portfolio coverage: '+str(required-set(counts)))
        complete=[]
        # Page complete projects; don't truncate the acceptance check at a dashboard cap.
        after=0
        while True:
            page=g.projects(s,after=after,limit=50)
            if not page:break
            complete.extend(x for x in page if x['state']=='completed')
            after=int(page[-1]['data']['source'])
            if len(page)<50:break
        from autogenesis.director_types import ADAPTERS
        require({x['data']['adapter'] for x in complete}==set(ADAPTERS),'cross-domain adapter coverage')
        j_domains=dict(s.db.execute("SELECT json_extract(parameters_json,'$.domain'),COUNT(*) FROM goals WHERE family='general_invention' AND status='verified' GROUP BY 1"))
        require(set(j_domains)=={0,1,2,3},'J domain coverage')
        item=k.lookup(s,key);require(k.view(s,item)['phase']=='exhausted' and len(item['runs'])==3,'controlled scope mismatch')
        require(all(k.replay(s,gid)['independent_replay'] for gid in item['runs']),'composition replay failure')
        require(any(x['status']=='replicated' for x in invention.projects(s,limit=50)),'E replication absent')
        for d in range(4):
            candidate=next(x for x in art.catalog(s,domain=__import__('autogenesis.invention_spaces',fromlist=['DOMAINS']).DOMAINS[d],limit=50) if x['exportable'])
            art.export(s,home/'artifacts',candidate['goal_id'])
        states={key:s.count(key) for key in ('verified','evidence_checked','rejected','blocked','needs_verification')}
        method_counts={}
        for f,n in counts.items():
            method=REGISTRY[f].method_class
            method_counts[method]=method_counts.get(method,0)+n
        quota=s.db.execute('SELECT COUNT(*) FROM inference_attempts').fetchone()[0]
        require(quota==0,'unexpected offline inference')
        hypotheses=s.db.execute("SELECT COUNT(*) FROM director_records WHERE kind='hypothesis'").fetchone()[0]
        counterexamples=s.db.execute("SELECT COUNT(*) FROM director_records WHERE kind='assessment' AND json_extract(payload,'$.verdict')='counterexample'").fetchone()[0]
        improvements=s.db.execute("SELECT COUNT(*) FROM goals WHERE family='general_invention' AND status='verified' AND json_extract(result_json,'$.observations.acceptance')='replicated_improvement'").fetchone()[0]
    cli(home,'lab-synthesis','disable','--id',key)
    cli(home,'lab-synthesis','retire','--id',key)
    with closing(Store(home/'state.sqlite3')) as s:
        final_events=s.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
        final_hash=prefix_digest(s.db,final_events)
        require(s.audit()[0],s.audit()[1])
    start=time.perf_counter();snap=archive_habitat(home,root/'snapshot');archive_seconds=time.perf_counter()-start
    start=time.perf_counter();require(verify_snapshot(snap)[0],'snapshot verification');verify_seconds=time.perf_counter()-start
    start=time.perf_counter();restored=restore_snapshot(snap,root/'restored');restore_seconds=time.perf_counter()-start
    with closing(Store(restored/'state.sqlite3')) as s:
        require(s.count()==goals and prefix_digest(s.db,final_events)==final_hash,'restored ledger mismatch')
        require(s.audit()[0],s.audit()[1]);art.verify_exports(s,restored/'artifacts')
        require(k.lookup(s,key)['phase']=='retired','retired state missing')
    result={'python':platform.python_version(),'platform':platform.platform(),'profile_sha256':prof.digest,
        'goals':goals,'tasks':2*goals,'process_runs':rounds+2,'endurance_rounds':rounds,'restarts':rounds+1,
        'events':final_events,'states':states,'families':counts,'method_counts':method_counts,'samples':samples,
        'cross_domain_completed':len(complete),'cross_domain_adapters':sorted({x['data']['adapter'] for x in complete}),
        'generalized_invention_domains':j_domains,'composed_lab_runs':3,'director_hypotheses':hypotheses,
        'director_counterexamples':counterexamples,'replicated_algorithm_improvements':improvements,
        'archive_seconds':archive_seconds,'verify_seconds':verify_seconds,'restore_seconds':restore_seconds,
        'archive_bytes':bytes_total(snap),'restore':'verified','offline_inference_attempts':quota}
    (root/'endurance.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({**result,'samples':[{k:v for k,v in sample.items() if k!='resources'} for sample in samples]},indent=2))
    return result


def prefix_digest_empty():
    from hashlib import sha256
    return sha256().hexdigest()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--goals',type=int,default=1000);parser.add_argument('--rounds',type=int,default=5)
    a=parser.parse_args();exercise(a.root.resolve(),a.goals,a.rounds)
