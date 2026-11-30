"""K falsifiers: typed compiler, independent evidence, approval and lifecycle."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from autogenesis import composition as c,lab_synthesis as k
from autogenesis.brains import assemble
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.registry import REGISTRY,K_FAMILIES,EXPANSION_FAMILIES,J_FAMILIES
from autogenesis.store import Store,canon


def config(home,limit=1,**kwargs):
    return Config(home=home,enable_coding=False,cognitive=True,knowledge=True,
                  lab_synthesis=True,max_experiments=limit,daily_experiment_limit=100,
                  interval_seconds=0,cognitive_max_steps=1,**kwargs)


def until(e,predicate,limit=80):
    for _ in range(limit):
        if predicate():return
        e.cycle()
    if not predicate():raise AssertionError((e.store.count(),e.scheduler.counts(),k.catalog(e.store)))


def proposed(e):
    e.cycle()
    items=k.catalog(e.store)
    if len(items)!=1 or items[0]['phase']!='reviewed':raise AssertionError(items)
    return items[0]['digest']


def finished(e,digest,phase):
    return k.view(e.store,k.lookup(e.store,digest))['phase']==phase


class CampaignK(unittest.TestCase):
    def test_strict_schema_and_inert_unknown_operator(self):
        for metric in range(2):
            p=c.proposal(metric)
            self.assertEqual(c.normalize(p),p)
            self.assertEqual(c.digest(p),c.digest(dict(reversed(list(p.items())))))
            self.assertEqual(c.compile_plan(p,k.CAPS)[1],[])
            self.assertEqual(c.review(p,k.CAPS)['state'],'passed')
            self.assertEqual(c.review(p,k.CAPS)['mutations'],4)
        p=c.proposal()
        for bad in ({**p,'shell':'exec'}, {**p,'version':True},{**p,'question':'https://example.com'},
                    {**p,'parameters':{**p['parameters'],'size_max':10**100}},
                    {**p,'termination':{'cases':1000000000,'timeout_seconds':5}},
                    {**p,'cost':{'unit':'abstract_operations_upper_bound','per_run':0}},
                    {**p,'dataset':{'kind':'synthetic_seeded_graph','external_sources':True}}):
            with self.assertRaises(ValueError):c.normalize(bad)
        bad=deepcopy(p);bad['operators'][0]['id']='../../shell'
        with self.assertRaises(ValueError):c.normalize(bad)
        bad=deepcopy(p);bad['operators'][1]['input']['unit']='seconds'
        with self.assertRaises(ValueError):c.normalize(bad)
        novel=deepcopy(p);novel['operators'][1]['id']='unreviewed_solver_v1'
        self.assertEqual(c.review(novel,k.CAPS)['state'],'missing')
        self.assertIn('operator:unreviewed_solver_v1',c.review(novel,k.CAPS)['missing'])
        self.assertEqual(c.review(p,())['missing'],['capability:'+c.CAPABILITY])
        circular=deepcopy(p);circular['oracle']=p['operators'][1]['id']
        self.assertEqual(c.review(circular,k.CAPS)['state'],'rejected')
        wrong=deepcopy(p);wrong['operators'][1]['id']='graph_pair_count_v1'
        self.assertEqual(c.review(wrong,k.CAPS)['state'],'rejected')

    def test_review_falsifies_own_verifier(self):
        p=c.proposal()
        with patch.object(c,'verify',return_value=True):
            self.assertEqual(c.review(p,k.CAPS)['reason'],'verifier mutation survived')
        with patch.object(c,'produce',return_value=-1):
            report=c.review(p,k.CAPS)
            self.assertEqual(report['state'],'rejected')
            self.assertEqual(report['counterexample']['n'],1)

    def test_real_worker_and_hidden_partitions(self):
        p={'version':1,'proposal':1,'run':0,'seed':17,'metric':0,'size_min':1,'size_max':8,'shape':7,'cases':8}
        for metric in range(2):
            q={**p,'metric':metric}
            out=c.isolated(q,'discovery');hidden=c.isolated(q,'hidden')
            self.assertTrue(c.verify(q,out));self.assertTrue(c.verify_hidden(q,hidden))
            a={r['input_sha256'] for r in out['values']};b={r['input_sha256'] for r in hidden['observed']}
            self.assertFalse(a&b)
            self.assertFalse(c.verify_hidden(q,{'partition':'hidden','observed':out['values']}))
            bad=deepcopy(hidden);bad['observed'][0]['value']=True
            self.assertFalse(c.verify_hidden(q,bad))
        for bad in ({**p,'cases':9},{**p,'size_min':8,'size_max':1},{**p,'seed':True}):
            with self.assertRaises(ValueError):c.isolated(bad,'discovery')

    def test_no_model_or_direct_candidate_can_authorize(self):
        self.assertEqual(K_FAMILIES,(c.FAMILY,))
        self.assertEqual(len(REGISTRY),34)
        self.assertFalse(set(K_FAMILIES)&set(EXPANSION_FAMILIES+J_FAMILIES))
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            with self.assertRaises(ValueError):Config(home=home,lab_synthesis=True)
            with self.assertRaises(ValueError):Config(home=home,lab_synthesis_model=True)
            e=Autogenesis(config(home))
            try:
                digest=proposed(e);item=k.lookup(e.store,digest)
                self.assertEqual(e.store.count(),0)
                self.assertEqual(item['origin'],'procedural')
                a=e.store.agents()[0]['id']
                with self.assertRaises(ValueError):e.schedule_candidate(2,a,assemble(c.FAMILY,k.params(item,0)))
                with self.assertRaises(ValueError):k.operator_action(e.store,digest,'activate')
                self.assertIsNone(k.dispatch(e,2,a))
                with self.assertRaises(ValueError):k.approve(e.store,digest,9)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_model_proposal_transport_and_hostile_fields(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for name,raw,accepted in [('valid',canon(c.proposal(1)),True),
                ('bad',canon({**c.proposal(),'approval_token':'self'}),False),
                ('duplicate','{"version":1,"version":1}',False)]:
                e=Autogenesis(config(root/name,lab_synthesis_model=True))
                try:
                    with patch.object(e,'_complete',return_value=(raw,'mock_transport')) as transport:
                        e.cycle()
                        transport.assert_called_once()
                    items=k.catalog(e.store)
                    self.assertEqual(bool(items),accepted)
                    if accepted:
                        self.assertEqual(items[0]['origin'],'model')
                        self.assertEqual(items[0]['phase'],'reviewed')
                    else:
                        self.assertEqual(e.store.db.execute("SELECT COUNT(*) FROM events WHERE type='lab_synthesis_invalid'").fetchone()[0],1)
                    self.assertEqual(e.store.counts_by_family().get(c.FAMILY,0),0)
                    self.assertTrue(e.store.audit()[0],e.store.audit())
                finally:e.close()

    def test_real_fleet_router_mocked_transport_reserves_quota(self):
        from autogenesis.fleet import FleetSettings,GeminiFleetRouter,ModelProfile
        from dataclasses import replace
        from unittest.mock import patch
        from pathlib import Path
        import os
        base=FleetSettings.load(Path(__file__).parents[1]/'config/models.example.json')
        settings=replace(base,enabled=True,free_tier_confirmed=True,routing='gemini_first',
            safety_fraction=1,models=(ModelProfile('fixture-model',rpm=2,tpm=100000,rpd=2,quality=3),))
        with TemporaryDirectory() as tmp:
            e=Autogenesis(config(Path(tmp),lab_synthesis_model=True))
            try:
                calls=[]
                class Client:
                    def complete(self,prompt,task):
                        calls.append(task)
                        return canon(c.proposal(1))
                with patch.dict(os.environ,{settings.api_key_env:'fixture-only-not-a-real-key'}):
                    e.router=GeminiFleetRouter(e.store,settings,now=lambda:1800000000.0,client_factory=lambda model:Client())
                digest=proposed(e)
                self.assertEqual(k.lookup(e.store,digest)['origin'],'model')
                self.assertEqual(calls,['lab_proposal'])
                rows=e.store.db.execute('SELECT task_label,state FROM fleet_requests').fetchall()
                self.assertEqual([tuple(r) for r in rows],[('lab_proposal','success')])
                self.assertEqual(e.store.count(),0)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_review_retry_is_bounded(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(config(Path(tmp)))
            try:
                d=k.submit(e.store,c.proposal())
                for _ in range(k.MAX_REVIEWS):
                    self.assertEqual(k.review(e.store,d,())['state'],'missing')
                with self.assertRaises(ValueError):k.review(e.store,d)
                with self.assertRaises(ValueError):k.approve(e.store,d,1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_digest_bound_approval_revoke_and_missing(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(config(Path(tmp)))
            try:
                p=c.proposal();d=k.submit(e.store,p)
                self.assertEqual(k.review(e.store,d,())['state'],'missing')
                with self.assertRaises(ValueError):k.approve(e.store,d,2)
                self.assertEqual(k.review(e.store,d)['state'],'passed')
                altered=deepcopy(p);altered=c.proposal(1)
                other=k.submit(e.store,altered)
                self.assertNotEqual(d,other)
                with self.assertRaises(ValueError):k.approve(e.store,other,2)
                a=k.approve(e.store,d,2)
                self.assertEqual(a['digest'],d)
                self.assertEqual(a['budget_cost'],2*p['cost']['per_run'])
                with self.assertRaises(ValueError):k.approve(e.store,d,2)
                k.operator_action(e.store,d,'revoke')
                with self.assertRaises(ValueError):k.approve(e.store,d,2)
                self.assertIsNone(k.dispatch(e,2,e.store.agent('origin','generalist',1)))
                k.operator_action(e.store,d,'retire')
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_canary_activation_run_scope_retirement_and_restore(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat'
            e=Autogenesis(config(home))
            try:digest=proposed(e);k.approve(e.store,digest,3)
            finally:e.close()
            e=Autogenesis(config(home))
            try:
                until(e,lambda:finished(e,digest,'canary_passed'))
                item=k.lookup(e.store,digest);gid=item['runs'][0]
                self.assertEqual(e.store.count(),1)
                self.assertTrue(k.replay(e.store,gid)['independent_replay'])
                self.assertIsNone(k.dispatch(e,100,e.store.agents()[0]['id']))
                with self.assertRaises(ValueError):k.operator_action(e.store,digest,'revoke')
                k.operator_action(e.store,digest,'activate')
                with self.assertRaises(ValueError):k.operator_action(e.store,digest,'activate')
            finally:e.close()
            e=Autogenesis(config(home,3))
            try:
                until(e,lambda:finished(e,digest,'exhausted'))
                item=k.lookup(e.store,digest);self.assertEqual(len(item['runs']),3)
                self.assertEqual(e.scheduler.counts(),{'succeeded':6})
                self.assertEqual(e.store.counts_by_family(),{c.FAMILY:3})
                self.assertTrue(all(k.replay(e.store,g)['digest']==digest for g in item['runs']))
                k.operator_action(e.store,digest,'disable')
                k.operator_action(e.store,digest,'retire')
                self.assertIsNone(k.dispatch(e,200,e.store.agents()[0]['id']))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
            archive=archive_habitat(home,root/'snapshot')
            self.assertTrue(verify_snapshot(archive)[0])
            restored=restore_snapshot(archive,root/'restored')
            st=Store(restored/'state.sqlite3')
            try:
                self.assertTrue(st.audit()[0],st.audit())
                item=k.lookup(st,digest)
                self.assertEqual(item['phase'],'retired')
                self.assertTrue(all(k.replay(st,g)['independent_replay'] for g in item['runs']))
            finally:st.close()

    def test_operator_can_decline_activation_or_retire_reviewed_proposal(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            e=Autogenesis(config(root/'reviewed'))
            try:
                digest=proposed(e)
                k.operator_action(e.store,digest,'retire')
                self.assertEqual(k.lookup(e.store,digest)['phase'],'retired')
                with self.assertRaises(ValueError):k.approve(e.store,digest,1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
            e=Autogenesis(config(root/'canary'))
            try:
                digest=proposed(e);k.approve(e.store,digest,3)
                until(e,lambda:finished(e,digest,'canary_passed'))
                k.operator_action(e.store,digest,'disable')
                k.operator_action(e.store,digest,'retire')
                self.assertEqual(k.lookup(e.store,digest)['phase'],'retired')
                self.assertEqual(len(k.lookup(e.store,digest)['runs']),1)
                with self.assertRaises(ValueError):k.operator_action(e.store,digest,'activate')
                self.assertIsNone(k.dispatch(e,100,e.store.agents()[0]['id']))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_failed_canary_quarantines_and_cancels(self):
        with TemporaryDirectory() as tmp:
            for stage in ('discovery','hidden'):
                e=Autogenesis(config(Path(tmp)/stage))
                try:
                    digest=proposed(e);k.approve(e.store,digest,3)
                    original=c.isolated
                    def bad(p,partition):
                        if partition==stage:
                            if partition=='discovery':raise RuntimeError('fixture worker failure')
                            result=original(p,partition);result['observed'][0]['value']+=1;return result
                        return original(p,partition)
                    with patch.object(c,'isolated',side_effect=bad):
                        until(e,lambda:finished(e,digest,'quarantined'))
                    item=k.lookup(e.store,digest);gid=item['runs'][0]
                    self.assertEqual(len(item['runs']),1)
                    self.assertEqual(e.store.count('verified'),0)
                    self.assertEqual(e.scheduler.task_for(gid,'verify')['state'],'cancelled' if stage=='discovery' else 'failed')
                    with self.assertRaises(ValueError):k.operator_action(e.store,digest,'activate')
                    self.assertIsNone(k.dispatch(e,100,e.store.agents()[0]['id']))
                    self.assertTrue(e.store.audit()[0],e.store.audit())
                finally:e.close()

    def test_activation_transaction_crash_and_concurrent_owner(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            e=Autogenesis(config(home))
            try:
                digest=proposed(e);k.approve(e.store,digest,2)
                until(e,lambda:finished(e,digest,'canary_passed'))
                with self.assertRaises(RuntimeError):Autogenesis(config(home))
                r=subprocess.run([sys.executable,'-m','autogenesis','--home',str(home),'lab-synthesis','activate','--id',digest],
                    capture_output=True,text=True,timeout=20)
                self.assertEqual(r.returncode,2)
                self.assertIn('another engine owns',r.stderr)
            finally:e.close()
            script="""import os,sys
from pathlib import Path
from autogenesis.habitat import exclusive_habitat
from autogenesis.store import Store
from autogenesis import lab_synthesis as k
home=Path(sys.argv[1])
with exclusive_habitat(home):
    s=Store(home/'state.sqlite3')
    with s.atomic():
        k.operator_action(s,sys.argv[2],'activate')
        os._exit(87)
"""
            self.assertEqual(subprocess.run([sys.executable,'-c',script,str(home),digest],timeout=30).returncode,87)
            e=Autogenesis(config(home,2))
            try:
                self.assertTrue(finished(e,digest,'canary_passed'))
                self.assertTrue(e.store.audit()[0],e.store.audit())
                self.assertIsNone(k.dispatch(e,100,e.store.agents()[0]['id']))
                k.operator_action(e.store,digest,'activate')
                until(e,lambda:finished(e,digest,'exhausted'))
                self.assertEqual(len(k.lookup(e.store,digest)['runs']),2)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_forged_journal_and_unregistered_goal_rejected(self):
        with TemporaryDirectory() as tmp:
            for mode in ('event','goal'):
                e=Autogenesis(config(Path(tmp)/mode))
                try:
                    digest=proposed(e);item=k.lookup(e.store,digest)
                    if mode=='event':
                        e.store.event(e.store.latest_tick()+1,k.PREFIX+'activate',{'digest':digest,'authority':'local_operator','canary_goal':None,'approval_seq':None})
                    else:
                        e.store.add_goal(2,e.store.agents()[0]['id'],assemble(c.FAMILY,k.params(item,0)))
                    self.assertFalse(e.store.audit()[0],e.store.audit())
                finally:e.close()
