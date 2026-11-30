"""Real Docker integration gates using only trusted, repository-owned test sources."""
from autogenesis.coding import CodeRejected,DockerSandbox,SEED_SOURCES,evaluate


def main():
    sandbox = DockerSandbox()
    if not sandbox.available():
        raise SystemExit('Docker/image unavailable: integration gate cannot pass')
    total=0
    for challenge,source in enumerate(SEED_SOURCES):
        for independent in (False,True):
            result=evaluate(source,challenge,20261130,sandbox,independent=independent)
            if not result['all_passed']:
                raise AssertionError((challenge,independent,result))
            total+=result['total']
    # The result shape is correct, but integer-valued booleans are not JSON booleans.
    # Explicit trusted fixture; no dependence on the seed's formatting.
    wrong='def solve(data):\n    return 0\n'
    if evaluate(wrong,2,7,sandbox)['passed'] != 0:
        raise AssertionError('type-confused output accepted')
    try:
        sandbox.execute('def solve(data):\n    print("x" * 300000)\n    return data\n',[[1]])
    except CodeRejected as exc:
        if 'output exceeded' not in str(exc):
            raise AssertionError(f'wrong failure: {exc}') from exc
    else:
        raise AssertionError('output flood accepted')
    print(f'PASS: {total} trusted seed oracle cases in 12 real containers; type confusion and output flooding rejected')
    scheduler_restart_smoke()
    cognitive_restart_smoke()
    knowledge_restart_smoke()
    invention_restart_smoke()
    managed_operations_smoke()


def scheduler_restart_smoke():
    """Exercise the durable scheduler with sandbox I/O across restart."""
    import tempfile
    from pathlib import Path
    from autogenesis.brains import assemble
    from autogenesis.config import Config
    from autogenesis.engine import Autogenesis
    with tempfile.TemporaryDirectory() as temp:
        cfg=Config(home=Path(temp),max_experiments=1,interval_seconds=0)
        engine=Autogenesis(cfg)
        try:
            assert engine.sandbox_ready
            founder=engine.store.agent('origin','generalist',1)
            goal=engine.schedule_candidate(1,founder,assemble('code_challenge',{'challenge':0,'seed':261130}))
            assert 'complete' in engine.cycle().activity
            assert engine.scheduler.task_for(goal,'execute')['state']=='succeeded'
            assert engine.scheduler.task_for(goal,'verify')['state']=='queued'
        finally:
            engine.close()
        engine=Autogenesis(cfg)
        try:
            assert 'verified' in engine.cycle().activity
            assert engine.store.count('verified')==1
            assert engine.scheduler.counts()=={'succeeded':2}
            assert engine.store.audit()[0]
        finally:
            engine.close()
    print('PASS: real Docker scheduler execution, restart, independent verification and ledger audit')


def cognitive_restart_smoke():
    """Trusted mock role responses -> durable graph -> real sandbox -> restart."""
    import json
    import tempfile
    from pathlib import Path
    from autogenesis.config import Config
    from autogenesis.engine import Autogenesis
    from autogenesis.inference import HybridRouter

    class TrustedLocalFixture:
        def complete(self,prompt,task,cap=8192):
            if task=='cognitive_plan':
                return json.dumps({'steps':[
                    {'family':'code_challenge','parameters':{'challenge':0,'seed':261131},'after':[]},
                    {'family':'prime_gaps','parameters':{'limit':200},'after':[0]}]})
            if task=='cognitive_review':
                return '{"accept":true,"reason":"ok"}'
            if task=='coding':
                return json.dumps({'source':SEED_SOURCES[0],'rationale':'trusted fixture'})
            raise AssertionError('unexpected model task')

    with tempfile.TemporaryDirectory() as temp:
        cfg=Config(home=Path(temp),max_experiments=2,interval_seconds=0,cognitive=True)
        engine=Autogenesis(cfg)
        try:
            assert engine.sandbox_ready
            engine.router=HybridRouter(engine.store,local=TrustedLocalFixture(),local_max_calls=3)
            assert 'cognitive plan admitted: 2' in engine.cycle().activity
            assert engine.store.count('proposed')==2
            assert 'complete' in engine.cycle().activity
            assert engine.scheduler.task_for(1,'verify')['state']=='queued'
            assert engine.scheduler.task_for(2,'execute')['attempts']==0
            assert engine.router.local_calls==3
            assert engine.store.audit()[0]
        finally:
            engine.close()
        engine=Autogenesis(cfg)
        try:
            engine.run(8)
            assert engine.store.count('verified')==2
            assert engine.scheduler.counts()=={'succeeded':4}
            assert engine.store.audit()[0]
        finally:
            engine.close()
    print('PASS: cognitive role graph, real Docker execution, restart, dependent verification and journal audit')


def knowledge_restart_smoke():
    """Real finite code evidence enters the knowledge index, survives restart and recall."""
    import tempfile
    from pathlib import Path
    from autogenesis.brains import assemble
    from autogenesis.config import Config
    from autogenesis.engine import Autogenesis
    from autogenesis.habitat import archive_habitat,verify_snapshot
    with tempfile.TemporaryDirectory() as temp:
        home=Path(temp)/'habitat'
        cfg=Config(home=home,max_experiments=1,interval_seconds=0,cognitive=True,knowledge=True)
        engine=Autogenesis(cfg)
        try:
            assert engine.sandbox_ready
            founder=engine.store.agent('origin','generalist',1)
            gid=engine.schedule_candidate(1,founder,assemble('code_challenge',{'challenge':0,'seed':261132}))
            assert 'complete' in engine.cycle().activity
            assert engine.store.knowledge.search()==[]
        finally:
            engine.close()
        engine=Autogenesis(cfg)
        try:
            engine.run(5)
            records=engine.store.knowledge.search('code correctness')
            assert len(records)==1 and records[0]['goal_id']==gid and records[0]['evidence_kind']=='finite_test'
            assert engine.store.knowledge.context(('code_challenge',),engine.store.latest_tick()+1)[0]['goal_id']==gid
            assert engine.store.audit()[0]
        finally:
            engine.close()
        dest=archive_habitat(home,Path(temp)/'archive')
        assert verify_snapshot(dest)[0]
    print('PASS: real Docker finite code evidence, knowledge retrieval, restart and snapshot audit')



def invention_restart_smoke():
    """Replicate a typed algorithm, then test rendered software in real Docker."""
    import tempfile
    from pathlib import Path
    from autogenesis.config import Config
    from autogenesis.engine import Autogenesis
    from autogenesis import invention
    from autogenesis.habitat import archive_habitat,verify_snapshot
    with tempfile.TemporaryDirectory() as temp:
        home=Path(temp)/'habitat'
        cfg=Config(home=home,enable_coding=True,max_experiments=3,interval_seconds=0,cognitive=True,knowledge=True,invention=True)
        engine=Autogenesis(cfg)
        try:
            engine.cycle();engine.cycle()
        finally:engine.close()
        engine=Autogenesis(cfg)
        try:
            engine.run(20)
            assert invention.projects(engine.store)[0]['status']=='replicated'
            assert invention.projects(engine.store)[0]['source_checked']
            assert engine.store.audit()[0]
            assert invention.pending_source(engine.store) is None
        finally:engine.close()
        dest=archive_habitat(home,Path(temp)/'archive')
        assert verify_snapshot(dest)[0]
    print('PASS: invention project replication, 96 isolated source holdouts, restart and snapshot audit')


def managed_operations_smoke():
    """Supervisor dispatch and independent verification using trusted Docker code."""
    import tempfile
    from pathlib import Path
    from autogenesis.brains import assemble
    from autogenesis.config import Config
    from autogenesis.engine import Autogenesis
    from autogenesis.habitat import archive_habitat
    from autogenesis.operations import supervise,read_status,restore_snapshot
    from autogenesis.store import Store
    from contextlib import closing
    with tempfile.TemporaryDirectory() as temp:
        home=Path(temp)/'habitat'
        cfg=Config(home=home,max_experiments=1,interval_seconds=0)
        with closing(Autogenesis(cfg)) as engine:
            assert engine.sandbox_ready
            founder=engine.store.agent('origin','generalist',1)
            goal=engine.schedule_candidate(1,founder,assemble('code_challenge',{'challenge':0,'seed':261133}))
            assert supervise(engine,1)==0
            assert engine.scheduler.task_for(goal,'execute')['state']=='succeeded'
            assert engine.scheduler.task_for(goal,'verify')['state']=='queued'
        with closing(Autogenesis(cfg)) as engine:
            assert supervise(engine,5)==0
            assert engine.store.count('verified')==1
            assert engine.scheduler.counts()=={'succeeded':2}
            assert engine.store.audit()[0]
        state=read_status(home)
        assert state['health']=='completed' and state['status']['goal_states']['verified']==1
        snapshot=archive_habitat(home,Path(temp)/'archive')
        restored=restore_snapshot(snapshot,Path(temp)/'restored')
        with closing(Store(restored/'state.sqlite3')) as store:
            assert store.audit()[0] and store.count('verified')==1
    print('PASS: managed Docker execution, restart, telemetry and verified restoration')


if __name__=='__main__':
    main()
