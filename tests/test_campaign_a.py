"""Adversarial regression gates for v0.5 core assurance (Campaign A)."""
import contextlib
import io
import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from autogenesis.brains import CandidateExhausted,CandidateGenerator,assemble
from autogenesis.cli import main
from autogenesis.coding import (CodeRejected,DockerSandbox,SEED_SOURCES,SandboxUnavailable,
    bounded_run,evaluate,persist_source,reference,strict_json_equal,verify_saved_source)
from autogenesis.config import Config
from autogenesis.engine import Autogenesis,CycleResult
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.labs import independently_verify,run
from autogenesis.research import create_dossier,local_sources,save_dossier,verify_dossier
from autogenesis.store import Store,canon,fingerprint


class CampaignA(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.home=self.root/'habitat'

    def engine(self,**kwargs):
        return Autogenesis(Config(home=self.home,interval_seconds=0,**kwargs))

    def goal(self,store,founder,limit=150,status='needs_verification'):
        params={'limit':limit}
        gid=store.add_goal(1,founder,assemble('prime_gaps',params))
        if status!='proposed':
            store.update_goal(gid,status,result=run('prime_gaps',params).as_dict())
        return gid

    def test_strict_json_oracle_rejects_boolean_integers_and_nested_coercion(self):
        class WrongType:
            def execute(self,source,inputs):
                return [int(reference(2,x)) for x in inputs]
        for second in (False,True):
            result=evaluate(SEED_SOURCES[2],2,123,WrongType(),independent=second)
            self.assertEqual(result['passed'],0)
            self.assertFalse(result['all_passed'])
        self.assertFalse(strict_json_equal([[True]],[[1]]))
        self.assertFalse(strict_json_equal({'n':1.0},{'n':1}))
        self.assertTrue(strict_json_equal([True,1], [True,1]))

    def test_incomplete_or_extra_sandbox_batch_rejected(self):
        for outputs in ([],[0]*100):
            with self.subTest(outputs=len(outputs)),self.assertRaises(CodeRejected):
                evaluate(SEED_SOURCES[1],1,1,SimpleNamespace(execute=lambda *_:outputs))

    def test_owner_excludes_second_engine_same_process_and_other_process(self):
        first=self.engine(enable_coding=False)
        try:
            actor=first.store.agent('one','generalist',1)
            gid=self.goal(first.store,actor,status='proposed')
            first.store.update_goal(gid,'running')
            with self.assertRaisesRegex(RuntimeError,'owns this habitat'):
                self.engine(enable_coding=False)
            script='from autogenesis.engine import Autogenesis; from autogenesis.config import Config; from pathlib import Path; import sys; Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False))'
            child=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=10)
            self.assertNotEqual(child.returncode,0)
            self.assertIn(b'owns this habitat',child.stderr)
            self.assertEqual(first.store.db.execute('SELECT status FROM goals WHERE id=?',(gid,)).fetchone()[0],'running')
        finally:
            first.close()
        resumed=self.engine(enable_coding=False)
        try:
            self.assertEqual(resumed.store.count('rejected'),1)
            self.assertTrue(resumed.store.audit()[0])
        finally:
            resumed.close()

    def test_real_process_crash_releases_lock_and_rolls_back_uncommitted_goal(self):
        script='''from pathlib import Path
import os,sys
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False))
a=e.store.agent('origin','generalist',1)
with e.store.atomic():
    e.store.add_goal(1,a,assemble('prime_gaps',{'limit':150}))
    os._exit(37)
'''
        child=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=10)
        self.assertEqual(child.returncode,37,child.stderr)
        engine=self.engine(enable_coding=False)
        try:
            self.assertEqual(engine.store.count(),0)
            self.assertTrue(engine.store.audit()[0])
            self.assertEqual(len(engine.store.agents()),1)
        finally:engine.close()

    def test_committed_proposed_goal_recovered_on_restart(self):
        e=self.engine(enable_coding=False)
        a=e.store.agent('origin','generalist',1)
        gid=self.goal(e.store,a,status='proposed')
        e.close()
        e=self.engine(enable_coding=False)
        try:
            self.assertEqual(e.store.count('rejected'),1)
            self.assertEqual(e.store.latest()[0]['id'],gid)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_goal_creation_and_ledger_are_atomic(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            a=store.agent('origin','generalist',1)
            original=store.event
            def fail_on_seal(tick,kind,*args,**kwargs):
                if kind=='state_snapshot':raise OSError('injected failure')
                return original(tick,kind,*args,**kwargs)
            n=store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0]
            with patch.object(store,'event',side_effect=fail_on_seal),self.assertRaises(OSError):
                self.goal(store,a,status='proposed')
            self.assertEqual(store.count(),0)
            self.assertEqual(store.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],n)
            self.assertTrue(store.audit()[0])

    def test_nested_transaction_failure_cannot_leak_partial_write(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            a=store.agent('origin','generalist',1)
            with store.atomic():
                try:
                    with store.atomic():
                        self.goal(store,a,status='proposed')
                        raise ValueError('rollback savepoint')
                except ValueError:pass
                self.goal(store,a,151,status='proposed')
            self.assertEqual(store.count(),1)
            self.assertEqual(json.loads(store.latest()[0]['parameters_json']),{'limit':151})
            self.assertTrue(store.audit()[0])

    def test_state_tampering_cannot_be_laundered_by_update(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            a=store.agent('origin','generalist',1)
            gid=self.goal(store,a)
            store.db.execute("UPDATE goals SET result_json='{}' WHERE id=?",(gid,))
            store.db.commit()
            self.assertFalse(store.audit()[0])
            with self.assertRaisesRegex(RuntimeError,'state mismatch'):
                store.update_goal(gid,'verified')
            with self.assertRaisesRegex(RuntimeError,'state mismatch'):
                store.pending()

    def test_truncated_ledger_tail_is_detected_and_append_refused(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            store.event(1,'probe',{'data':1})
            store.db.execute('DELETE FROM events WHERE seq=(SELECT MAX(seq) FROM events)')
            store.db.commit()
            self.assertFalse(store.audit()[0])
            with self.assertRaisesRegex(RuntimeError,'head mismatch'):
                store.event(2,'after_truncation',{})

    def test_deleted_state_and_counter_tamper_detected(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            a=store.agent('origin','generalist',1)
            gid=self.goal(store,a)
            store.db.execute("UPDATE goal_counters SET n=100 WHERE kind='total'")
            store.db.commit()
            self.assertFalse(store.audit()[0])
            store.db.execute("UPDATE goal_counters SET n=1 WHERE kind='total'")
            store.db.commit()
            self.assertTrue(store.audit()[0])
            store.db.execute('DELETE FROM goals WHERE id=?',(gid,))
            store.db.commit()
            self.assertFalse(store.audit()[0])

    def test_missing_anchor_not_silently_reinitialized(self):
        path=self.home/'state.sqlite3'
        with contextlib.closing(Store(path)) as store:
            store.db.execute('DELETE FROM integrity_head')
            store.db.commit()
        with self.assertRaisesRegex(RuntimeError,'anchor missing'):
            Store(path)

    def test_forever_history_bounded_but_finite_history_preserved(self):
        e=self.engine(enable_coding=False)
        try:
            with patch.object(e,'cycle',side_effect=iter([CycleResult(i,None,'ok') for i in range(600)]+[CycleResult(600,None,'halt: test')])),contextlib.redirect_stdout(io.StringIO()):
                history=e.run(None)
            self.assertEqual(len(history),256)
            self.assertEqual(history[-1].tick,600)
            with patch.object(e,'cycle',side_effect=(CycleResult(i,None,'ok') for i in range(300))),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(len(e.run(300)),300)
        finally:e.close()

    def test_unavailable_coding_head_does_not_starve_numeric_pending(self):
        e=self.engine(enable_coding=False)
        try:
            a=e.store.agent('origin','generalist',1)
            code=e.store.add_goal(1,a,assemble('code_challenge',{'challenge':0,'seed':2}))
            e.store.update_goal(code,'needs_verification',result={'observations':{}})
            numeric=self.goal(e.store,a)
            self.assertEqual(e._verify_one(2,a),'verified')
            self.assertEqual(e.store.pending()['id'],code)
            self.assertEqual(e.store.count('verified'),1)
            self.assertEqual(e._verify_one(3,a),'deferred')
            self.assertEqual(e.store.db.execute('SELECT status FROM goals WHERE id=?',(numeric,)).fetchone()[0],'verified')
        finally:e.close()

    def test_sandbox_refreshes_after_outage(self):
        e=self.engine()
        try:
            e.sandbox_ready=False
            e._sandbox_checked=0
            with patch('autogenesis.engine.time.monotonic',return_value=31),patch.object(e.sandbox,'available',return_value=True) as ready:
                e._refresh_sandbox()
                self.assertTrue(e.sandbox_ready)
                e._refresh_sandbox()
                ready.assert_called_once()
        finally:e.close()

    def test_bounded_output_real_child_both_streams_and_timeout(self):
        import os
        for fd in (1,2):
            with self.subTest(fd=fd),self.assertRaisesRegex(CodeRejected,'output exceeded'):
                bounded_run([sys.executable,'-c',f'import os; os.write({fd},b"x"*500000)'],env=os.environ.copy(),timeout=5,limit=4096)
        result=bounded_run([sys.executable,'-c','print("bounded")'],env=os.environ.copy(),timeout=5)
        self.assertEqual(result.stdout,b'bounded\n')
        with self.assertRaises(subprocess.TimeoutExpired):
            bounded_run([sys.executable,'-c','import time; time.sleep(30)'],env=os.environ.copy(),timeout=.1)

    def test_docker_infrastructure_failure_is_deferred_not_candidate_rejection(self):
        sb=DockerSandbox()
        with patch.object(sb,'available',return_value=True),patch('autogenesis.coding.bounded_run',return_value=SimpleNamespace(returncode=125,stdout=b'')):
            with self.assertRaises(SandboxUnavailable):sb.execute(SEED_SOURCES[0],[[1,2]])

    def test_overflow_forces_container_cleanup(self):
        sb=DockerSandbox()
        with patch.object(sb,'available',return_value=True),patch('autogenesis.coding.bounded_run',side_effect=[CodeRejected('overflow'),SimpleNamespace(returncode=0)]) as calls:
            with self.assertRaises(CodeRejected):sb.execute(SEED_SOURCES[0],[[1,2]])
            self.assertEqual(calls.call_count,2)
            launch=calls.call_args_list[0].args[0]
            remove=calls.call_args_list[1].args[0]
            self.assertIn('--log-driver=none',launch)
            self.assertEqual(remove,[sb.executable,'rm','-f',launch[launch.index('--name')+1]])

    def test_numeric_observation_schema_and_sort_measurements(self):
        p={'length':16,'seed':1,'pattern':0}
        ob=run('sort_benchmark',p).observations
        self.assertTrue(independently_verify('sort_benchmark',p,ob)[0])
        for timing in ({},{'merge':1},{'insertion':True,'merge':1},{'insertion':float('inf'),'merge':1},{'insertion':float('nan'),'merge':1},{'insertion':-1,'merge':1},{'insertion':1,'merge':1,'extra':1}):
            with self.subTest(timing=timing):
                self.assertFalse(independently_verify('sort_benchmark',p,{**ob,'median_ns':timing})[0])
        p={'modulus':2,'factor':1}
        ob=run('modular_permutation',p).observations
        self.assertFalse(independently_verify('modular_permutation',p,{**ob,'is_permutation':1})[0])

    def test_markdown_and_provenance_tamper_detected(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as store:
            a=store.agent('origin','generalist',1)
            self.goal(store,a,status='verified')
            doc=create_dossier(2,local_sources(store))
            _,digest=save_dossier(self.home,9,doc)
            self.assertTrue(verify_dossier(self.home,9,digest,store)[0])
            md=self.home/'research/9.md'
            md.write_bytes(md.read_bytes()+b'\nfalse new claim\n')
            self.assertFalse(verify_dossier(self.home,9,digest,store)[0])
            path,digest=persist_source(self.home,10,SEED_SOURCES[0],'seed')
            (path.parent/'provenance.json').write_text(json.dumps({'sha256':digest,'origin':'model'}))
            with self.assertRaises(CodeRejected):verify_saved_source(self.home,10,digest,expected_origin='seed')

    def test_candidate_collision_not_fatal(self):
        e=self.engine(enable_coding=False)
        try:
            a=e.store.agent('origin','generalist',1)
            self.goal(e.store,a,status='verified')
            candidate=assemble('prime_gaps',{'limit':150})
            generator=CandidateGenerator(random.Random(1))
            with patch.object(generator,'sample',return_value=candidate):
                with self.assertRaises(CandidateExhausted):generator.choose(e.store,families=('prime_gaps',))
            with patch.object(e.generator,'choose',side_effect=CandidateExhausted):
                self.assertIn('idle:',e.cycle().activity)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_legacy_task_completion_shares_local_call_budget(self):
        e=self.engine(enable_coding=False,llm_model='fake-local',max_llm_calls=1)
        try:
            with patch.object(e.router.local,'complete',return_value='{}') as complete:
                self.assertEqual(e._complete('coding','test',1),('{}','local'))
                self.assertEqual(e._complete('deep_research','test',2),(None,'seed_or_offline'))
                complete.assert_called_once()
            self.assertEqual(e.router.local_calls,1)
        finally:e.close()

    def test_forever_default_has_no_implicit_lifetime_cap_explicit_caps_preserved(self):
        for flags,expected in ((['--forever'],None),(['--forever','--max-experiments','7'],7),(['--cycles','1'],500)):
            with self.subTest(flags=flags),patch('autogenesis.cli.Autogenesis') as engine:
                self.assertEqual(main(['--home',str(self.home),'run',*flags]),0)
                self.assertEqual(engine.call_args.args[0].max_experiments,expected)

    def test_low_disk_reserve_stops_before_new_work(self):
        e=self.engine(enable_coding=False)
        try:
            with patch('autogenesis.engine.shutil.disk_usage',return_value=SimpleNamespace(free=1)):
                self.assertIn('storage reserve',e.cycle().activity)
            self.assertEqual(e.store.count(),0)
        finally:e.close()

    def test_archive_roundtrip_and_tamper_refusal(self):
        e=self.engine(enable_coding=False,max_experiments=20,daily_experiment_limit=50)
        destination=self.root/'archive'
        try:
            with contextlib.redirect_stdout(io.StringIO()):e.run(25)
            self.assertEqual(e.store.count(),20)
            with self.assertRaisesRegex(RuntimeError,'owns this habitat'):archive_habitat(self.home,destination)
        finally:e.close()
        self.assertEqual(archive_habitat(self.home,destination),destination)
        self.assertTrue(verify_snapshot(destination)[0])
        with self.assertRaises(FileExistsError):archive_habitat(self.home,destination)
        with self.assertRaises(ValueError):archive_habitat(self.home,self.home/'nested')
        self.assertTrue((destination/'state.sqlite3').exists())
        with contextlib.closing(Store(destination/'state.sqlite3')) as copy:
            self.assertEqual(copy.count(),20)
            self.assertTrue(copy.audit()[0])
        # Opening the snapshot as a live habitat is not the documented restore;
        # use a separate copy. Tamper with an artifact and verify failure.
        report=destination/'reports/latest.md'
        report.write_bytes(report.read_bytes()+b'bad')
        self.assertFalse(verify_snapshot(destination)[0])

    def test_initialization_failure_releases_owner_lock(self):
        with self.assertRaises((ValueError,RuntimeError,OSError)):
            self.engine(fleet_config_path=self.root/'missing-models.json')
        e=self.engine(enable_coding=False)
        e.close()

    def test_daily_boundary_waits_for_coding_recovery(self):
        e=self.engine(max_experiments=None,daily_experiment_limit=1)
        try:
            e.sandbox_ready=False
            a=e.store.agent('origin','generalist',1)
            code=e.store.add_goal(1,a,assemble('code_challenge',{'challenge':0,'seed':2}))
            e.store.update_goal(code,'needs_verification',result={'observations':{}})
            self.assertIn('awaits sandbox',e.cycle().activity)
            self.assertEqual(e.store.count(),1)
            self.assertEqual(e.store.pending()['id'],code)
        finally:e.close()

    def test_invalid_nonfinite_configuration_is_rejected(self):
        for value in (float('nan'),float('inf'),-1,True):
            with self.subTest(value=value),self.assertRaises(ValueError):
                Config(home=self.home,interval_seconds=value)
        for value in (True,0,-1):
            with self.subTest(value=value),self.assertRaises(ValueError):
                Config(home=self.home,max_experiments=value)

    def test_snapshot_rehashed_dossier_still_fails_database_provenance(self):
        from autogenesis.habitat import digest_file
        e=self.engine(enable_coding=False)
        a=e.store.agent('origin','generalist',1)
        self.goal(e.store,a,status='verified')
        candidate=assemble('deep_research',{'topic':1,'seed':10})
        gid=e.store.add_goal(2,a,candidate)
        result=e._run_extended_lab(gid,candidate,2)
        e.store.update_goal(gid,'needs_verification',result=result)
        self.assertEqual(e._verify_one(3,a),'evidence_checked')
        e.close()
        dest=archive_habitat(self.home,self.root/'archive')
        path=dest/f'artifacts/research/{gid}.md'
        path.write_bytes(path.read_bytes()+b'forged')
        manifest=json.loads((dest/'manifest.json').read_text())
        manifest['files'][path.relative_to(dest).as_posix()]=digest_file(path)
        (dest/'manifest.json').write_text(json.dumps(manifest))
        self.assertFalse(verify_snapshot(dest)[0])

    def test_legacy_v04_state_and_chain_migrate_without_loss(self):
        import hashlib
        self.home.mkdir()
        path=self.home/'state.sqlite3'
        with contextlib.closing(sqlite3.connect(path)) as db:
            db.executescript('''CREATE TABLE agents (id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,role TEXT NOT NULL,parent_id INTEGER,born_tick INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'active');
CREATE TABLE goals (id INTEGER PRIMARY KEY AUTOINCREMENT,fingerprint TEXT NOT NULL UNIQUE,family TEXT NOT NULL,domain TEXT NOT NULL,title TEXT NOT NULL,hypothesis TEXT NOT NULL,parameters_json TEXT NOT NULL,status TEXT NOT NULL,created_tick INTEGER NOT NULL,agent_id INTEGER NOT NULL,result_json TEXT,verification_json TEXT,created_at TEXT NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,time TEXT NOT NULL,tick INTEGER NOT NULL,type TEXT NOT NULL,agent_id INTEGER,goal_id INTEGER,data_json TEXT NOT NULL,prev_hash TEXT NOT NULL,hash TEXT NOT NULL);''')
            db.execute("INSERT INTO agents(name,role,born_tick) VALUES('origin','generalist',1)")
            p={'limit':150};candidate=assemble('prime_gaps',p)
            db.execute('INSERT INTO goals(fingerprint,family,domain,title,hypothesis,parameters_json,status,created_tick,agent_id,result_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(fingerprint('prime_gaps',p),'prime_gaps',candidate['domain'],candidate['title'],candidate['hypothesis'],canon(p),'verified',1,1,canon(run('prime_gaps',p).as_dict()),'2026-11-09T00:00:00+00:00'))
            payload=dict(time='2026-11-09T00:00:00+00:00',tick=1,type='goal_self_generated',agent_id=1,goal_id=1,data_json=canon(candidate),prev_hash='GENESIS')
            digest=hashlib.sha256(canon(payload).encode()).hexdigest()
            db.execute('INSERT INTO events(time,tick,type,agent_id,goal_id,data_json,prev_hash,hash) VALUES(:time,:tick,:type,:agent_id,:goal_id,:data_json,:prev_hash,:hash)',{**payload,'hash':digest})
            db.commit()
            original=db.execute('SELECT * FROM goals').fetchone()
        for _ in range(2):
            with contextlib.closing(Store(path)) as store:
                self.assertEqual(tuple(store.db.execute('SELECT * FROM goals').fetchone()),original)
                self.assertEqual(store.db.execute('SELECT hash FROM events WHERE seq=1').fetchone()[0],digest)
                self.assertEqual(store.count('verified'),1)
                self.assertEqual(store.counts_by_family(),{'prime_gaps':1})
                self.assertEqual(store.db.execute("SELECT COUNT(*) FROM events WHERE type='integrity_baseline'").fetchone()[0],1)
                self.assertTrue(store.audit()[0])


if __name__=='__main__':unittest.main()
