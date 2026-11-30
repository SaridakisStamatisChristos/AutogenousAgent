"""Actual hosted Docker discovery, holdout, replication, export and restored library."""
import argparse,ast,json
from contextlib import closing
from pathlib import Path
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
from autogenesis import software_invention as sw,invention_artifacts as art,invention_spaces as spaces
from autogenesis.coding import DockerSandbox
from autogenesis.store import Store
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from scripts.operation_endurance import require


def exercise(root):
    root.mkdir(parents=True,exist_ok=False);home=root/'habitat'
    p={'version':1,'seed':392181,'effort':3}
    cfg=Config(home=home,enable_coding=True,cognitive=True,knowledge=True,generalized_invention=True,
               max_experiments=1,daily_experiment_limit=1,interval_seconds=0)
    e=Autogenesis(cfg)
    try:
        require(e.sandbox_ready,'real Docker unavailable')
        a=e.store.agent('origin','generalist',1)
        gid=e.schedule_candidate(2,a,assemble('software_invention',p))
        for _ in range(30):
            e.cycle()
            if e.store.count('verified')==1 and not e.scheduler.active_count():break
        require(e.scheduler.counts()=={'succeeded':2},str(e.scheduler.counts()))
        require(e.store.audit()[0],e.store.audit()[1])
        project=art.project(e.store,gid);obs=project['observation'];rep=project['verification']['generalized_replication']
        require(project['exportable'] and sw.verified(p,obs,rep),'missing replicated isolated evidence')
        require(obs['selected']=='binary_index','unexpected discovery selection')
        require(any(not r['all_passed'] for r in obs['discovery']),'negative candidate missing')
        require(len({obs['discovery'][0]['input_sha256'],obs['holdout']['input_sha256'],rep['result']['input_sha256']})==3,'partition overlap')
        path=art.export(e.store,e.cfg.artifacts_dir,gid)
        manifest=art.reuse(e.store,e.cfg.artifacts_dir,path.name,'software_range_index',image_id=obs['environment']['image_id'])
        reuse=art.replay_artifact(e.store,e.cfg.artifacts_dir,path.name,'software_range_index',sandbox=e.sandbox,
                                 image_id=obs['environment']['image_id'],seed=p['seed']+1)
        require(reuse['replayed'],'fresh-seed isolated reuse failed')
        try:art.reuse(e.store,e.cfg.artifacts_dir,path.name,'software_range_index',image_id='sha256:'+'0'*64)
        except ValueError:pass
        else:raise RuntimeError('incompatible image reuse accepted')
        ast.parse((path/'test_library.py').read_text())
        source=(path/'library.py').read_text()
        # Run the exported source in the same pinned isolation image, never
        # import or execute the library on the host.
        sandbox,env=sw.pin(e.sandbox,obs['environment']['image_id'])
        cases=sw.cases(p,'holdout')+sw.cases(p,'replication')
        actual=sandbox.execute(source,cases)
        require(actual==[sw.reference(c) for c in cases],'exported library mismatch')
    finally:e.close()
    snapshot=archive_habitat(home,root/'snapshot')
    require(verify_snapshot(snapshot)[0],'snapshot verification')
    restored=restore_snapshot(snapshot,root/'restored')
    with closing(Store(restored/'state.sqlite3')) as store:
        require(store.audit()[0],'restored ledger')
        require(art.reuse(store,restored/'artifacts',path.name,'software_range_index',image_id=obs['environment']['image_id'])==manifest,'restored library manifest')
    # Demonstrate autonomous admission as well as an explicitly scheduled
    # software goal, under the same goal and task budgets.
    auto=Autogenesis(Config(home=root/'autonomous',enable_coding=True,cognitive=True,knowledge=True,
        generalized_invention=True,cognitive_max_steps=1,max_experiments=16,daily_experiment_limit=16,interval_seconds=0))
    try:
        for _ in range(240):
            auto.cycle()
            if auto.store.count()==16 and not auto.scheduler.active_count():break
        require(auto.store.count()==16 and auto.scheduler.counts()=={'succeeded':32},'autonomous invention work failed: '+str(auto.scheduler.counts()))
        auto_projects=art.catalog(auto.store,limit=50)
        domains={x['observation']['domain'] for x in auto_projects if x['status']=='verified'}
        require(domains==set((*spaces.DOMAINS,'software_range_index')),'autonomous domain coverage missing: '+str(domains))
        require(any(x['family']=='software_invention' and x['exportable'] for x in auto_projects),'autonomous software replication absent')
        require(auto.store.audit()[0],auto.store.audit()[1])
    finally:auto.close()
    report={'autonomous_goals':16,'autonomous_tasks':32,'autonomous_invention_domains':sorted(domains),'goal':gid,'source_sha256':obs['holdout']['source_sha256'],'artifact_id':path.name,'selected':obs['selected'],
            'discovery_candidates':[{k:r[k] for k in ('candidate','cases','all_passed','counterexamples')} for r in obs['discovery']],
            'holdout_cases':obs['holdout']['cases'],'replication_cases':rep['result']['cases'],
            'exported_library_replay_cases':len(cases),'fresh_seed_reuse_cases':reuse['record']['cases'],'environment':obs['environment'],'restoration':'verified'}
    (root/'docker-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({**report,'discovery_candidates':[{**x,'counterexamples':len(x['counterexamples'])} for x in report['discovery_candidates']]},indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True)
    a=p.parse_args();exercise(a.root.resolve())
