"""Campaign E: algorithm invention and bounded, evidence-closed projects."""
from __future__ import annotations
import contextlib
from dataclasses import replace
import os
import re
import io
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from autogenesis import invention as inv
from autogenesis.brains import assemble
from autogenesis.cli import main
from autogenesis.coding import CodeRejected, SandboxUnavailable, validate_source
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.labs import run, independently_verify,validate
from autogenesis.store import Store


class Contracts(unittest.TestCase):
    def test_baseline(self):
        for n in range(3,7):
            self.assertEqual(len(inv.baseline(n)),n*(n-1)//2)
            self.assertTrue(inv._binary_valid(inv.baseline(n),n))

    def test_bitset_discovery_independent_exhaustive_oracle(self):
        pairs=[[0,1],[0,2],[1,2]];count=0
        for size in range(5):
            for network in product(pairs,repeat=size):
                # Scalar independent reference, not the candidate bitset logic.
                expected=True
                for values in product((0,1),repeat=3):
                    out=list(values)
                    for i,j in network:out[i],out[j]=min(out[i],out[j]),max(out[i],out[j])
                    expected &= out==sorted(values)
                self.assertEqual(inv._binary_valid(network,3),expected)
                count+=1
        self.assertEqual(count,121)

    def test_seeded_search_heldout_and_exact_cost(self):
        improved=0
        for width in range(3,7):
            for seed in range(5):
                p=dict(width=width,seed=seed,effort=32,stage=1)
                o=run(inv.FAMILY,p).observations
                self.assertTrue(independently_verify(inv.FAMILY,p,o)[0])
                self.assertEqual(o,run(inv.FAMILY,{**p,'stage':2}).observations)
                self.assertLessEqual(o['comparators'],width*(width-1)//2)
                improved+=o['improved']
        self.assertGreater(improved,0)

    def test_false_observations(self):
        p=dict(width=4,seed=1,effort=32,stage=1);o=run(inv.FAMILY,p).observations
        for change in ({'comparators':True},{'comparators':100},{'network':[[0,0]]},{'network':[[False,1]]},
                       {'network':[[0,4]]},{'network':[[0,1]],'comparators':1,'improved':True},{'improved':1},{'binary_cases':True},
                       {'baseline_comparators':999},{'extra':0}):
            self.assertFalse(independently_verify(inv.FAMILY,p,{**o,**change})[0],change)

    def test_validation_contract(self):
        p=dict(width=4,seed=1,effort=32,stage=1)
        for change in ({'width':2},{'width':7},{'width':True},{'seed':-1},{'seed':1000000},{'stage':3},{'effort':129},{'effort':0},{'shell':1}):
            with self.assertRaises(ValueError):validate(inv.FAMILY,{**p,**change})

    def test_export_filter(self):
        source=inv.render_source(inv.baseline(6),6)
        validate_source(source)
        with self.assertRaises(ValueError):inv.render_source([[0,99]],6)
        with self.assertRaises(ValueError):inv.render_source([['import os',1]],6)

    def test_opt_in_contract(self):
        with self.assertRaises(ValueError):Config(home=Path('.'),invention=True)
        with self.assertRaises(ValueError):Config(home=Path('.'),invention=1,knowledge=True,cognitive=True)


class Projects(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.home=Path(tmp.name)/'habitat'

    def open(self,**kwargs):
        return Autogenesis(Config(home=self.home,interval_seconds=0,enable_coding=False,cognitive=True,knowledge=True,invention=True,**kwargs))

    def finish(self,e,cycles=40):
        with contextlib.redirect_stdout(io.StringIO()):e.run(cycles)

    def completed(self):
        e=self.open(max_experiments=3)
        self.finish(e)
        self.assertEqual(inv.projects(e.store)[0]['status'],'replicated')
        return e

    def test_atomic_three_stage_graph_and_restart(self):
        with contextlib.redirect_stdout(io.StringIO()):
            e=self.open(max_experiments=3)
            try:
                self.assertIn('invention project admitted',e.cycle().activity)
                self.assertEqual(e.store.count(),3)
                self.assertEqual(e.scheduler._deps(e.scheduler.task_for(2,'execute')['id']),[e.scheduler.task_for(1,'verify')['id']])
                self.assertEqual(e.scheduler._deps(e.scheduler.task_for(3,'execute')['id']),[e.scheduler.task_for(2,'verify')['id']])
                e.cycle()
                self.assertEqual(e.scheduler.task_for(2,'execute')['attempts'],0)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
            e=self.open(max_experiments=3)
            try:
                self.finish(e)
                self.assertEqual(e.scheduler.counts(),{'succeeded':6})
                self.assertEqual(inv.projects(e.store)[0]['status'],'replicated')
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
        dest=archive_habitat(self.home,self.home.parent/'archive');self.assertTrue(verify_snapshot(dest)[0])

    def test_admission_cap_and_daily_budget(self):
        for cap,daily in ((5,10),(10,2)):
            with tempfile.TemporaryDirectory() as root:
                e=Autogenesis(Config(home=Path(root),enable_coding=False,cognitive=True,knowledge=True,invention=True,max_pending_tasks=cap,daily_experiment_limit=daily))
                try:
                    actor=e.store.agent('origin','generalist',1)
                    self.assertEqual(inv.admit(e,2,actor),())
                    self.assertEqual(e.store.count(),0)
                finally:e.close()

    def test_interrupted_admission_rolls_back(self):
        e=self.open(max_experiments=3)
        try:
            actor=e.store.agent('origin','generalist',1);original=e.schedule_candidate;count=0
            def fail(*a,**kw):
                nonlocal count
                count+=1
                if count==2:raise RuntimeError('injected')
                return original(*a,**kw)
            with patch.object(e,'schedule_candidate',side_effect=fail):
                with self.assertRaises(RuntimeError):inv.admit(e,2,actor)
            self.assertEqual(e.store.count(),0);self.assertEqual(inv.projects(e.store),[])
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_process_exit_during_atomic_admission(self):
        code=f'''from pathlib import Path\nfrom autogenesis.config import Config\nfrom autogenesis.engine import Autogenesis\nfrom autogenesis import invention\nimport os\ne=Autogenesis(Config(home=Path({str(self.home)!r}),enable_coding=False,cognitive=True,knowledge=True,invention=True))\na=e.store.agent('origin','generalist',1)\noriginal=e.schedule_candidate\ndef crash(*a,**kw):\n    original(*a,**kw)\n    os._exit(73)\ne.schedule_candidate=crash\ninvention.admit(e,2,a)\n'''
        self.assertEqual(subprocess.run([sys.executable,'-c',code],timeout=20).returncode,73)
        e=self.open(max_experiments=3)
        try:
            self.assertEqual(e.store.count(),0);self.assertTrue(e.store.audit()[0])
            self.finish(e);self.assertEqual(inv.projects(e.store)[0]['status'],'replicated')
        finally:e.close()

    def test_no_extension_without_approval(self):
        e=self.completed()
        try:
            self.assertEqual(inv.extensions(e.store)[0]['status'],'pending')
            self.assertEqual(inv.projects(e.store)[0]['extension'],None)
        finally:e.close()
        e=self.open(max_experiments=6)
        try:
            ids=inv.admit(e,e.store.latest_tick()+1,1);self.assertEqual(len(ids),3)
            self.assertIsNone(inv.projects(e.store)[1]['extension'])
        finally:e.close()

    def test_extension_once_and_reuse(self):
        e=self.completed()
        try:
            ext=inv.extensions(e.store)[0];inv.approve(e.store,1)
            with self.assertRaises(ValueError):inv.approve(e.store,1)
            self.assertEqual(inv.extensions(e.store)[0]['status'],'approved')
        finally:e.close()
        e=self.open(max_experiments=6)
        try:
            self.assertEqual(len(inv.admit(e,e.store.latest_tick()+1,1)),3)
            row=inv.projects(e.store)[1]
            self.assertEqual((row['extension'],row['width'],row['effort']),(1,ext['width'],ext['effort']))
            self.assertEqual(inv.extensions(e.store)[0]['status'],'consumed')
            self.finish(e);self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_approval_before_replication_rejected(self):
        e=self.open(max_experiments=3)
        try:
            e.cycle()
            with self.assertRaises(ValueError):inv.approve(e.store,1)
            with self.assertRaises(ValueError):inv.export_project(e.store,1)
        finally:e.close()

    def test_unregistered_goal_rejected_by_audit(self):
        e=self.open(max_experiments=3)
        try:
            actor=e.store.agent('origin','generalist',1)
            e.schedule_candidate(1,actor,assemble(inv.FAMILY,dict(width=4,seed=1,effort=32,stage=0)))
            self.assertFalse(e.store.audit()[0])
        finally:e.close()

    def test_failed_stage_cancels_descendants(self):
        e=self.open(max_experiments=3)
        try:
            e.cycle()
            with patch('autogenesis.engine.independently_verify',return_value=(False,'injected counterexample')):
                self.finish(e,20)
            self.assertEqual(inv.projects(e.store)[0]['status'],'failed')
            self.assertEqual(e.scheduler.task_for(2,'execute')['attempts'],0)
            self.assertEqual(inv.extensions(e.store),[])
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_knowledge_reuse_and_lineage(self):
        e=self.completed()
        try:
            r=e.store.knowledge.search('invention')
            self.assertEqual(len(r),3)
            self.assertEqual(e.store.knowledge.lineage(3)['predecessors'],[2])
        finally:e.close()
        e=self.open(max_experiments=12)
        try:
            self.finish(e)
            contexts=[json.loads(r[0])['context'] for r in e.store.db.execute("SELECT data_json FROM events WHERE type='cognitive_started'")]
            self.assertTrue(any(any(x['family']==inv.FAMILY for x in c) for c in contexts))
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_isolated_source_success_and_duplicate_refusal(self):
        e=self.completed()
        try:
            class Fake:
                def execute(self,source,inputs):
                    validate_source(source)
                    return [sorted(x) for x in inputs]
            evidence=inv.check_source(e.store,1,Fake())
            self.assertEqual(evidence['cases'],96)
            self.assertTrue(inv.projects(e.store)[0]['source_checked'])
            self.assertIsNone(inv.pending_source(e.store))
            self.assertTrue(e.store.audit()[0],e.store.audit())
            with self.assertRaises(ValueError):inv.check_source(e.store,1,Fake())
        finally:e.close()

    def test_source_counterexample_terminal_and_export_refused(self):
        e=self.completed()
        try:
            class Wrong:
                def execute(self,source,inputs):return [[] for _ in inputs]
            with self.assertRaises(ValueError):inv.check_source(e.store,1,Wrong())
            self.assertFalse(inv.projects(e.store)[0]['source_checked'])
            self.assertIsNone(inv.pending_source(e.store))
            with self.assertRaises(ValueError):inv.export_project(e.store,1)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_source_unavailable_bounded_retries(self):
        e=self.completed()
        try:
            class Missing:
                def execute(self,*a):raise SandboxUnavailable('offline')
            for _ in range(3):
                self.assertEqual(inv.pending_source(e.store),1)
                with self.assertRaises(SandboxUnavailable):inv.check_source(e.store,1,Missing())
            self.assertIsNone(inv.pending_source(e.store))
            with self.assertRaises(ValueError):inv.check_source(e.store,1,Missing())
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_source_attempt_interruption_charged(self):
        e=self.completed()
        try:
            class Interrupted:
                def execute(self,*a):raise KeyboardInterrupt
            with self.assertRaises(KeyboardInterrupt):inv.check_source(e.store,1,Interrupted())
            self.assertTrue(e.store.audit()[0])
        finally:e.close()
        e=self.open(max_experiments=3)
        try:
            class Fake:
                def execute(self,source,cases):return [sorted(x) for x in cases]
            self.assertEqual(inv.check_source(e.store,1,Fake())['attempt'],2)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_cli_and_pagination(self):
        e=self.completed();e.close()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--home',str(self.home),'invention-projects','--limit','1']),0)
        self.assertEqual(len(json.loads(out.getvalue())['records']),1)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(['--home',str(self.home),'invention-export','1']),0)
        validate_source(out.getvalue())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(['--home',str(self.home),'invention-projects','--limit','201']),2)

    def test_forged_approval_journal_rejected(self):
        e=self.completed()
        try:
            e.store.event(e.store.latest_tick()+1,inv.APPROVAL,{'project':1,'width':6,'effort':128},goal_id=1)
            self.assertFalse(e.store.audit()[0])
        finally:e.close()

    def test_forged_source_success_rejected(self):
        e=self.completed()
        try:
            e.store.event(e.store.latest_tick()+1,inv.SOURCE_CHECK,{'project':1,'cases':96,'attempt':1},goal_id=1)
            self.assertFalse(e.store.audit()[0])
        finally:e.close()

    def test_real_docker_fixture_mocked_transport(self):
        from scripts.docker_smoke import invention_restart_smoke
        from autogenesis.coding import DockerSandbox
        with patch.object(DockerSandbox,'available',return_value=True),patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[sorted(x) for x in inputs]) as execute,contextlib.redirect_stdout(io.StringIO()):
            invention_restart_smoke()
        self.assertEqual(execute.call_count,1)


    def test_strict_model_seed_decoder(self):
        for raw in ('{"network":[[0,1]],"command":"run"}', '{"network":[[0,true]]}',
                    '{"network":[[0,1]],"network":[[0,1]]}', '{"network":[[0,1]]}',
                    '{"network":[[0,1],[1,2],[0,1.0]]}', '{"network":[[0,1],[1,2],[0,9]]}'):
            with self.assertRaises(ValueError):inv.decode_seed(raw,3)
        self.assertEqual(inv.decode_seed(json.dumps({'network':inv.baseline(3)}),3),inv.baseline(3))

    def test_model_seed_actual_gemini_adapter_mocked_transport(self):
        from autogenesis.fleet import FleetSettings,ModelProfile,GeminiFleetRouter
        from autogenesis.inference import GeminiBrain
        e=self.open(max_experiments=3)
        calls=[]
        settings=replace(FleetSettings.load(Path('config/models.example.json')),project='invention-fixture',enabled=True,
                         free_tier_confirmed=True,safety_fraction=1,project_rpm=10,project_tpm=100000,
                         project_rpd=10,project_output_tpm=100000,models=(ModelProfile('gemini-2.5-flash',10,100000,10,3),))
        def transport(req,timeout):
            payload=json.loads(req.data);prompt=payload['contents'][0]['parts'][0]['text']
            width=int(re.search(r'exactly (\d+) integer',prompt).group(1))
            calls.append((req.full_url,payload))
            return {'candidates':[{'content':{'parts':[{'text':json.dumps({'network':inv.baseline(width)})}]}}]}
        try:
            with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-not-a-real-key'}):
                e.router=GeminiFleetRouter(e.store,settings,now=lambda:1760000000,client_factory=lambda model:GeminiBrain(model.id,'fake-not-a-real-key',max_output_tokens=model.max_output_tokens,transport=transport))
                e.cycle()
            self.assertEqual(len(calls),1)
            self.assertNotIn('tools',calls[0][1]);self.assertEqual(calls[0][1]['generationConfig']['maxOutputTokens'],1024)
            seed=inv.projects(e.store)[0]['model_seed'];self.assertEqual(seed['provider'],'gemini:gemini-2.5-flash');self.assertEqual(seed['calls'],1)
            self.assertEqual([tuple(r) for r in e.store.db.execute('SELECT task_label,state FROM fleet_requests')],[('invention_seed','success')])
        finally:e.close()
        e=self.open(max_experiments=3)
        try:
            self.finish(e);self.assertEqual(inv.projects(e.store)[0]['model_seed'],seed)
            self.assertEqual(inv.projects(e.store)[0]['status'],'replicated');self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_invalid_model_seed_uses_one_attempt_then_procedural(self):
        from autogenesis.inference import HybridRouter
        e=self.open(max_experiments=3)
        calls=[]
        class Local:
            def complete(self,prompt,task,cap):
                calls.append((task,cap));return '{"network":[[0,1]],"extra":"malformed"}'
        try:
            e.router=HybridRouter(e.store,local=Local(),local_max_calls=10)
            self.finish(e)
            self.assertEqual(calls,[('invention_seed',1024)])
            self.assertEqual(inv.projects(e.store)[0]['model_seed'],{'network':None,'provider':'procedural','calls':1})
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_automatic_isolated_source_dispatch(self):
        from autogenesis.coding import DockerSandbox
        with patch.object(DockerSandbox,'available',return_value=True),patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[sorted(x) for x in inputs]) as execute:
            e=Autogenesis(Config(home=self.home,interval_seconds=0,max_experiments=3,cognitive=True,knowledge=True,invention=True))
            try:
                self.finish(e);self.assertTrue(inv.projects(e.store)[0]['source_checked']);self.assertEqual(execute.call_count,1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_source_rejection_not_retried(self):
        e=self.completed()
        try:
            class Rejected:
                def execute(self,*a):raise CodeRejected('rejected')
            with self.assertRaises(ValueError):inv.check_source(e.store,1,Rejected())
            self.assertIsNone(inv.pending_source(e.store));self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_forged_valid_but_different_search_result_detected(self):
        e=self.completed()
        try:
            g=e.store.db.execute('SELECT * FROM goals WHERE id=2').fetchone();p=json.loads(g['parameters_json'])
            o=json.loads(g['result_json']);obs=o['observations'];n=p['width']
            # A different valid width-three sorting network has identical cost.
            if n==3:
                alternative=[[1,2],[0,1],[1,2]]
                if alternative==obs['network']:alternative=[[0,1],[1,2],[0,1]]
            else:
                alternative=inv.baseline(n)
            if alternative==obs['network']:self.skipTest('fixture did not find distinct network')
            obs.update(network=alternative,comparators=len(alternative),improved=len(alternative)<n*(n-1)//2)
            self.assertTrue(inv.verify(p,obs)[0])
            e.store.update_goal(2,'verified',result=o)
            self.assertFalse(e.store.audit()[0])
        finally:e.close()


    def test_expanded_scope_width_six_requires_approved_recipe(self):
        e=self.open(max_experiments=3)
        try:
            with patch.object(e.rng,'randint',return_value=5):e.cycle()
            self.finish(e)
            self.assertEqual(inv.projects(e.store)[0]['width'],5)
            self.assertEqual(inv.extensions(e.store)[0]['width'],6)
            inv.approve(e.store,1)
        finally:e.close()
        e=self.open(max_experiments=6)
        try:
            self.assertEqual(len(inv.admit(e,e.store.latest_tick()+1,1)),3)
            row=inv.projects(e.store)[1];self.assertEqual(row['width'],6);self.assertEqual(row['extension'],1)
            self.finish(e);self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()
