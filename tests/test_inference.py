"""Offline-only unit and integration tests: never hit Gemini or Ollama."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from autogenesis.brains import assemble
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.inference import (GeminiBrain, HybridRouter, ModelDecision,
                                    ModelFailure, build_cloud_client, decode_goal,
                                    pacific_day, research_prompt)
from autogenesis.store import Store


class FakeModel:
    def __init__(self, goal=None, error=None):
        self.calls=0
        self.goal=goal or assemble('modular_permutation',{'modulus':19,'factor':3})
        self.error=error
        self.max_output_tokens=320

    def propose(self,recent):
        self.calls+=1
        if self.error:
            raise self.error
        return self.goal


class HybridInferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.store=Store(self.home/'state.sqlite3')
        self.addCleanup(self.store.close)

    def mk(self,**kw):
        return HybridRouter(self.store,now=lambda:1_800_000_000.0,**kw)

    def test_default_never_uses_cloud(self):
        spy=FakeModel()
        r=self.mk(cloud=spy,cloud_enabled=False)
        self.assertEqual(r.propose([],1).provider,'procedural')
        self.assertEqual(spy.calls,0)
        self.assertEqual(self.store.inference_usage('gemini',pacific_day(1_800_000_000.0))['attempts'],0)

    def test_missing_tier_confirmation_blocks_cloud(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-key'}):
            with self.assertRaises(ValueError):
                build_cloud_client(enabled=True,confirmed_free=False,model='gemini-3.5-flash-lite')

    def test_missing_key_blocks_cloud(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError):
                build_cloud_client(enabled=True,confirmed_free=True,model='gemini-3.5-flash-lite')

    def test_gemini_request_fixed_origin_and_headers(self):
        received=[]
        def transport(req,timeout):
            received.append((req.full_url,req.headers,req.data,timeout))
            response={'candidates':[{'content':{'parts':[{'text':json.dumps({
                'family':'modular_permutation','parameters':{'modulus':11,'factor':2},
                'hypothesis':'Is this a permutation?'})}]}}]}
            return response
        brain=GeminiBrain('gemini-3.5-flash-lite','test-key',transport=transport)
        goal=brain.propose([])
        self.assertEqual(goal['parameters'],{'modulus':11,'factor':2})
        url,headers,data,_=received[0]
        self.assertEqual(url,'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent')
        self.assertEqual(headers['X-goog-api-key'],'test-key')
        self.assertEqual(json.loads(data)['generationConfig']['responseMimeType'],'application/json')
        self.assertNotIn('test-key',json.dumps(json.loads(data)))
        self.assertNotIn('tools',json.loads(data))

    def test_invalid_model_name_is_blocked(self):
        for name in ('../../secrets','bad name','http://invalid',''):
            with self.subTest(name=name), self.assertRaises(ValueError):
                GeminiBrain(name,'dummy')

    def test_malicious_output_never_executes(self):
        bad={'family':'shell','parameters':{'command':'rm -rf /'},'hypothesis':'Do it'}
        with self.assertRaises(ModelFailure):
            decode_goal(bad)
        for bad_params in ({'modulus':0,'factor':1},{'modulus':14,'factor':-1}):
            with self.assertRaises(ModelFailure):
                decode_goal({'family':'modular_permutation','parameters':bad_params})

    def test_local_first_and_no_cloud_attempt(self):
        local,cloud=FakeModel(),FakeModel()
        router=self.mk(local=local,cloud=cloud,cloud_enabled=True,cloud_model='test-model')
        res=router.propose([],1)
        self.assertEqual(res.provider,'local')
        self.assertEqual((local.calls,cloud.calls),(1,0))

    def test_cloud_fallback_after_local_failure(self):
        local,cloud=FakeModel(error=RuntimeError('simulated unavailability')),FakeModel()
        router=self.mk(local=local,cloud=cloud,cloud_enabled=True,cloud_model='test-model')
        res=router.propose([],1)
        self.assertEqual(res.provider,'gemini')
        self.assertEqual(res.goal['family'],'modular_permutation')
        self.assertEqual((local.calls,cloud.calls),(1,1))
        self.assertEqual(self.store.inference_usage('gemini',pacific_day(1_800_000_000.0))['attempts'],1)

    def test_quota_exhaustion_falls_back_procedurally(self):
        cloud=FakeModel()
        router=self.mk(cloud=cloud,cloud_enabled=True,cloud_model='test-model',cloud_day_limit=1)
        first=router.propose([],1)
        self.assertEqual(first.provider,'gemini')
        second=router.propose([],2)
        self.assertEqual(second.provider,'procedural')
        self.assertEqual(second.reason,'cloud_quota_daily_requests')
        self.assertEqual(cloud.calls,1)

    def test_persistent_budget_after_reopening_store(self):
        day=pacific_day(1_800_000_000.0)
        rid,why=self.store.reserve_inference(provider='gemini',model='model',now=1_800_000_000.0,
                    day_bucket=day,reserved_tokens=500,day_limit=1,minute_limit=5,
                    day_token_limit=50000,minute_token_limit=10000)
        self.assertIsNotNone(rid)
        self.assertEqual(why,'')
        reopened=Store(self.home/'state.sqlite3')
        try:
            rid,why=reopened.reserve_inference(provider='gemini',model='model',now=1_800_000_065.0,
                      day_bucket=day,reserved_tokens=500,day_limit=1,minute_limit=5,
                      day_token_limit=50000,minute_token_limit=10000)
            self.assertIsNone(rid)
            self.assertEqual(why,'daily_requests')
        finally:
            reopened.close()

    def test_token_budget_preflight(self):
        cloud=FakeModel()
        r=self.mk(cloud=cloud,cloud_enabled=True,cloud_model='model',cloud_day_token_limit=1)
        decision=r.propose([],1)
        self.assertEqual(decision.reason,'cloud_quota_daily_tokens')
        self.assertEqual(cloud.calls,0)

    def test_failed_call_counts_toward_quota(self):
        cloud=FakeModel(error=RuntimeError('test error'))
        r=self.mk(cloud=cloud,cloud_enabled=True,cloud_model='model',cloud_day_limit=1)
        self.assertEqual(r.propose([],1).provider,'procedural')
        self.assertEqual(cloud.calls,1)
        self.assertEqual(self.store.inference_usage('gemini',pacific_day(1_800_000_000.0))['attempts'],1)
        self.assertEqual(r.propose([],10).reason,'cloud_quota_daily_requests')
        self.assertEqual(cloud.calls,1)

    def test_minute_limit(self):
        now=1_800_000_000.0
        day=pacific_day(now)
        for i in range(2):
            rid,_=self.store.reserve_inference(provider='gemini',model='model',now=now+i,
                   day_bucket=day,reserved_tokens=500,day_limit=100,minute_limit=2,
                   day_token_limit=50000,minute_token_limit=10000)
            self.assertIsNotNone(rid)
        rid,reason=self.store.reserve_inference(provider='gemini',model='model',now=now+2,
                   day_bucket=day,reserved_tokens=500,day_limit=100,minute_limit=2,
                   day_token_limit=50000,minute_token_limit=10000)
        self.assertIsNone(rid)
        self.assertEqual(reason,'minute_requests')

    def test_pacific_reset_uses_dst_correctly(self):
        # Los Angeles daylight saving period: PDT UTC-7.
        a=datetime(2026,7,1,6,59,tzinfo=timezone.utc).timestamp()
        b=datetime(2026,7,1,7,0,tzinfo=timezone.utc).timestamp()
        self.assertNotEqual(pacific_day(a),pacific_day(b))

    def test_full_engine_cloud_mock_no_network(self):
        cfg=Config(home=self.home,max_experiments=3,interval_seconds=0)
        engine=Autogenesis(cfg)
        try:
            fake=FakeModel()
            engine.router=self.mk(cloud=fake,cloud_enabled=True,cloud_model='test')
            engine.run(3)
            self.assertEqual(engine.store.count(),3)
            self.assertTrue(engine.store.audit()[0])
            self.assertEqual(fake.calls,1)  # only initial cycle; further probes deferred
        finally:
            engine.close()

if __name__=='__main__': unittest.main()
