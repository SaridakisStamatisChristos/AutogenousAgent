import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autogenesis.brains import assemble
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.fleet import FleetSettings,GeminiFleetRouter,ModelProfile
from autogenesis.inference import GeminiBrain,ModelHTTPError
from autogenesis.store import Store
from autogenesis.coding import reference


class FakeCodeSandbox:
    def __init__(self,challenge):self.challenge=challenge
    def execute(self,source,inputs):
        return [reference(self.challenge,x) for x in inputs]


class ExtendedEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)

    def test_full_coding_lifecycle_with_mock_isolation(self):
        eng=Autogenesis(Config(home=self.home,interval_seconds=0))
        try:
            eng.sandbox_ready=True
            eng.sandbox=FakeCodeSandbox(0)
            chosen=assemble('code_challenge',{'challenge':0,'seed':18})
            with patch.object(eng.generator,'choose',return_value=(chosen,0.99)):
                result=eng.cycle()
            self.assertIn('complete',result.activity)
            pending=eng.store.pending()
            self.assertEqual(pending['family'],'code_challenge')
            origin=int(eng.store.agents()[0]['id'])
            eng._verify_one(eng.store.latest_tick()+1,origin)
            self.assertEqual(eng.store.count('verified'),1)
            self.assertTrue(eng.store.audit()[0])
            self.assertTrue((self.home/'artifacts/coding/1/candidate.py').exists())
            self.assertTrue(eng.store.has_role('coder'))
        finally:eng.close()

    def test_full_deep_research_lifecycle_offline(self):
        eng=Autogenesis(Config(home=self.home,interval_seconds=0))
        try:
            # Produce actual verified local evidence without research generators.
            founder=eng.store.agent('founder','generalist',1)
            from autogenesis.labs import run
            for i in range(2):
                g=assemble('prime_gaps',{'limit':150+i})
                gid=eng.store.add_goal(1,founder,g)
                eng.store.update_goal(gid,'verified',result=run(g['family'],g['parameters']).as_dict())
            with patch.object(eng.generator,'choose',return_value=(
                    assemble('deep_research',{'topic':1,'seed':11}),0.95)):
                response=eng.cycle()
            self.assertIn('complete',response.activity)
            row=eng.store.pending();self.assertEqual(row['family'],'deep_research')
            eng._verify_one(eng.store.latest_tick()+1,founder)
            checked=eng.store.db.execute('SELECT verification_json FROM goals WHERE id=?',(row['id'],)).fetchone()
            evidence=json.loads(checked['verification_json'])
            self.assertTrue(evidence['valid'])
            self.assertEqual(eng.store.count('evidence_checked'),1)
            self.assertEqual(eng.store.count('verified'),2)
            self.assertFalse(evidence['scientific_fact_checked'])
            self.assertTrue(eng.store.audit()[0])
            self.assertTrue((self.home/f'artifacts/research/{row["id"]}.md').exists())
        finally:eng.close()

    def test_no_docker_does_not_execute_on_host(self):
        eng=Autogenesis(Config(home=self.home,interval_seconds=0,
                           coding_proposals_without_sandbox=True))
        try:
            eng.sandbox_ready=False
            c=assemble('code_challenge',{'challenge':0,'seed':1})
            with patch.object(eng.generator,'choose',return_value=(c,0.9)):
                response=eng.cycle()
            self.assertEqual(eng.store.count('blocked'),1)
            self.assertIn('blocked',response.activity)
            self.assertTrue(eng.store.audit()[0])
        finally:eng.close()

    def test_restart_marks_crashed_running_goal_unverified(self):
        eng=Autogenesis(Config(home=self.home,interval_seconds=0))
        founder=eng.store.agent('origin','generalist',1)
        gid=eng.store.add_goal(1,founder,assemble('prime_gaps',{'limit':101}))
        eng.store.update_goal(gid,'running')
        eng.close()
        resumed=Autogenesis(Config(home=self.home,interval_seconds=0))
        try:
            status=resumed.store.db.execute('SELECT status FROM goals WHERE id=?',(gid,)).fetchone()[0]
            self.assertEqual(status,'rejected')
            self.assertTrue(resumed.store.audit()[0])
        finally:resumed.close()


class FleetCompleteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'state.db');self.addCleanup(self.store.close)
        self.settings=FleetSettings.load(Path(__file__).parents[1]/'config/models.example.json')
        self.now=1800000000.0

    def make(self,models,factory):
        s=replace(self.settings,free_tier_confirmed=True,models=tuple(models),safety_fraction=1,
                  project_output_tpm=300000)
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-test-value'}):
            return GeminiFleetRouter(self.store,s,now=lambda:self.now,client_factory=factory)

    def test_coding_uses_task_budget_and_accounted_quota(self):
        made=[]
        class Fake:
            def __init__(self,model):self.model=model
            def complete(self,prompt,task):return '{"source":"def solve(data): return data"}'
        m=ModelProfile('gemini-3.8-flash',rpm=10,tpm=50000,rpd=20,quality=5,max_output_tokens=65536)
        def factory(profile):made.append(profile.max_output_tokens);return Fake(profile)
        router=self.make([m],factory)
        decision=router.complete('coding','test prompt',tick=3)
        self.assertEqual(decision.provider,'gemini:'+m.id)
        self.assertEqual(made,[32768])
        from autogenesis.inference import pacific_day
        usage=self.store.fleet_usage(router.settings.project,m.id,self.now,pacific_day(self.now))
        self.assertEqual(usage['day_requests'],1)
        self.assertEqual(usage['minute_output_tokens'],32768)

    def test_explicit_small_output_target_saves_quota(self):
        made=[]
        class Fake:
            def complete(self,prompt,task):return '{}'
        m=ModelProfile('gemini-3.8-flash',rpm=10,tpm=100000,rpd=30,quality=5,max_output_tokens=65536)
        router=self.make([m],lambda p:(made.append(p.max_output_tokens) or Fake()))
        outcome=router.complete('deep_research','short',output_target=8192,tick=1)
        self.assertEqual(outcome.provider,'gemini:'+m.id)
        self.assertEqual(made,[8192])
        from autogenesis.inference import pacific_day
        usage=self.store.fleet_usage(router.settings.project,m.id,self.now,pacific_day(self.now))
        self.assertEqual(usage['minute_output_tokens'],8192)

    def test_research_cap_bounded_by_gemma_ceiling(self):
        made=[]
        class Fake:
            def complete(self,prompt,task):return '{}'
        m=ModelProfile('gemma-4-31b-it',rpm=30,tpm=16000,rpd=14400,quality=3,max_output_tokens=32768)
        router=self.make([m],lambda p:(made.append(p.max_output_tokens) or Fake()))
        dec=router.complete('deep_research','short',tick=2)
        self.assertEqual(dec.provider,'gemini:'+m.id)
        self.assertEqual(made,[32768])

    def test_failure_switches_model_and_charges_attempt(self):
        made=[]
        class Fake:
            def __init__(self,err):self.err=err
            def complete(self,prompt,task):
                if self.err:raise ModelHTTPError(429)
                return '{}'
        high=ModelProfile('gemini-3.8-flash',rpm=10,tpm=100000,rpd=20,quality=5,max_output_tokens=65536)
        low=ModelProfile('gemini-3.1-flash-lite',rpm=10,tpm=100000,rpd=20,quality=2,max_output_tokens=65536)
        router=self.make([high,low],lambda p:Fake(p.id==high.id))
        dec=router.complete('coding','short',tick=1)
        self.assertEqual(dec.provider,'gemini:'+low.id)
        self.assertGreater(self.store.fleet_cooldown(router.settings.project,high.id),self.now)

    def test_completion_transport_no_tool_calls(self):
        captured=[]
        def transport(request,timeout):
            payload=json.loads(request.data)
            captured.append(payload)
            return {'candidates':[{'content':{'parts':[{'text':'{"source":"def solve(data): return data"}'}]}}]}
        client=GeminiBrain('gemini-3.1-flash-lite','dummy',max_output_tokens=16384,transport=transport)
        self.assertIn('source',client.complete('write code','coding'))
        self.assertEqual(captured[0]['generationConfig']['maxOutputTokens'],16384)
        self.assertNotIn('tools',captured[0])

if __name__=='__main__':unittest.main()
