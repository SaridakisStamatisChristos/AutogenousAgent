"""Exercise the actual installed v2 package outside the checkout."""
from contextlib import closing
import argparse,json,sys
from pathlib import Path
import autogenesis
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis import portfolio as p,lab_synthesis as k,director_graph as g,invention,invention_artifacts as art
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store


def require(condition,message):
    if not condition:raise RuntimeError(message)


def until(e,predicate,cycles=1000):
    for _ in range(cycles):
        e.cycle()
        if predicate():return
    raise RuntimeError('installed engine did not reach acceptance: '+str(e.store.counts_by_family()))


def exercise(root,installed,software=False):
    require(autogenesis.__version__=='3.0.0','incorrect installed version')
    require(Path(autogenesis.__file__).resolve().is_relative_to(installed.resolve()),'source checkout shadowed installation')
    root.mkdir(parents=True,exist_ok=False);home=root/'habitat'
    names=('prime_gaps','graph_invariants','knapsack','cellular_automaton','sampling_estimator',
           'algorithm_invention','general_invention','composed_lab')+(('software_invention',) if software else ())
    prof=p.Portfolio('installed_release',tuple(p.Rule(f,3 if f in ('general_invention','software_invention') else 1,None) for f in names),True,'adaptive_v1')
    def start(limit):
        return Autogenesis(p.apply(Config(home=home,enable_coding=software,max_experiments=limit,daily_experiment_limit=100,interval_seconds=0),prof))
    e=start(1)
    try:
        if software:require(e.sandbox_ready,'installed Docker unavailable')
        e.cycle();item=k.catalog(e.store)[0];key=item['digest'];require(item['phase']=='reviewed','proposal not reviewed')
        k.approve(e.store,key,2)
        until(e,lambda:k.view(e.store,k.lookup(e.store,key))['phase']=='canary_passed')
        k.operator_action(e.store,key,'activate')
    finally:e.close()
    e=start(80)
    try:
        until(e,lambda:e.store.count()==80 and not e.scheduler.active_count())
        counts_now=e.store.scheduler.counts()
        if counts_now!={'succeeded':160}:
            failures=[dict(row) for row in e.store.db.execute("SELECT id,goal_id,stage,status FROM tasks WHERE status!='succeeded' ORDER BY id LIMIT 20")]
            print(json.dumps({'failed_task_counts':counts_now,'failed_task_rows':failures},allow_nan=False),flush=True)
        require(counts_now=={'succeeded':160},'installed tasks not complete: '+str(counts_now))
        complete=[x for x in g.projects(e.store,limit=50) if x['state']=='completed']
        require(bool(complete),'installed cross-domain project absent')
        require(any(x['status']=='replicated' for x in invention.projects(e.store,limit=50)),'installed E replication missing')
        domains=set(r[0] for r in e.store.db.execute("SELECT DISTINCT json_extract(parameters_json,'$.domain') FROM goals WHERE family='general_invention' AND status='verified'"))
        require(domains=={0,1,2,3},'installed J domain coverage')
        item=k.view(e.store,k.lookup(e.store,key));require(item['phase']=='exhausted' and len(item['runs'])==2,'installed K scope')
        require(all(k.replay(e.store,gid)['independent_replay'] for gid in item['runs']),'installed K replay')
        catalog=art.catalog(e.store,limit=50)
        if software:
            candidate=next(x for x in catalog if x['family']=='software_invention' and x['exportable'])
            path=art.export(e.store,e.cfg.artifacts_dir,candidate['goal_id'])
            env=candidate['observation']['environment']
            report=art.replay_artifact(e.store,e.cfg.artifacts_dir,path.name,'software_range_index',
                 sandbox=e.sandbox,image_id=env['image_id'],seed=(candidate['parameters']['seed']+1)%1000000)
            require(report['replayed'],'installed isolated artifact reuse failed')
        else:
            candidate=next(x for x in catalog if x['family']=='general_invention' and x['exportable'])
            path=art.export(e.store,e.cfg.artifacts_dir,candidate['goal_id'])
            require(art.replay_artifact(e.store,e.cfg.artifacts_dir,path.name,candidate['observation']['domain'])['replayed'],'installed recipe replay failed')
        k.operator_action(e.store,key,'disable');k.operator_action(e.store,key,'retire')
        require(e.store.audit()[0],e.store.audit()[1])
        counts=e.store.counts_by_family()
    finally:e.close()
    snap=archive_habitat(home,root/'snapshot');require(verify_snapshot(snap)[0],'installed archive')
    restored=restore_snapshot(snap,root/'restored')
    with closing(Store(restored/'state.sqlite3')) as s:
        require(s.audit()[0] and s.count()==80,'installed restore')
        art.verify_exports(s,restored/'artifacts')
    result={'version':autogenesis.__version__,'installed_path':str(autogenesis.__file__),'goals':80,'tasks':160,
        'families':counts,'cross_domain_projects':len(complete),'composition_runs':2,'invention_domains':sorted(domains),
        'real_docker':software,'artifact_id':path.name,'restoration':'verified'}
    (root/'installed.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',required=True,type=Path)
    parser.add_argument('--installed',required=True,type=Path);parser.add_argument('--software',action='store_true')
    a=parser.parse_args();exercise(a.root.resolve(),a.installed.resolve(),a.software)
