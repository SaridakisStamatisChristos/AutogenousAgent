"""Offline fleet tests; no real API requests or credentials."""
import json
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch

from autogenesis.brains import assemble
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.fleet import FleetSettings, GeminiFleetRouter, ModelProfile, effective
from autogenesis.inference import GeminiBrain, ModelHTTPError, pacific_day
from autogenesis.store import Store

CONFIG=Path(__file__).parents[1]/'config/models.example.json'
NOW=1_800_000_000.0

class FakeClient:
    def __init__(self,profile,error=None):
        self.id=profile.id
        self.calls=0
        self.error=error
    def propose(self,recent):
        self.calls+=1
        if self.error: raise self.error
        return assemble('prime_gaps', {'limit': 100 + (sum(self.id.encode())%50)})

class FleetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.store=Store(self.home/'state.sqlite3');self.addCleanup(self.store.close)
        self.settings=FleetSettings.load(CONFIG)
        self.store.fleet_initialize()
        self.clients={}

    def make(self,settings=None,**kw):
        s=replace(settings or self.settings,free_tier_confirmed=True)
        def factory(p):
            m=FakeClient(p)
            self.clients[p.id]=m
            return m
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-for-tests'}):
            return GeminiFleetRouter(self.store,s,now=kw.pop('now',lambda:NOW),
                                     client_factory=kw.pop('client_factory',factory),**kw)

    def test_task_budgets_from_config(self):
        self.assertEqual(self.settings.task_output_tokens['ideation'],4096)
        self.assertEqual(self.settings.task_output_tokens['complex_ideation'],8192)
        self.assertEqual(self.settings.task_output_tokens['coding'],32768)
        self.assertEqual(self.settings.task_output_tokens['deep_research'],65536)
        self.assertTrue(all(m.max_output_tokens>=8192 for m in self.settings.models))

    def test_output_cap_allows_large_requests_but_checks_family_limit(self):
        model=ModelProfile.from_dict({'id':'gemini-3.8-flash','rpm':5,'tpm':250000,'rpd':20,'quality':5,'max_output_tokens':65536})
        self.assertEqual(model.max_output_tokens,65536)
        with self.assertRaises(ValueError):
            ModelProfile.from_dict({'id':'gemma-4-31b-it','rpm':5,'tpm':250000,'rpd':20,'quality':5,'max_output_tokens':65536})

    def test_small_and_large_task_budget_are_separately_reserved(self):
        m=ModelProfile('one',rpm=15,tpm=250000,rpd=500,quality=3,max_output_tokens=32768)
        r=self.make(replace(self.settings,models=(m,),safety_fraction=1))
        small=r._candidate_order(2,1,NOW,'tiny')
        large=r._candidate_order(5,13,NOW,'tiny')
        self.assertEqual(small[0][2],4096)
        self.assertEqual(large[0][2],8192)
        self.assertLess(small[0][1],large[0][1])

    def test_low_tpm_gemma_never_uses_more_than_task_budget(self):
        m=ModelProfile('gemma-4-31b-it',rpm=30,tpm=16000,rpd=14000,quality=3,max_output_tokens=8192)
        r=self.make(replace(self.settings,models=(m,),safety_fraction=.9))
        self.assertEqual(r._candidate_order(5,13,NOW,'tiny')[0][2],8192)
        self.assertLess(r._candidate_order(5,13,NOW,'tiny')[0][1],int(m.tpm*.9))

    def test_client_receives_task_output_budget(self):
        m=ModelProfile('one',rpm=10,tpm=250000,rpd=100,quality=3,max_output_tokens=32768)
        caps=[]
        def factory(profile):
            caps.append(profile.max_output_tokens)
            return FakeClient(profile)
        r=self.make(replace(self.settings,models=(m,),safety_fraction=1),client_factory=factory)
        self.assertEqual(r.propose([],1).provider,'gemini:one')
        recent=[{'status':'rejected','family':'prime_gaps','title':'x'} for _ in range(6)]
        r.propose(recent,13)
        self.assertEqual(caps,[4096,8192])

    def test_larger_gemini_payload_generation_config(self):
        seen=[]
        def transport(request,timeout):
            seen.append(json.loads(request.data))
            return {'candidates':[{'content':{'parts':[{'text':json.dumps({'family':'prime_gaps','parameters':{'limit':151},'hypothesis':'? '})}]}}]}
        client=GeminiBrain('gemini-3.8-flash','dummy',max_output_tokens=8192,transport=transport)
        self.assertEqual(client.propose([])['family'],'prime_gaps')
        self.assertEqual(seen[0]['generationConfig']['maxOutputTokens'],8192)

    def test_screenshot_models_are_configured(self):
        self.assertEqual(len(self.settings.models),9)
        model={m.id:m for m in self.settings.models}
        self.assertEqual(model['gemini-3.5-flash-lite'].rpd,500)
        self.assertEqual(model['gemini-3.1-flash-lite'].rpm,15)
        self.assertEqual(model['gemini-3.8-flash'].rpd,20)
        self.assertEqual(model['gemma-4-31b-it'].rpd,14400)
        self.assertEqual(model['gemma-4-26b-a4b-it'].tpm,16000)
        self.assertEqual(sum(m.rpd for m in self.settings.models),29900)

    def test_launch_requires_explicit_free_tier_confirmation(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'dummy'}):
            with self.assertRaises(ValueError): GeminiFleetRouter(self.store,self.settings)
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError): GeminiFleetRouter(self.store,replace(self.settings,free_tier_confirmed=True))

    def test_model_config_validation(self):
        for value in (0,-1,'5',True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    ModelProfile.from_dict({'id':'test-model','rpd':value,'rpm':5,'tpm':10000,'quality':2})
        with self.assertRaises(ValueError):
            ModelProfile.from_dict({'id':'../../attack','rpd':5,'rpm':5,'tpm':10000,'quality':2})

    def test_model_choice_prefers_high_volume_for_simple_research(self):
        r=self.make()
        decision=r.propose([],1)
        self.assertEqual(decision.provider,'gemini:gemma-4-26b-a4b-it')
        self.assertEqual(len(self.clients),1)

    def test_model_choice_uses_higher_quality_on_difficult_research(self):
        recent=[{'status':'rejected','family':'prime_gaps','title':'x'} for _ in range(6)]
        r=self.make()
        dec=r.propose(recent,13)
        self.assertEqual(dec.provider,'gemini:gemini-3.8-flash')
        self.assertIn('complexity_5',dec.reason)

    def test_daily_quota_exhaustion_switches_to_another_model(self):
        simple=ModelProfile('a-simple',rpm=10,tpm=20000,rpd=1,quality=2)
        other=ModelProfile('b-simple',rpm=10,tpm=20000,rpd=8,quality=2)
        s=replace(self.settings,safety_fraction=1,models=(simple,other))
        r=self.make(s)
        # Force first model by priority, but only one request a day.
        a=replace(simple,priority=2)
        r=self.make(replace(s,models=(a,other)))
        self.assertEqual(r.propose([],1).provider,'gemini:a-simple')
        self.assertEqual(r.propose([],2).provider,'gemini:b-simple')

    def test_per_model_minute_quota_and_daily_persistence(self):
        m=ModelProfile('small',rpm=1,tpm=5000,rpd=2,quality=2)
        s=replace(self.settings,safety_fraction=1,models=(m,))
        claimed,why=self.store.fleet_reserve(s,m,now=NOW,reserved_tokens=500)
        self.assertIsNotNone(claimed)
        self.assertEqual(self.store.fleet_reserve(s,m,now=NOW+1,reserved_tokens=500)[1],'model_rpm')
        self.assertEqual(self.store.fleet_reserve(s,m,now=NOW+61,reserved_tokens=500)[1],'')
        reopened=Store(self.home/'state.sqlite3');reopened.fleet_initialize()
        try:
            self.assertEqual(reopened.fleet_reserve(s,m,now=NOW+122,reserved_tokens=500)[1],'model_rpd')
        finally: reopened.close()

    def test_model_tpm_limit_prevents_a_request_before_network(self):
        m=ModelProfile('tiny',rpm=100,tpm=10,rpd=100,quality=2)
        s=replace(self.settings,safety_fraction=1,models=(m,))
        r=self.make(s)
        self.assertEqual(r.propose([],1).provider,'procedural')
        self.assertEqual(self.clients,{})

    def test_shared_project_rpd_cap(self):
        m1=ModelProfile('one',rpm=10,tpm=20000,rpd=20,quality=2)
        m2=ModelProfile('two',rpm=10,tpm=20000,rpd=20,quality=3)
        s=replace(self.settings,models=(m1,m2),safety_fraction=1,project_rpd=1)
        self.assertIsNotNone(self.store.fleet_reserve(s,m1,now=NOW,reserved_tokens=300)[0])
        self.assertEqual(self.store.fleet_reserve(s,m2,now=NOW+5,reserved_tokens=300)[1],'project_rpd')

    def test_failed_requests_still_count_and_cooldown_persists(self):
        m=ModelProfile('429-model',rpm=10,tpm=20000,rpd=20,quality=2)
        s=replace(self.settings,models=(m,),safety_fraction=1)
        obj=FakeClient(m,error=ModelHTTPError(429))
        router=self.make(s,client_factory=lambda model:obj)
        self.assertEqual(router.propose([],1).provider,'procedural')
        self.assertEqual(self.store.fleet_usage(s.project,m.id,NOW,pacific_day(NOW))['day_requests'],1)
        self.assertGreater(self.store.fleet_cooldown(s.project,m.id),NOW)
        self.assertEqual(router.propose([],2).provider,'procedural')
        self.assertEqual(obj.calls,1)

    def test_429_fails_over_to_other_model_in_same_cycle(self):
        first=ModelProfile('first',rpm=10,tpm=20000,rpd=2,quality=2,priority=2)
        second=ModelProfile('second',rpm=10,tpm=20000,rpd=2,quality=2)
        s=replace(self.settings,models=(first,second),safety_fraction=1)
        def factory(m):
            client=FakeClient(m,error=ModelHTTPError(429) if m.id=='first' else None)
            self.clients[m.id]=client;return client
        router=self.make(s,client_factory=factory)
        self.assertEqual(router.propose([],1).provider,'gemini:second')
        self.assertEqual(self.clients['first'].calls,1)

    def test_pacific_day_resets_daily_cap_but_not_before_midnight(self):
        a=datetime(2026,7,1,6,59,tzinfo=timezone.utc).timestamp()
        b=datetime(2026,7,1,7,0,tzinfo=timezone.utc).timestamp()
        m=ModelProfile('reset',rpm=10,tpm=20000,rpd=1,quality=2)
        s=replace(self.settings,models=(m,),safety_fraction=1)
        self.assertIsNotNone(self.store.fleet_reserve(s,m,now=a,reserved_tokens=200)[0])
        self.assertEqual(self.store.fleet_reserve(s,m,now=a+0.5,reserved_tokens=200)[1],'model_rpd')
        self.assertIsNotNone(self.store.fleet_reserve(s,m,now=b,reserved_tokens=200)[0])

    def test_gemma_transport_omits_json_mode_and_parses_fenced_json(self):
        seen=[]
        def transport(request,timeout):
            seen.append(json.loads(request.data))
            return {'candidates':[{'content':{'parts':[{'text':'```json\n'+json.dumps({
                'family':'prime_gaps','parameters':{'limit':150},'hypothesis':'Gap size?'})+'\n```'}]}}]}
        brain=GeminiBrain('gemma-4-26b-a4b-it','dummy',transport=transport)
        self.assertEqual(brain.propose([])['family'],'prime_gaps')
        self.assertNotIn('responseMimeType',seen[0]['generationConfig'])

    def test_models_status_never_contacts_provider(self):
        router=self.make()
        items=router.status()
        self.assertEqual(len(items),9)
        self.assertEqual(self.clients,{})
        self.assertEqual(items[0]['used_day'],0)

    def test_autonomous_engine_with_mock_fleet(self):
        s=replace(self.settings,free_tier_confirmed=True)
        cfg_file=self.home/'models.json'
        cfg_file.write_text(json.dumps({**json.loads(CONFIG.read_text()),'free_tier_confirmed':True}))
        with patch.dict(os.environ,{'GEMINI_API_KEY':'dummy'}):
            engine=Autogenesis(Config(home=self.home,fleet_config_path=cfg_file,max_experiments=4,interval_seconds=0))
            try:
                engine.router.client_factory=lambda model:FakeClient(model)
                outcomes=engine.run(4)
                self.assertEqual(len(outcomes),4)
                self.assertEqual(engine.store.count(),4)
                self.assertTrue(engine.store.audit()[0])
                self.assertGreater(sum(x['used_day'] for x in engine.router.status()),0)
            finally:engine.close()

if __name__=='__main__': unittest.main()

class FleetExtraQuotaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(Path(self.tmp.name)/'state.db');self.addCleanup(self.store.close)
        self.store.fleet_initialize()
        self.settings=FleetSettings.load(CONFIG)

    def test_project_minute_and_token_limits(self):
        m1=ModelProfile('one',rpm=100,tpm=30000,rpd=100,quality=2)
        m2=ModelProfile('two',rpm=100,tpm=30000,rpd=100,quality=2)
        s=replace(self.settings,safety_fraction=1,models=(m1,m2),project_rpm=1,project_tpm=500)
        self.assertIsNotNone(self.store.fleet_reserve(s,m1,now=NOW,reserved_tokens=300)[0])
        self.assertEqual(self.store.fleet_reserve(s,m2,now=NOW+5,reserved_tokens=100)[1],'project_rpm')
        s=replace(s,project_rpm=50)
        self.assertEqual(self.store.fleet_reserve(s,m2,now=NOW+5,reserved_tokens=300)[1],'project_tpm')

    def test_disabled_model_is_not_selected(self):
        m=ModelProfile('only-disabled',rpm=10,tpm=30000,rpd=100,quality=2,enabled=False)
        s=replace(self.settings,safety_fraction=1,models=(m,),free_tier_confirmed=True)
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake'}):
            router=GeminiFleetRouter(self.store,s,now=lambda:NOW,
                                     client_factory=lambda _:self.fail('network called'))
        self.assertEqual(router.propose([],1).provider,'procedural')

    def test_distinct_projects_have_separate_quotas(self):
        m=ModelProfile('shared-id',rpm=10,tpm=20000,rpd=1,quality=2)
        a=replace(self.settings,project='project-a',safety_fraction=1,models=(m,))
        b=replace(a,project='project-b')
        self.assertIsNotNone(self.store.fleet_reserve(a,m,now=NOW,reserved_tokens=300)[0])
        self.assertIsNotNone(self.store.fleet_reserve(b,m,now=NOW,reserved_tokens=300)[0])
