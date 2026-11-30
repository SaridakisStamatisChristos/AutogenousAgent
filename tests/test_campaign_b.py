"""Campaign B adversarial gates: actual engine dispatch and durable task graph."""
import contextlib
import io
import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from autogenesis.brains import assemble
from autogenesis.coding import SandboxUnavailable, reference
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot,digest_file
from autogenesis.store import Store


class CampaignB(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.home=self.root/'habitat'

    def engine(self,**kwargs):
        kwargs.setdefault('enable_coding',False)
        e=Autogenesis(Config(home=self.home,interval_seconds=0,**kwargs))
        self.addCleanup(e.close)
        return e

    def founder(self,e):
        return e.store.role_id('generalist') or e.store.agent('origin','generalist',1)

    def schedule(self,e,n=150,deps=(),family='prime_gaps',params=None):
        gid=e.schedule_candidate(e.store.latest_tick()+1,self.founder(e),assemble(family,params or {'limit':n}),dependencies=deps)
        return gid,e.scheduler.task_for(gid,'verify')['id']

    def claim(self,e,stage='execute',now=None):
        return e.scheduler.claim(stage,e.store.latest_tick()+1,time.time() if now is None else now,families=('prime_gaps','code_challenge','deep_research'))

    def test_graph_gate_requires_verified_prerequisite(self):
        e=self.engine();g1,v1=self.schedule(e);g2,_=self.schedule(e,151,(v1,))
        self.assertIsNone(self.claim(e,'verify'))
        a=self.claim(e);self.assertEqual(a.goal_id,g1)
        self.assertIsNone(self.claim(e))
        e._execute_task(a,2)
        self.assertIsNone(self.claim(e))
        self.assertEqual(e._verify_one(3,self.founder(e)),'verified')
        b=self.claim(e);self.assertEqual(b.goal_id,g2);e._execute_task(b,4)
        self.assertEqual(e._verify_one(5,self.founder(e)),'verified')
        self.assertEqual(e.scheduler.counts(),{'succeeded':4})
        self.assertTrue(e.store.audit()[0])

    def test_failed_prerequisite_cancels_descendants_not_independent_branch(self):
        e=self.engine();g1,v1=self.schedule(e);g2,v2=self.schedule(e,151,(v1,));g3,_=self.schedule(e,152,(v2,));g4,_=self.schedule(e,153)
        a=self.claim(e);self.assertEqual(a.goal_id,g1)
        with patch.object(e,'_run_extended_lab',side_effect=ValueError('bad output')):e._execute_task(a,2)
        for _ in range(5):e.scheduler.cancel_failed_dependencies(3)
        self.assertEqual(e.scheduler.task_for(g2,'execute')['state'],'cancelled')
        self.assertEqual(e.scheduler.task_for(g3,'verify')['state'],'cancelled')
        b=self.claim(e);self.assertEqual(b.goal_id,g4);e._execute_task(b,4)
        self.assertTrue(e.store.audit()[0])

    def test_admission_is_atomic_on_invalid_dependency(self):
        e=self.engine();self.founder(e)
        before=e.store.count()
        for bad in ((999,), (True,), (1,1),tuple(range(33))):
            with self.subTest(bad=bad),self.assertRaises((ValueError,RuntimeError)):
                self.schedule(e,deps=bad)
            self.assertEqual(e.store.count(),before)
        self.assertEqual(e.scheduler.active_count(),0)
        self.assertTrue(e.store.audit()[0])

    def test_dependency_must_be_verification_task(self):
        e=self.engine();g1,_=self.schedule(e)
        with self.assertRaises(ValueError):self.schedule(e,151,(e.scheduler.task_for(g1,'execute')['id'],))
        self.assertEqual(e.store.count(),1)

    def test_retry_backoff_attempt_budget_and_stale_completion(self):
        e=self.engine(task_max_attempts=2);g,_=self.schedule(e)
        t=self.claim(e,now=100);self.assertTrue(e.scheduler.retry(t,2,100,reason='transient'))
        self.assertIsNone(self.claim(e,now=101.99))
        t2=self.claim(e,now=102);self.assertEqual(t2.attempt,2)
        with e.store.atomic(),self.assertRaisesRegex(RuntimeError,'stale'):
            e.scheduler.finish(t,3,success=False)
        self.assertFalse(e.scheduler.retry(t2,3,102,reason='transient'))
        self.assertEqual(e.scheduler.task_for(g,'execute')['state'],'failed')
        self.assertEqual(e.scheduler.task_for(g,'verify')['state'],'cancelled')
        self.assertIsNone(self.claim(e,now=10000))
        self.assertTrue(e.store.audit()[0])

    def test_completion_and_goal_state_atomic_on_injected_error(self):
        e=self.engine();g,_=self.schedule(e);t=self.claim(e)
        with patch.object(e.scheduler,'finish',side_effect=OSError('commit failure')),self.assertRaises(OSError):e._execute_task(t,3)
        self.assertEqual(e.scheduler.task_for(g,'execute')['state'],'running')
        self.assertEqual(e.store.latest()[0]['status'],'running')
        self.assertIsNone(e.store.latest()[0]['result_json'])
        self.assertTrue(e.store.audit()[0])

    def test_completion_requires_matching_goal_transition(self):
        e=self.engine();self.schedule(e);t=self.claim(e)
        with self.assertRaisesRegex(RuntimeError,'requires goal transaction'):e.scheduler.finish(t,2,success=True)
        with e.store.atomic(),self.assertRaisesRegex(RuntimeError,'matching goal state'):e.scheduler.finish(t,2,success=True)
        self.assertTrue(e.store.audit()[0])

    def test_real_process_exit_retries_same_goal(self):
        code='''from pathlib import Path
import os,sys,time
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False))
a=e.store.agent('origin','generalist',1)
g=e.schedule_candidate(1,a,assemble('prime_gaps',{'limit':150}))
e.scheduler.claim('execute',2,time.time(),families=('prime_gaps',))
os._exit(37)
'''
        child=subprocess.run([sys.executable,'-c',code,str(self.home)],capture_output=True,timeout=15)
        self.assertEqual(child.returncode,37,child.stderr)
        e=self.engine();row=e.scheduler.task_for(1,'execute')
        self.assertEqual(row['state'],'retry');self.assertEqual(row['attempts'],1)
        t=self.claim(e,now=row['ready_at']);e._execute_task(t,4)
        self.assertEqual(e._verify_one(5,self.founder(e)),'verified')
        self.assertEqual(e.store.count(),1);self.assertTrue(e.store.audit()[0])

    def test_real_process_exit_after_verification_claim_replays_only_verifier(self):
        code='''from pathlib import Path
import os,sys,time
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False))
a=e.store.agent('origin','generalist',1)
g=e.schedule_candidate(1,a,assemble('prime_gaps',{'limit':150}))
t=e.scheduler.claim('execute',2,time.time(),families=('prime_gaps',));e._execute_task(t,2)
e.scheduler.claim('verify',3,time.time(),families=('prime_gaps',))
os._exit(39)
'''
        child=subprocess.run([sys.executable,'-c',code,str(self.home)],capture_output=True,timeout=15)
        self.assertEqual(child.returncode,39,child.stderr)
        e=self.engine();row=e.scheduler.task_for(1,'verify')
        self.assertEqual(row['state'],'retry');self.assertEqual(e.scheduler.task_for(1,'execute')['attempts'],1)
        with patch('autogenesis.engine.time.time',return_value=row['ready_at']):self.assertEqual(e._verify_one(5,self.founder(e)),'verified')
        self.assertEqual(e.scheduler.task_for(1,'verify')['attempts'],2)
        self.assertTrue(e.store.audit()[0])

    def test_coding_retry_reuses_sealed_source_without_model_call(self):
        e=self.engine(enable_coding=True,coding_proposals_without_sandbox=True);e.sandbox_ready=True
        g,_=self.schedule(e,family='code_challenge',params={'challenge':0,'seed':17})
        t=self.claim(e)
        class Unavailable:
            def execute(self,*args):raise SandboxUnavailable('offline')
        e.sandbox=Unavailable()
        with patch.object(e,'_complete',return_value=(None,'seed')) as model:
            self.assertIn('retry scheduled',e._execute_task(t,2).activity);self.assertEqual(model.call_count,1)
        original=(self.home/f'artifacts/coding/{g}/candidate.py').read_bytes()
        row=e.scheduler.task_for(g,'execute');self.assertIsNotNone(row['checkpoint_json'])
        class Available:
            def execute(self,source,inputs):return [reference(0,x) for x in inputs]
        e.sandbox=Available();e.sandbox_ready=True
        t2=self.claim(e,now=row['ready_at'])
        with patch.object(e,'_complete',side_effect=AssertionError('must not regenerate')):
            self.assertIn('complete',e._execute_task(t2,4).activity)
        self.assertEqual((self.home/f'artifacts/coding/{g}/candidate.py').read_bytes(),original)
        self.assertEqual(e._verify_one(5,self.founder(e)),'verified')
        self.assertTrue(e.store.audit()[0])

    def test_unsealed_artifact_is_not_overwritten_after_crash(self):
        # Simulate the cut between file creation and durable checkpoint.
        e=Autogenesis(Config(home=self.home,enable_coding=False));g,_=self.schedule(e,family='code_challenge',params={'challenge':0,'seed':1});self.claim(e)
        folder=self.home/f'artifacts/coding/{g}';folder.mkdir(parents=True);file=folder/'candidate.py';file.write_text('partial')
        e.close();e=self.engine()
        self.assertEqual(e.scheduler.task_for(g,'execute')['state'],'failed')
        self.assertEqual(file.read_text(),'partial');self.assertTrue(e.store.audit()[0])

    def test_capability_filter_and_backpressure(self):
        e=self.engine(max_pending_tasks=4);g,_=self.schedule(e,family='code_challenge',params={'challenge':0,'seed':1});h,_=self.schedule(e,151)
        with self.assertRaisesRegex(RuntimeError,'capacity'):self.schedule(e,152)
        self.assertEqual(e.scheduler.active_count(),4)
        self.assertIn('complete',e.cycle().activity)
        self.assertEqual(e.scheduler.task_for(h,'execute')['state'],'succeeded')
        self.assertEqual(e.scheduler.task_for(g,'execute')['attempts'],0)
        self.assertTrue(e.store.audit()[0])

    def test_no_capability_proposal_flood(self):
        e=self.engine(enable_coding=True,coding_proposals_without_sandbox=True,max_pending_tasks=8);e.sandbox_ready=False
        code=assemble('code_challenge',{'challenge':0,'seed':1})
        with patch.object(e.generator,'choose',return_value=(code,1.0)):e.cycle()
        seen=[];original=e.generator.choose
        def choose(*args,**kwargs):seen.append(kwargs['families']);return original(*args,**kwargs)
        with patch.object(e.generator,'choose',side_effect=choose):e.cycle()
        self.assertNotIn('code_challenge',seen[0]);self.assertEqual(e.scheduler.active_family('code_challenge'),2)

    def test_budget_boundary_drains_admitted_tasks(self):
        e=self.engine(max_experiments=1);g,_=self.schedule(e)
        with self.assertRaisesRegex(RuntimeError,'budget'):self.schedule(e,151)
        self.assertIn('complete',e.cycle().activity)
        self.assertIn('verification-only',e.cycle().activity)
        self.assertIn('halt:',e.cycle().activity)
        self.assertEqual(e.store.count('verified'),1)

    def test_task_and_edge_tampering_detected_before_dispatch(self):
        e=self.engine();g,v=self.schedule(e);g2,_=self.schedule(e,151,(v,))
        tid=e.scheduler.task_for(g2,'execute')['id']
        e.store.db.execute('DELETE FROM task_dependencies WHERE task_id=?',(tid,));e.store.db.commit()
        self.assertFalse(e.store.audit()[0]);t=self.claim(e);e._execute_task(t,2)
        with self.assertRaisesRegex(RuntimeError,'task state mismatch'):self.claim(e)

    def test_task_deletion_detected_even_if_edges_deleted(self):
        e=self.engine();self.schedule(e)
        e.store.db.execute('DELETE FROM task_dependencies');e.store.db.execute('DELETE FROM tasks');e.store.db.commit()
        self.assertFalse(e.store.audit()[0])

    def test_scheduler_migration_preserves_legacy_goal_and_event_hashes(self):
        with patch('autogenesis.scheduler.Scheduler',return_value=None):
            with contextlib.closing(Store(self.home/'state.sqlite3')) as old:
                a=old.agent('legacy','generalist',1);old.add_goal(1,a,assemble('prime_gaps',{'limit':150}))
                events=[tuple(r) for r in old.db.execute('SELECT seq,hash FROM events ORDER BY seq')]
        with contextlib.closing(Store(self.home/'state.sqlite3')) as new:
            self.assertEqual(new.db.execute('PRAGMA user_version').fetchone()[0],2)
            self.assertEqual([tuple(r) for r in new.db.execute('SELECT seq,hash FROM events ORDER BY seq LIMIT ?',(len(events),))],events)
            self.assertEqual(new.count(),1);self.assertEqual(new.scheduler.active_count(),0)
            self.assertTrue(new.audit()[0])

    def test_scheduler_migration_rolls_back_on_baseline_failure(self):
        with patch('autogenesis.scheduler.Scheduler',return_value=None):
            Store(self.home/'state.sqlite3').close()
        original=Store.event
        def fail(store,tick,kind,*args,**kwargs):
            if kind=='scheduler_baseline':raise OSError('injected')
            return original(store,tick,kind,*args,**kwargs)
        with patch.object(Store,'event',fail),self.assertRaises(OSError):Store(self.home/'state.sqlite3')
        with contextlib.closing(sqlite3.connect(self.home/'state.sqlite3')) as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0],1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='tasks'").fetchone())
        with contextlib.closing(Store(self.home/'state.sqlite3')) as new:self.assertTrue(new.audit()[0])

    def test_missing_scheduler_baseline_is_not_recreated(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as s:
            s.db.execute('DROP TABLE task_dependencies');s.db.execute('DROP TABLE tasks');s.db.commit()
        with self.assertRaisesRegex(RuntimeError,'schema or baseline missing'):Store(self.home/'state.sqlite3')

    def test_pending_snapshot_preserves_graph(self):
        e=Autogenesis(Config(home=self.home,enable_coding=False));g,v=self.schedule(e);self.schedule(e,151,(v,));e.close()
        dest=archive_habitat(self.home,self.root/'archive')
        self.assertTrue(verify_snapshot(dest)[0])
        with contextlib.closing(Store(dest/'state.sqlite3')) as s:self.assertEqual(s.scheduler.active_count(),4)

    def test_random_dag_against_independent_topological_oracle(self):
        e=self.engine(max_pending_tasks=128,daily_experiment_limit=100)
        rng=random.Random(92031);gids=[];verify_ids=[];graph={}
        for i in range(40):
            parents=rng.sample(gids,min(len(gids),rng.randrange(4)))
            gid,vid=self.schedule(e,200+i,tuple(verify_ids[gids.index(p)] for p in parents));gids.append(gid);verify_ids.append(vid);graph[gid]=set(parents)
        done=set();seen=set()
        for _ in range(40):
            ready=sorted(g for g in gids if g not in seen and graph[g]<=done)
            task=self.claim(e);self.assertEqual(task.goal_id,ready[0]);seen.add(task.goal_id)
            e._execute_task(task,3);self.assertEqual(e._verify_one(4,self.founder(e)),'verified');done.add(task.goal_id)
        self.assertEqual(done,set(gids));self.assertEqual(e.scheduler.counts(),{'succeeded':80});self.assertTrue(e.store.audit()[0])

    def test_legacy_verification_not_starved_by_managed_queue(self):
        from autogenesis.labs import run
        e=self.engine();a=self.founder(e)
        legacy=e.store.add_goal(1,a,assemble('prime_gaps',{'limit':149}))
        e.store.update_goal(legacy,'needs_verification',result=run('prime_gaps',{'limit':149}).as_dict())
        gid,_=self.schedule(e);t=self.claim(e);e._execute_task(t,2)
        self.assertEqual(e._verify_one(3,a),'verified')
        self.assertEqual(e.store.db.execute('SELECT status FROM goals WHERE id=?',(legacy,)).fetchone()[0],'verified')
        self.assertEqual(e.scheduler.task_for(gid,'verify')['state'],'queued')
        self.assertEqual(e._verify_one(4,a),'verified')
        self.assertTrue(e.store.audit()[0])

    def test_queue_pages_no_duplicates_and_cli(self):
        from autogenesis.cli import main
        e=self.engine();g,v=self.schedule(e);self.schedule(e,151,(v,));rows=e.scheduler.page(limit=2)
        second=e.scheduler.page(after=rows[-1]['id'],limit=2)
        self.assertEqual([x['id'] for x in rows+second],[1,2,3,4])
        self.assertEqual(second[0]['dependencies'],[v])
        with self.assertRaises(ValueError):e.scheduler.page(limit=201)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(main(['--home',str(self.home),'queue','--limit','2']),0)
        self.assertEqual(json.loads(out.getvalue())['next_after'],2)

    def test_sealed_retry_checkpoint_archive_rejects_rehashed_tamper(self):
        e=Autogenesis(Config(home=self.home,enable_coding=True,coding_proposals_without_sandbox=True));e.sandbox_ready=False
        code=assemble('code_challenge',{'challenge':0,'seed':2})
        with patch.object(e.generator,'choose',return_value=(code,1.0)):e.cycle()
        self.assertEqual(e.scheduler.task_for(1,'execute')['state'],'retry');e.close()
        dest=archive_habitat(self.home,self.root/'archive')
        self.assertTrue(verify_snapshot(dest)[0])
        p=dest/'artifacts/coding/1/candidate.py';p.write_text('def solve(data): return 999\n')
        manifest=json.loads((dest/'manifest.json').read_text());manifest['files'][p.relative_to(dest).as_posix()]=digest_file(p)
        (dest/'manifest.json').write_text(json.dumps(manifest))
        self.assertFalse(verify_snapshot(dest)[0])

    def test_verifier_transient_retries_preserve_producer_result(self):
        e=self.engine(enable_coding=True,task_max_attempts=2);e.sandbox_ready=True
        class Available:
            def execute(self,source,inputs):return [reference(0,x) for x in inputs]
        e.sandbox=Available();gid,_=self.schedule(e,family='code_challenge',params={'challenge':0,'seed':17});e._execute_task(self.claim(e),2)
        result=e.store.latest()[0]['result_json']
        class Unavailable:
            def execute(self,*args):raise SandboxUnavailable('offline')
        e.sandbox=Unavailable();self.assertEqual(e._verify_one(3,self.founder(e)),'deferred')
        self.assertEqual(e.scheduler.task_for(gid,'verify')['state'],'retry')
        self.assertEqual(e.store.latest()[0]['result_json'],result)
        e.sandbox_ready=True;e.sandbox=Available();deadline=e.scheduler.task_for(gid,'verify')['ready_at']
        with patch('autogenesis.engine.time.time',return_value=deadline):self.assertEqual(e._verify_one(4,self.founder(e)),'verified')
        self.assertEqual(e.store.latest()[0]['result_json'],result);self.assertEqual(e.scheduler.task_for(gid,'execute')['attempts'],1)
        self.assertTrue(e.store.audit()[0])

    def test_stale_dispatch_has_no_lab_side_effect(self):
        e=self.engine();self.schedule(e);t=self.claim(e)
        e.scheduler.retry(t,2,100,reason='test retry')
        with patch.object(e,'_run_extended_lab') as lab,self.assertRaisesRegex(RuntimeError,'stale'):
            e._execute_task(t,3)
        lab.assert_not_called()

    def test_source_checkpoint_cannot_be_attached_to_numeric_task(self):
        e=self.engine();self.schedule(e);t=self.claim(e)
        with self.assertRaises(ValueError):e.scheduler.checkpoint(t,2,{'sha256':'0'*64,'origin':'test'})
        self.assertTrue(e.store.audit()[0])

    def test_real_docker_scheduler_fixture_with_mocked_transport(self):
        from scripts.docker_smoke import scheduler_restart_smoke
        from autogenesis.coding import DockerSandbox
        with patch.object(DockerSandbox,'available',return_value=True), patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[reference(0,x) for x in inputs]) as execute, contextlib.redirect_stdout(io.StringIO()):
            scheduler_restart_smoke()
        self.assertEqual(execute.call_count,2)

    def test_invalid_resource_configuration(self):
        for n in (False,0,1,4097,3.5):
            with self.subTest(n=n),self.assertRaises(ValueError):Config(home=self.home,max_pending_tasks=n)
        for n in (False,0,11,2.5):
            with self.subTest(n=n),self.assertRaises(ValueError):Config(home=self.home,task_max_attempts=n)


if __name__=='__main__':unittest.main()
