"""Campaign C contract, provider and adversarial integration gates (no live keys)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autogenesis.brains import assemble
from autogenesis.cognition import (CallBudget, decode_plan, decode_review, history_page,
                                   shared_context, strict_json)
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.fleet import FleetSettings, GeminiFleetRouter, ModelProfile
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.inference import HybridRouter, pacific_day
from autogenesis.labs import run, independently_verify
from autogenesis.store import Store

NOW = 1_800_000_000.0
CONFIG = Path(__file__).resolve().parents[1]/'config/models.example.json'
REVIEW = '{"accept":true,"reason":"ok"}'


def step(limit, after=()):
    return {'family':'prime_gaps','parameters':{'limit':limit},'after':list(after)}


def plan(*steps):
    return json.dumps({'steps':list(steps)})


class FakeClient:
    def __init__(self, model, handler, calls):
        self.model, self.handler, self.calls = model, handler, calls

    def complete(self,prompt,task):
        self.calls.append((self.model.id,task,prompt,self.model.max_output_tokens))
        return self.handler(self.model.id,task,prompt)


class CognitiveContracts(unittest.TestCase):
    def decode(self, raw, *, allowed=('prime_gaps',), capacity=4, exists=lambda *_:False):
        return decode_plan(raw,allowed=allowed,max_steps=capacity,exists=exists)

    def test_graph_contract(self):
        graph = self.decode(plan(step(150),step(250,[0]),step(350,[0]),step(450,[2,1])))
        self.assertEqual([x.after for x in graph],[(),(0,),(0,),(1,2)])
        self.assertEqual(graph[3].candidate,assemble('prime_gaps',{'limit':450}))

    def test_strict_json_and_size(self):
        for raw in ('{"steps":[],"steps":[]}', '{"x":NaN}', '{"x":Infinity}', '{"x":1e999}', '{"x":1.0}',
                    ' '*16385+'{}', '['*2000+']'*2000, '\ud800', 123):
            with self.subTest(raw=str(raw)[:30]), self.assertRaises((ValueError,TypeError)):
                strict_json(raw)

    def test_nesting_scanner_ignores_escaped_quoted_brackets(self):
        value={'x':'escaped quote \" and brackets '+('['*30)}
        self.assertEqual(strict_json(json.dumps(value)),value)

    def test_exhaustive_small_graphs_against_reachability_oracle(self):
        # Independently enumerate every backward-edge subset for n=1..4.
        cases=accepted=0
        for n in range(1,5):
            edges=[(a,b) for a in range(n) for b in range(a)]
            for mask in range(1<<len(edges)):
                chosen={edge for i,edge in enumerate(edges) if mask & (1<<i)}
                reach={0}
                while True:
                    expanded=reach | {a for a,b in chosen if b in reach}
                    if expanded==reach:break
                    reach=expanded
                oracle=len(reach)==n
                raw=plan(*(step(100+100*a, sorted(b for x,b in chosen if x==a)) for a in range(n)))
                try:self.decode(raw);actual=True
                except ValueError:actual=False
                self.assertEqual(actual,oracle,(n,chosen))
                cases+=1;accepted+=actual
        self.assertEqual((cases,accepted),(75,26))

    def test_invalid_graphs(self):
        inputs = [plan(),plan(step(100),step(100,[0])),plan(step(100,[0])),
                  plan(step(100),step(200,[1])),plan(step(100),step(200,[])),
                  plan(step(100),step(200,[True])),plan(step(100),step(200,[0,0])),
                  plan(step(100),step(200,[-1])),plan(step(99)),plan(step(5001)),
                  plan(step(True)),plan(step(100.0)),plan({**step(100),'command':'anything'}),
                  plan({'family':['prime_gaps'],'parameters':{'limit':100},'after':[]}),
                  plan({'family':'code_challenge','parameters':{'challenge':0,'seed':1},'after':[]}),
                  '{"steps":[{"family":"prime_gaps","parameters":{"limit":100,"limit":101},"after":[]}]}' ]
        for raw in inputs:
            with self.subTest(raw=raw[:90]),self.assertRaises(ValueError):
                self.decode(raw)
        with self.assertRaises(ValueError): self.decode(plan(step(100),step(200,[0])),capacity=1)
        with self.assertRaises(ValueError): self.decode(plan(step(100)),exists=lambda *_:True)

    def test_review_contract(self):
        self.assertTrue(decode_review(REVIEW)['accept'])
        self.assertFalse(decode_review('{"accept":false,"reason":"scope"}')['accept'])
        for raw in ('{"accept":1,"reason":"ok"}', '{"accept":"true","reason":"ok"}',
                    '{"accept":false,"reason":"ok"}', '{"accept":true,"reason":"scope"}',
                    '{"accept":true,"reason":"ok","steps":[]}', '{"accept":false,"reason":[]}',
                    '{"accept":true,"accept":false,"reason":"scope"}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError): decode_review(raw)

    def test_config_contract(self):
        for key,value in [('cognitive',1),('cognitive_max_steps',0),('cognitive_max_steps',5),
                          ('cognitive_max_steps',True),('cognitive_call_budget',1),('cognitive_call_budget',9)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError): Config(Path('.'),**{key:value})
        for limit in (-1,9,True,2.0):
            with self.assertRaises(ValueError):CallBudget(limit)
        budget=CallBudget(1);budget.consume()
        with self.assertRaises(RuntimeError):budget.consume()


class CognitiveIntegration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)/'habitat'
        self.calls=[]
        self.engine=None
        self.addCleanup(self.close)

    def close(self):
        if self.engine is not None:
            self.engine.close();self.engine=None

    def open(self,**kwargs):
        self.close()
        settings={'cognitive':True,'enable_coding':False,'interval_seconds':0}
        settings.update(kwargs)
        self.engine=Autogenesis(Config(home=self.home,**settings))
        return self.engine

    def settings(self,**kwargs):
        profiles=(ModelProfile('fixture-a',100,200000,100,3),ModelProfile('fixture-b',100,200000,100,3))
        fields=dict(project='cognitive-test',enabled=True,free_tier_confirmed=True,safety_fraction=1,
                    project_rpm=100,project_tpm=200000,project_rpd=100,project_output_tpm=100000,
                    max_attempts_per_cycle=2,models=profiles)
        fields.update(kwargs)
        return replace(FleetSettings.load(CONFIG),**fields)

    def fleet(self,e,handler,settings=None,local=None):
        settings=settings or self.settings()
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-not-a-real-key'}):
            router=GeminiFleetRouter(e.store,settings,local=local,now=lambda:NOW,
                client_factory=lambda m:FakeClient(m,handler,self.calls))
        e.router=router
        return router

    def journal(self,e,kind):
        return [r['data'] for r in history_page(e.store,limit=200) if r['type']==kind]

    def drain(self,e,cycles=100):
        with contextlib.redirect_stdout(io.StringIO()):e.run(cycles)

    def finish_single(self,e,limit=201):
        founder=e.store.role_id('generalist') or e.store.agent('origin','generalist',1)
        tick=e.store.latest_tick()+1
        gid=e.schedule_candidate(tick,founder,assemble('prime_gaps',{'limit':limit}))
        task=e.scheduler.claim('execute',tick,1e15,families=('prime_gaps',),goal_id=gid)
        e._execute_task(task,tick)
        self.assertEqual(e._verify_one(tick+1,founder),'verified')
        return gid

    def test_model_plan_real_scheduler_and_verification(self):
        e=self.open(max_experiments=3)
        p=plan(step(200),step(300,[0]),step(400,[0,1]))
        self.fleet(e,lambda m,t,_:p if t=='cognitive_plan' else REVIEW)
        self.assertIn('3 goals',e.cycle().activity)
        self.assertEqual([t for _,t,_,_ in self.calls],['cognitive_plan','cognitive_review'])
        self.assertEqual([cap for *_,cap in self.calls],[2048,512])
        self.assertEqual(e.store.count('proposed'),3)
        self.assertEqual(e.scheduler.counts(),{'queued':6})
        self.assertEqual(e.scheduler._deps(e.scheduler.task_for(2,'execute')['id']),[e.scheduler.task_for(1,'verify')['id']])
        self.assertEqual(e.scheduler._deps(e.scheduler.task_for(3,'execute')['id']),[e.scheduler.task_for(1,'verify')['id'],e.scheduler.task_for(2,'verify')['id']])
        self.drain(e)
        self.assertEqual(e.store.count('verified'),3)
        self.assertEqual(e.scheduler.counts(),{'succeeded':6})
        self.assertEqual(len(self.calls),2)
        result=self.journal(e,'cognitive_finished')[0]
        self.assertEqual((result['mode'],result['calls_used'],result['goal_ids']),('model_reviewed',2,[1,2,3]))
        self.assertTrue(e.store.audit()[0],e.store.audit())
        states=e.store.db.execute('SELECT task_label,state FROM fleet_requests ORDER BY id').fetchall()
        self.assertEqual([tuple(r) for r in states],[('cognitive_plan','success'),('cognitive_review','success')])

    def test_real_gemini_request_path_with_mocked_http_transport(self):
        from autogenesis.inference import GeminiBrain
        e=self.open(max_experiments=1)
        s=self.settings(models=(ModelProfile('gemini-2.5-flash',100,200000,100,3),))
        requests=[]
        def transport(req,timeout):
            payload=json.loads(req.data)
            requests.append((req.full_url,payload,timeout))
            prompt=payload['contents'][0]['parts'][0]['text']
            answer=plan(step(200)) if 'ROLE: planner.' in prompt else REVIEW
            return {'candidates':[{'content':{'parts':[{'thought':True,'text':'hidden'},{'text':answer}]}}]}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'fake-not-a-real-key'}):
            e.router=GeminiFleetRouter(e.store,s,now=lambda:NOW,client_factory=lambda m:GeminiBrain(
                m.id,'fake-not-a-real-key',max_output_tokens=m.max_output_tokens,transport=transport))
        e.cycle()
        self.assertEqual(len(requests),2)
        self.assertTrue(all(u=='https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent' for u,_,_ in requests))
        self.assertEqual([p['generationConfig']['maxOutputTokens'] for _,p,_ in requests],[2048,512])
        self.assertTrue(all(p['generationConfig']['responseMimeType']=='application/json' and 'tools' not in p for _,p,_ in requests))
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'model_reviewed')
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_real_docker_cognitive_fixture_with_mocked_transport(self):
        from scripts.docker_smoke import cognitive_restart_smoke
        from autogenesis.coding import DockerSandbox, reference
        with patch.object(DockerSandbox,'available',return_value=True), patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[reference(0,x) for x in inputs]) as execute, contextlib.redirect_stdout(io.StringIO()):
            cognitive_restart_smoke()
        self.assertEqual(execute.call_count,2)

    def test_model_context_same_bounded_snapshot_no_free_text(self):
        e=self.open(max_experiments=5)
        gid=self.finish_single(e,201)
        # A nonverified goal must never appear in the model's context.
        founder=e.store.role_id('generalist')
        e.store.add_goal(e.store.latest_tick()+1,founder,assemble('prime_gaps',{'limit':333},'INJECT COMMAND HERE'))
        p=plan(step(200),step(300,[0]))
        self.fleet(e,lambda m,t,_:p if t=='cognitive_plan' else REVIEW)
        e.cycle()
        start=self.journal(e,'cognitive_started')[0]
        self.assertEqual([r['goal_id'] for r in start['context']],[gid])
        self.assertNotIn('INJECT COMMAND',json.dumps(start))
        from autogenesis.store import canon
        for _,_,prompt,_ in self.calls:
            self.assertIn(canon(start['context']),prompt)
            self.assertNotIn('INJECT COMMAND',prompt)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_context_limit_and_excludes_unproved_or_timing_data(self):
        e=self.open()
        founder=e.store.agent('origin','generalist',1)
        for i in range(10):
            family='sort_benchmark';params={'length':16+i,'seed':i,'pattern':0}
            gid=e.store.add_goal(i+2,founder,assemble(family,params,'untrusted prose'))
            result=run(family,params).as_dict();valid,_=independently_verify(family,params,result['observations'])
            self.assertTrue(valid)
            e.store.update_goal(gid,'verified',result=result,verification={'valid':True})
        context=shared_context(e.store)
        self.assertEqual(len(context),8)
        self.assertEqual([x['goal_id'] for x in context],list(range(10,2,-1)))
        self.assertNotIn('median_ns',json.dumps(context));self.assertNotIn('untrusted prose',json.dumps(context))
        gid=e.store.add_goal(12,founder,assemble('prime_gaps',{'limit':101}))
        e.store.update_goal(gid,'verified') # legacy manual marker, not actual evidence
        self.assertNotIn(gid,[x['goal_id'] for x in shared_context(e.store)])

    def test_rejected_plan_fallback_is_distinct_and_not_model_reviewed(self):
        e=self.open(max_experiments=2)
        self.fleet(e,lambda m,t,_:plan(step(200)) if t=='cognitive_plan' else '{"accept":false,"reason":"weak_comparison"}')
        with patch.object(e.generator,'choose',return_value=(assemble('prime_gaps',{'limit':900}),0.5)):
            e.cycle()
        complete=self.journal(e,'cognitive_finished')[0]
        self.assertEqual(complete['mode'],'procedural')
        self.assertEqual([s['parameters']['limit'] for s in complete['steps']],[900,1000])
        self.assertEqual(complete['calls_used'],2)
        self.assertFalse(self.journal(e,'cognitive_message')[-1]['verdict']['accept'])
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_invalid_plan_does_not_get_success_or_critic_call(self):
        e=self.open(max_experiments=1)
        self.fleet(e,lambda *_:plan(step(True)))
        e.cycle()
        self.assertEqual(len(self.calls),1)
        self.assertEqual(e.store.db.execute('SELECT state FROM fleet_requests').fetchone()[0],'failed')
        self.assertFalse(self.journal(e,'cognitive_message'))
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'procedural')
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_review_quota_exhaustion_fails_closed(self):
        e=self.open(max_experiments=1)
        self.fleet(e,lambda *_:plan(step(200)),settings=self.settings(project_rpm=1))
        e.cycle()
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'procedural')
        self.assertIsNone(self.journal(e,'cognitive_message')[-1]['verdict'])
        self.assertEqual(e.store.db.execute('SELECT COUNT(*) FROM fleet_requests').fetchone()[0],1)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_round_shared_budget_reserves_critic_slot_and_failover(self):
        e=self.open(cognitive_call_budget=4,max_experiments=1)
        n=0
        def handler(m,t,_):
            nonlocal n
            if t=='cognitive_plan':
                n+=1
                return 'invalid' if n==1 else plan(step(200))
            return REVIEW
        self.fleet(e,handler,settings=self.settings(max_attempts_per_cycle=3))
        e.cycle()
        self.assertEqual([x[1] for x in self.calls],['cognitive_plan','cognitive_plan','cognitive_review'])
        self.assertNotEqual(self.calls[0][0],self.calls[1][0])
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['calls_used'],3)
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'model_reviewed')
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_single_attempt_fleet_skips_unreviewable_model_plan(self):
        e=self.open(max_experiments=1)
        self.fleet(e,lambda *_:self.fail('model should not be called'),settings=self.settings(max_attempts_per_cycle=1))
        e.cycle()
        self.assertEqual(self.calls,[])
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['calls_used'],0)

    def test_reviewer_cannot_dispatch_or_rewrite(self):
        e=self.open(max_experiments=1)
        self.fleet(e,lambda m,t,_:plan(step(200)) if t=='cognitive_plan' else '{"accept":true,"reason":"ok","steps":[]}')
        e.cycle()
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'procedural')
        states=e.store.db.execute('SELECT task_label,state FROM fleet_requests ORDER BY id').fetchall()
        self.assertEqual([tuple(r) for r in states],[('cognitive_plan','success'),('cognitive_review','failed')])

    def test_capacity_daily_and_lifetime_limits(self):
        e=self.open(max_pending_tasks=2,max_experiments=4,daily_experiment_limit=1,max_agents=1)
        self.fleet(e,lambda m,t,_:plan(step(200)) if t=='cognitive_plan' else REVIEW)
        e.cycle()
        self.assertEqual(self.journal(e,'cognitive_started')[0]['capacity'],1)
        self.assertEqual(e.store.count(),1)
        self.assertEqual(len(e.store.agents()),1)
        self.drain(e)
        self.assertEqual(e.store.count('verified'),1);self.assertEqual(len(self.calls),2)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_unavailable_coding_not_in_plan_even_with_proposal_only_flag(self):
        e=self.open(enable_coding=True,coding_proposals_without_sandbox=True,max_experiments=1)
        e.sandbox_ready=False
        code=plan({'family':'code_challenge','parameters':{'challenge':0,'seed':1},'after':[]})
        self.fleet(e,lambda *_:code)
        e.cycle()
        self.assertNotIn('code_challenge',self.journal(e,'cognitive_started')[0]['allowed'])
        self.assertEqual(e.scheduler.active_family('code_challenge'),0)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_atomic_plan_failure_and_restart_aborts_without_admission(self):
        e=self.open(max_experiments=2)
        p=plan(step(200),step(300,[0]))
        self.fleet(e,lambda m,t,_:p if t=='cognitive_plan' else REVIEW)
        original=e.schedule_candidate
        count=0
        def schedule(*a,**kw):
            nonlocal count
            count+=1
            if count==2:raise RuntimeError('injected admission failure')
            return original(*a,**kw)
        with patch.object(e,'schedule_candidate',side_effect=schedule),self.assertRaisesRegex(RuntimeError,'injected'):
            e.cycle()
        self.assertEqual(e.store.count(),0);self.assertEqual(e.scheduler.counts(),{})
        self.assertTrue(e.store.audit()[0],e.store.audit())
        e=self.open(max_experiments=2)
        self.assertEqual(self.journal(e,'cognitive_aborted')[0]['reason'],'interrupted_before_atomic_admission')
        self.assertEqual(e.store.db.execute('SELECT COUNT(*) FROM fleet_requests').fetchone()[0],2)
        self.drain(e);self.assertEqual(e.store.count('verified'),2)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_same_process_retry_aborts_incomplete_round_first(self):
        e=self.open(max_experiments=2)
        original=e.schedule_candidate
        with patch.object(e,'schedule_candidate',side_effect=RuntimeError('injected failure')),self.assertRaises(RuntimeError):
            e.cycle()
        self.assertEqual(e.store.count(),0)
        self.assertIn('cognitive plan admitted',e.cycle().activity)
        self.assertEqual(len(self.journal(e,'cognitive_aborted')),1)
        self.drain(e)
        self.assertEqual(e.store.count('verified'),2)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_real_process_exit_preserves_reservation_and_aborts_round(self):
        # Exit in the provider call after the durable pre-I/O reservation.
        script='''
import os,sys
from pathlib import Path
from dataclasses import replace
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.fleet import FleetSettings, GeminiFleetRouter, ModelProfile
os.environ['GEMINI_API_KEY']='fake'
e=Autogenesis(Config(home=Path(sys.argv[1]),cognitive=True,enable_coding=False,interval_seconds=0))
s=replace(FleetSettings.load(Path('config/models.example.json')),free_tier_confirmed=True,project='crash-test',models=(ModelProfile('fixture',10,100000,100,3),))
class Crash:
    def complete(self,*a): os._exit(73)
e.router=GeminiFleetRouter(e.store,s,client_factory=lambda m:Crash(),now=lambda:1800000000.0)
e.cycle()
'''
        r=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=30)
        self.assertEqual(r.returncode,73,r.stderr.decode())
        e=self.open(max_experiments=1)
        self.assertEqual(e.store.count(),0)
        self.assertEqual(e.store.db.execute('SELECT state FROM fleet_requests').fetchone()[0],'reserved')
        self.assertEqual(len(self.journal(e,'cognitive_aborted')),1)
        self.drain(e)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_real_process_exit_during_atomic_admission(self):
        script='''
import os,sys
from pathlib import Path
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
from unittest.mock import patch
e=Autogenesis(Config(home=Path(sys.argv[1]),cognitive=True,enable_coding=False,interval_seconds=0,max_experiments=2))
original=e.schedule_candidate
n=0
def crash(*a,**k):
    global n
    n+=1
    result=original(*a,**k)
    if n==1: os._exit(74)
    return result
with patch.object(e.generator,'choose',return_value=(assemble('prime_gaps',{'limit':800}),0.5)),patch.object(e,'schedule_candidate',side_effect=crash): e.cycle()
'''
        r=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=30)
        self.assertEqual(r.returncode,74,r.stderr.decode())
        e=self.open(max_experiments=2)
        self.assertEqual(e.store.count(),0);self.assertEqual(e.scheduler.counts(),{})
        self.assertEqual(len(self.journal(e,'cognitive_aborted')),1)
        self.drain(e);self.assertEqual(e.store.count('verified'),2)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_adaptive_role_reliability_uses_recent_persistent_validated_outcomes(self):
        e=self.open(max_experiments=1)
        settings=self.settings()
        router=self.fleet(e,lambda m,t,_:plan(step(200)) if t=='cognitive_plan' else REVIEW,settings=settings)
        a,b=settings.models
        for i in range(36):
            for model,state in [(a,'success'),(b,'failed')]:
                claim,_=e.store.fleet_reserve(settings,model,now=NOW-3600-i*61,input_tokens=100,output_tokens=256,task_label='cognitive_plan')
                self.assertIsNotNone(claim);e.store.fleet_finish(claim,state)
        self.assertAlmostEqual(e.store.fleet_task_reliability(settings.project,a.id,'cognitive_plan'),34/36)
        self.assertAlmostEqual(e.store.fleet_task_reliability(settings.project,b.id,'cognitive_plan'),2/36)
        self.assertEqual(e.store.fleet_task_reliability(settings.project,a.id,'cognitive_review'),0.5)
        e=self.open(max_experiments=1)
        self.fleet(e,lambda m,t,_:plan(step(200)) if t=='cognitive_plan' else REVIEW,settings=settings)
        e.cycle()
        self.assertEqual(self.calls[0][0],a.id)
        self.assertEqual(len(self.calls),2)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_adaptation_cannot_override_disabled_model_or_hard_limits(self):
        e=self.open(max_experiments=1)
        s=self.settings(project_rpd=1)
        a,b=s.models
        self.fleet(e,lambda *_:plan(step(200)),settings=replace(s,models=(replace(a,enabled=False),b)))
        e.cycle()
        self.assertEqual(len(self.calls),1);self.assertEqual(self.calls[0][0],b.id)
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'procedural')

    def test_legacy_local_role_budget_and_no_retries_beyond_cap(self):
        e=self.open(max_experiments=1,max_llm_calls=1)
        calls=[]
        class Local:
            def complete(self,prompt,task,cap):
                calls.append((task,cap));return plan(step(200))
        e.router=HybridRouter(e.store,local=Local(),local_max_calls=1)
        e.cycle()
        self.assertEqual(calls,[('cognitive_plan',2048)])
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'procedural')
        self.assertEqual(e.router.local_calls,1)

    def test_legacy_cloud_uses_original_quota_ledger(self):
        e=self.open(max_experiments=1)
        calls=[]
        class Cloud:
            max_output_tokens=512
            def complete(self,prompt,task):
                calls.append(task);return plan(step(200)) if task=='cognitive_plan' else REVIEW
        e.router=HybridRouter(e.store,cloud=Cloud(),cloud_enabled=True,cloud_model='fixture',
                now=lambda:NOW,cloud_minute_limit=2,cloud_day_token_limit=50000,cloud_minute_token_limit=10000)
        e.cycle()
        self.assertEqual(calls,['cognitive_plan','cognitive_review'])
        self.assertEqual(e.store.inference_usage('gemini',pacific_day(NOW))['attempts'],2)
        self.assertEqual(self.journal(e,'cognitive_finished')[0]['mode'],'model_reviewed')

    def test_disabled_fleet_local_attempt_once_not_twice(self):
        e=self.open(max_experiments=1)
        calls=[]
        class BadLocal:
            def complete(self,*_):calls.append(1);raise ValueError('invalid')
        self.fleet(e,lambda *_:self.fail('network disabled'),settings=self.settings(enabled=False,routing='local_first'),local=BadLocal())
        e.cycle();self.assertEqual(calls,[1]);self.assertEqual(self.calls,[])

    def test_client_cache_bounded(self):
        e=self.open()
        r=self.fleet(e,lambda *_:REVIEW)
        m=r.settings.models[0]
        for cap in range(256,400):r._client(m,cap)
        self.assertEqual(len(r.clients),64)
        self.assertNotIn((m.id,256),r.clients)
        self.assertIn((m.id,399),r.clients)

    def test_audit_rejects_hash_valid_but_semantically_invalid_journal(self):
        e=self.open()
        e.store.event(1,'cognitive_started',{'round':1,'context':[],'allowed':['prime_gaps'],'capacity':1,'call_budget':2})
        e.store.event(1,'cognitive_finished',{'round':1,'mode':'model_reviewed','calls_used':2,'steps':[],'goal_ids':[]})
        ok,reason=e.store.audit()
        self.assertFalse(ok);self.assertIn('cognitive journal mismatch',reason)

    def test_cognitive_history_pagination_and_snapshot(self):
        e=self.open(max_experiments=6)
        self.drain(e)
        full=history_page(e.store,limit=200);paged=[];after=0
        while page:=history_page(e.store,after=after,limit=2):
            paged.extend(page);after=page[-1]['seq']
        self.assertEqual(full,paged)
        self.assertGreater(len(full),2)
        for after,limit in [(-1,1),(True,1),(0,0),(0,201)]:
            with self.assertRaises(ValueError):history_page(e.store,after=after,limit=limit)
        self.assertTrue(e.store.audit()[0],e.store.audit())
        self.close()
        snapshot=archive_habitat(self.home,self.home.parent/'archive')
        self.assertTrue(verify_snapshot(snapshot)[0],verify_snapshot(snapshot))

    def test_additive_fleet_migration_preserves_v06_reservations(self):
        e=self.open()
        db=e.store.db
        db.execute('''CREATE TABLE fleet_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,project TEXT NOT NULL,model TEXT NOT NULL,
                   created_epoch REAL NOT NULL,pacific_day TEXT NOT NULL,reserved_tokens INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'reserved',
                   error_class TEXT NOT NULL DEFAULT '',http_status INTEGER NOT NULL DEFAULT 0,input_reserved_tokens INTEGER,output_reserved_tokens INTEGER)''')
        db.execute("INSERT INTO fleet_requests VALUES(1,'old','fixture',?,?,777,'reserved','',0,333,444)",(NOW,pacific_day(NOW)))
        db.commit();before=tuple(db.execute('SELECT * FROM fleet_requests').fetchone())
        e.store.fleet_initialize();e.store.fleet_initialize()
        self.assertEqual(tuple(db.execute('SELECT * FROM fleet_requests').fetchone()),before+('legacy',))
        usage=e.store.fleet_usage('old',None,NOW,pacific_day(NOW))
        self.assertEqual((usage['day_requests'],usage['day_input_tokens'],usage['day_output_tokens']),(1,333,444))
        self.assertEqual(e.store.fleet_task_reliability('old','fixture','cognitive_plan'),0.5)


if __name__=='__main__':unittest.main()
