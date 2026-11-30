"""Campaign D: evidence memory, contradiction registry and knowledge reuse."""
from __future__ import annotations

import contextlib
import io
import json
from math import gcd
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from autogenesis.brains import assemble
from autogenesis.cli import main
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.knowledge import Knowledge, assess
from autogenesis.labs import run
from autogenesis.store import Store,canon


class CampaignD(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.home=self.root/'habitat'

    def store(self):
        s=Store(self.home/'state.sqlite3');self.addCleanup(s.close);return s

    def engine(self,**kwargs):
        e=Autogenesis(Config(home=self.home,enable_coding=False,interval_seconds=0,**kwargs));self.addCleanup(e.close);return e

    def add(self,s,f,p,*,status='verified',verify=True,tick=None,result=None):
        t=tick if tick is not None else s.latest_tick()+1
        a=s.role_id('generalist') or s.agent('origin','generalist',t)
        gid=s.add_goal(t,a,assemble(f,p,'untrusted arbitrary hypothesis prose'))
        if result is None and f not in ('code_challenge','deep_research'):
            result=run(f,p).as_dict()
        if status!='proposed':s.update_goal(gid,status,result=result,verification={'valid':verify})
        return gid

    def sample(self,s):
        a=self.add(s,'affine_period',{'modulus':5,'multiplier':0,'increment':1})
        b=self.add(s,'affine_period',{'modulus':5,'multiplier':1,'increment':1})
        c=self.add(s,'modular_permutation',{'modulus':6,'factor':2})
        d=self.add(s,'modular_permutation',{'modulus':6,'factor':5})
        return a,b,c,d

    def test_exact_finite_assessments_and_narrowing(self):
        s=self.store();a,b,c,d=self.sample(s)
        h={x['id']:x for x in s.knowledge.hypotheses()}
        self.assertEqual(h['affine.coprime_increment']['first_counterexample_goal'],a)
        self.assertEqual(h['affine.coprime_increment']['support_count'],1)
        self.assertEqual(h['affine.coprime_increment']['status'],'refuted_in_scope')
        self.assertEqual(h['affine.translation_coprime']['status'],'consistent_observations')
        self.assertTrue(h['affine.translation_coprime']['revision_candidate'])
        self.assertEqual(h['modular.all_bijective']['first_counterexample_goal'],c)
        self.assertEqual(h['modular.coprime_bijective']['support_count'],1)
        self.assertEqual(h['modular.nonunit_nonbijective']['support_count'],1)
        self.assertTrue(s.audit()[0],s.audit())

    def test_independent_exhaustive_affine_assessment_oracle(self):
        cases=0
        for m in range(2,12):
            for a in range(m):
                for c in range(m):
                    # Transparent independent recurrence simulation.
                    x=0;seen=set()
                    while x not in seen:seen.add(x);x=(a*x+c)%m
                    full=len(seen)==m and x==0
                    actual=dict(assess('affine_period',{'modulus':m,'multiplier':a,'increment':c},{'full_period':full}))
                    expected={}
                    if gcd(c,m)==1:expected['affine.coprime_increment']=full
                    if gcd(c,m)==1 and a==1:expected['affine.translation_coprime']=full
                    if gcd(a,m)==1:expected['affine.unit_multiplier']=full
                    self.assertEqual(actual,{k:'supports' if v else 'counterexample' for k,v in expected.items()})
                    cases+=1
        self.assertEqual(cases,505)

    def test_modular_assessments_independent_enumeration(self):
        cases=0
        for m in range(2,32):
            for a in range(m):
                bij=len({a*x%m for x in range(m)})==m
                actual=dict(assess('modular_permutation',{'modulus':m,'factor':a},{'is_permutation':bij}))
                self.assertEqual(actual['modular.all_bijective'],'supports' if bij else 'counterexample')
                self.assertEqual(actual['modular.coprime_bijective' if gcd(m,a)==1 else 'modular.nonunit_nonbijective'],'supports')
                cases+=1
        self.assertEqual(cases,495)

    def test_search_alias_conjunction_and_stable_pages(self):
        s=self.store();a,b,c,d=self.sample(s)
        self.assertEqual([r['goal_id'] for r in s.knowledge.search('bijective counterexamples')],[c])
        self.assertEqual([r['goal_id'] for r in s.knowledge.search('coprimality')],[c,d])
        self.assertEqual([r['goal_id'] for r in s.knowledge.search('unknown')],[])
        self.assertEqual([r['goal_id'] for r in s.knowledge.search(limit=2)],[a,b])
        self.assertEqual([r['goal_id'] for r in s.knowledge.search(after=b,limit=2)],[c,d])
        self.assertEqual(s.knowledge.search('"; DROP TABLE goals; --'),[])
        self.assertEqual(s.count(),4)

    def test_bounds_and_types(self):
        k=self.store().knowledge
        for args in ({'limit':0},{'limit':201},{'limit':True},{'after':-1},{'after':False},{'after':2**63}):
            with self.subTest(args=args),self.assertRaises(ValueError):k.search(**args)
        for query in ('a'*257,' '.join('t'+str(i) for i in range(17)),123):
            with self.assertRaises(ValueError):k.search(query)
        with self.assertRaises(ValueError):k.assessments('missing')
        with self.assertRaises(ValueError):k.lineage(True)
        with self.assertRaises(ValueError):Config(home=self.home,knowledge=True)
        with self.assertRaises(ValueError):Config(home=self.home,cognitive=True,knowledge=1)

    def test_no_prose_timing_or_dossier_claims_in_index(self):
        s=self.store();a=self.add(s,'sort_benchmark',{'length':16,'seed':2,'pattern':0})
        b=self.add(s,'deep_research',{'topic':0,'seed':1},status='evidence_checked',result={'observations':{'claim':'untrusted secret'}})
        c=self.add(s,'prime_gaps',{'limit':123},verify=False)
        out=s.knowledge.search();raw=canon(out)
        self.assertNotIn('median_ns',raw);self.assertNotIn('untrusted',raw)
        self.assertEqual([r['evidence_kind'] for r in out],['finite_observation','structural_only','none'])
        self.assertEqual([r['goal_id'] for r in s.knowledge.context(('sort_benchmark','deep_research','prime_gaps'),100)],[a])

    def test_forged_numeric_result_not_promoted_even_with_valid_flag(self):
        s=self.store();p={'modulus':6,'factor':2};wrong=run('modular_permutation',p).as_dict();wrong['observations']['is_permutation']=True
        a=self.add(s,'modular_permutation',p,result=wrong)
        self.assertEqual(s.knowledge.search('contradiction')[0]['evidence_kind'],'conflicting_finite_evidence')
        self.assertFalse(s.audit()[0]);self.assertIn('conflicts with independent replay',s.audit()[1])
        self.assertEqual(s.knowledge.assessments('modular.all_bijective'),[])
        self.assertEqual(s.knowledge.context(('modular_permutation',),100),[])

    def test_code_result_without_artifact_digest_is_not_evidence(self):
        s=self.store();a=self.add(s,'code_challenge',{'challenge':0,'seed':2},result={'observations':{'all_passed':True}})
        self.assertEqual(s.knowledge.search()[0]['evidence_kind'],'none')

    def test_nonterminal_and_failure_are_not_counterexamples(self):
        s=self.store();p={'modulus':6,'factor':2}
        a=self.add(s,'modular_permutation',p,status='proposed')
        self.assertEqual(s.knowledge.search(),[])
        s.update_goal(a,'blocked',result={'error':'sandbox secret'},verification={'valid':False})
        self.assertEqual(s.knowledge.search('failure')[0]['evidence_kind'],'operational_failure')
        self.assertEqual(s.knowledge.assessments('modular.all_bijective'),[])
        s.update_goal(a,'running');self.assertEqual(s.knowledge.search(),[])
        self.assertTrue(s.audit()[0],s.audit())

    def test_atomic_projection_failure_rolls_back_goal_and_ledger(self):
        s=self.store();a=self.add(s,'prime_gaps',{'limit':123},status='proposed')
        old=[tuple(r) for r in s.db.execute('SELECT seq,hash FROM events')]
        with patch.object(s.knowledge,'refresh',side_effect=OSError('injected')),self.assertRaises(OSError):
            s.update_goal(a,'verified',result=run('prime_gaps',{'limit':123}).as_dict(),verification={'valid':True})
        self.assertEqual(s.latest()[0]['status'],'proposed')
        self.assertEqual([tuple(r) for r in s.db.execute('SELECT seq,hash FROM events')],old)
        self.assertEqual(s.knowledge.search(),[])
        self.assertTrue(s.audit()[0],s.audit())

    def test_tampered_projection_detected_at_read_audit_and_write(self):
        s=self.store();a=self.add(s,'prime_gaps',{'limit':123})
        s.db.execute("UPDATE knowledge_records SET payload_json='{}' WHERE goal_id=?",(a,));s.db.commit()
        with self.assertRaisesRegex(RuntimeError,'projection mismatch'):s.knowledge.search()
        self.assertFalse(s.audit()[0])
        with self.assertRaisesRegex(RuntimeError,'projection mismatch'):s.update_goal(a,'verified')

    def test_deleted_index_edge_and_assessment_detected(self):
        s=self.store();a,b,c,d=self.sample(s)
        s.db.execute("DELETE FROM knowledge_terms WHERE term='counterexample' AND goal_id=?",(c,));s.db.commit()
        self.assertFalse(s.audit()[0])
        s.db.execute("INSERT INTO knowledge_terms VALUES('counterexample',?)",(c,));s.db.commit()
        self.assertTrue(s.audit()[0],s.audit())
        s.db.execute("DELETE FROM knowledge_assessments WHERE goal_id=?",(c,));s.db.commit()
        self.assertFalse(s.audit()[0])

    def test_registry_tamper_detected(self):
        s=self.store();s.db.execute("UPDATE knowledge_hypotheses SET statement='modified'");s.db.commit()
        self.assertFalse(s.audit()[0])
        with self.assertRaisesRegex(RuntimeError,'registry mismatch'):s.knowledge.hypotheses()

    def test_record_deletion_does_not_silently_rebuild(self):
        s=self.store();a=self.add(s,'prime_gaps',{'limit':123})
        s.db.execute('DELETE FROM knowledge_records');s.db.commit()
        with contextlib.closing(Store(self.home/'state.sqlite3')) as reopened:
            self.assertFalse(reopened.audit()[0]);self.assertEqual(reopened.knowledge.search(),[])

    def test_missing_table_refuses_reinitialization(self):
        s=self.store();s.db.execute('DROP TABLE knowledge_terms');s.db.commit()
        with self.assertRaisesRegex(RuntimeError,'schema or baseline missing'):Store(self.home/'state.sqlite3')

    def test_legacy_migration_preserves_exact_history(self):
        # Simulate the precise old Store boundary (no D schema) while preserving A/B/C code.
        with patch.object(Knowledge,'_initialize',return_value=None),patch.object(Knowledge,'check_goal'),patch.object(Knowledge,'refresh'),patch.object(Knowledge,'audit',return_value=(True,'legacy')):
            with contextlib.closing(Store(self.home/'state.sqlite3')) as old:
                self.add(old,'prime_gaps',{'limit':125});events=[tuple(r) for r in old.db.execute('SELECT seq,hash FROM events')]
                goals=[tuple(r) for r in old.db.execute('SELECT * FROM goals')]
        with contextlib.closing(Store(self.home/'state.sqlite3')) as new:
            self.assertEqual([tuple(r) for r in new.db.execute('SELECT * FROM goals')],goals)
            self.assertEqual([tuple(r) for r in new.db.execute('SELECT seq,hash FROM events ORDER BY seq LIMIT ?',(len(events),))],events)
            self.assertEqual(len(new.knowledge.search()),1);self.assertTrue(new.audit()[0],new.audit())

    def test_migration_transaction_rolls_back_on_marker_failure(self):
        with patch.object(Knowledge,'_initialize',return_value=None):
            Store(self.home/'state.sqlite3').close()
        original=Store.event
        def fail(s,tick,kind,*a,**kw):
            if kind=='knowledge_baseline':raise OSError('injected')
            return original(s,tick,kind,*a,**kw)
        with patch.object(Store,'event',fail),self.assertRaises(OSError):Store(self.home/'state.sqlite3')
        with contextlib.closing(sqlite3.connect(self.home/'state.sqlite3')) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'knowledge_%'").fetchone()[0],0)
        with contextlib.closing(Store(self.home/'state.sqlite3')) as s:self.assertTrue(s.audit()[0],s.audit())

    def test_actual_crash_during_goal_projection_is_atomic(self):
        script='''import os,sys
from pathlib import Path
from autogenesis.store import Store
from autogenesis.brains import assemble
from autogenesis.labs import run
s=Store(Path(sys.argv[1])/'state.sqlite3');a=s.agent('origin','generalist',1)
g=s.add_goal(1,a,assemble('prime_gaps',{'limit':123}))
orig=s.knowledge.refresh
def crash(row):
    orig(row);os._exit(47)
s.knowledge.refresh=crash
s.update_goal(g,'verified',result=run('prime_gaps',{'limit':123}).as_dict(),verification={'valid':True})'''
        child=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=10)
        self.assertEqual(child.returncode,47,child.stderr)
        s=self.store();self.assertEqual(s.latest()[0]['status'],'proposed');self.assertEqual(s.knowledge.search(),[])
        self.assertTrue(s.audit()[0],s.audit())

    def test_scheduler_lineage_exact_edges(self):
        e=self.engine();s=e.store;a=s.agent('origin','generalist',1)
        g=e.schedule_candidate(1,a,assemble('prime_gaps',{'limit':150}))
        v=s.scheduler.task_for(g,'verify')['id']
        g2=e.schedule_candidate(2,a,assemble('prime_gaps',{'limit':250}),dependencies=(v,))
        g3=e.schedule_candidate(3,a,assemble('prime_gaps',{'limit':350}),dependencies=(v,))
        self.assertEqual(s.knowledge.lineage(g2)['predecessors'],[g]);self.assertEqual(s.knowledge.lineage(g,limit=1)['successors'],[g2])
        self.assertEqual(s.knowledge.lineage(g,after=g2,limit=1)['successors'],[g3]);self.assertTrue(s.audit()[0],s.audit())

    def test_retry_history_persists_after_success(self):
        e=self.engine();s=e.store;a=s.agent('origin','generalist',1)
        gid=e.schedule_candidate(1,a,assemble('prime_gaps',{'limit':150}))
        t=s.scheduler.claim('execute',2,100,families=('prime_gaps',));s.scheduler.retry(t,2,100,reason='transient')
        t=s.scheduler.claim('execute',3,1000,families=('prime_gaps',));self.assertIsNotNone(t)
        e._execute_task(t,3);e._verify_one(4,a)
        self.assertEqual(s.latest()[0]['status'],'verified')
        failures=s.knowledge.failures();self.assertTrue(any(x['goal_id']==gid and x['type']=='task_transition' for x in failures))
        self.assertEqual(s.knowledge.search('failure'),[]);self.assertTrue(s.audit()[0],s.audit())

    def test_historical_recall_prioritizes_old_counterexample(self):
        s=self.store();a,b,c,d=self.sample(s)
        for i in range(12):self.add(s,'prime_gaps',{'limit':150+i})
        context=s.knowledge.context(('affine_period','modular_permutation','prime_gaps'),100)
        self.assertIn(a,[x['goal_id'] for x in context]);self.assertIn(c,[x['goal_id'] for x in context]);self.assertLessEqual(len(context),8)
        self.assertEqual(s.knowledge.context(('prime_gaps',),100)[0]['family'],'prime_gaps')

    def test_opt_in_reuse_across_restart_and_exact_followup_lineage(self):
        # Create actual verified finite evidence at tick 1, then resume at tick 4.
        with contextlib.closing(Store(self.home/'state.sqlite3')) as old:
            a=self.add(old,'affine_period',{'modulus':5,'multiplier':0,'increment':1},tick=1)
            old.event(3,'test_tick',{})
        e=self.engine(cognitive=True,knowledge=True,max_experiments=3)
        with contextlib.redirect_stdout(io.StringIO()):e.run(15)
        s=e.store;events=[json.loads(r[0]) for r in s.db.execute("SELECT data_json FROM events WHERE type='knowledge_followup'")]
        self.assertTrue(events);target=events[0]['target_goal'];self.assertEqual(events[0]['source_goal'],a)
        self.assertEqual(s.knowledge.lineage(target)['knowledge_sources'],[a]);self.assertIn(target,s.knowledge.lineage(a)['knowledge_successors'])
        self.assertIn(a,s.knowledge.lineage(target)['recall_context'])
        self.assertTrue(s.audit()[0],s.audit())
        self.assertEqual(s.count(),3)
        self.assertEqual(s.count('verified'),3)

    def test_no_recall_in_legacy_opt_out(self):
        e=self.engine(cognitive=True,max_experiments=2)
        with contextlib.redirect_stdout(io.StringIO()):e.run(10)
        self.assertEqual(e.store.db.execute("SELECT COUNT(*) FROM events WHERE type='knowledge_recalled'").fetchone()[0],0)
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_invalid_recall_provenance_detected_even_with_valid_hash_chain(self):
        s=self.store();s.event(5,'knowledge_recalled',{'round':5,'goal_ids':[],'strategy':'counterexamples_then_diversity_v1'})
        self.assertFalse(s.audit()[0]);self.assertIn('knowledge recall',s.audit()[1])

    def test_cli_and_archive_retrieval(self):
        with contextlib.closing(Store(self.home/'state.sqlite3')) as s:self.sample(s)
        for cmd,args in [('knowledge-search',['bijection']),('hypotheses',[]),('hypotheses',['--id','modular.all_bijective']),('knowledge-lineage',['1']),('knowledge-failures',[])]:
            out=io.StringIO()
            with contextlib.redirect_stdout(out):self.assertEqual(main(['--home',str(self.home),cmd,*args]),0)
            self.assertIsInstance(json.loads(out.getvalue()),dict)
        dest=archive_habitat(self.home,self.root/'archive');self.assertTrue(verify_snapshot(dest)[0])
        with contextlib.closing(Store(dest/'state.sqlite3')) as s:self.assertEqual(len(s.knowledge.search()),4)

    def test_assessment_pagination(self):
        s=self.store();a,b,c,d=self.sample(s)
        self.assertEqual([x['goal_id'] for x in s.knowledge.assessments('modular.all_bijective',limit=1)],[c])
        self.assertEqual([x['goal_id'] for x in s.knowledge.assessments('modular.all_bijective',after=c)],[d])

    def test_real_docker_knowledge_fixture_with_mocked_transport(self):
        from scripts.docker_smoke import knowledge_restart_smoke
        from autogenesis.coding import DockerSandbox,reference
        with patch.object(DockerSandbox,'available',return_value=True), patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[reference(0,x) for x in inputs]) as execute, contextlib.redirect_stdout(io.StringIO()):
            knowledge_restart_smoke()
        self.assertEqual(execute.call_count,2)

    def test_recall_rejects_nonhistorical_seal(self):
        s=self.store();g=self.add(s,'prime_gaps',{'limit':150})
        # Construct structurally valid C context, but insert recall before the
        # source's verification seal. The C journal only checks present content.
        from autogenesis.cognition import _context_row
        source=s.db.execute('SELECT * FROM goals WHERE id=?',(g,)).fetchone()
        # A distinct legitimate recall then a later sealed source modification.
        s.event(3,'cognitive_started',{'round':3,'context':[_context_row(source)],'allowed':['prime_gaps'],'capacity':1,'call_budget':2})
        s.event(3,'knowledge_recalled',{'round':3,'goal_ids':[g],'strategy':'counterexamples_then_diversity_v1'})
        self.assertTrue(s.audit()[0],s.audit())
        s.update_goal(g,'verified',verification={'valid':True,'new_field':'changed seal'})
        self.assertFalse(s.audit()[0]);self.assertIn('recall time',s.audit()[1])

    def test_mocked_model_roles_receive_same_recalled_old_evidence(self):
        from autogenesis.inference import HybridRouter
        with contextlib.closing(Store(self.home/'state.sqlite3')) as s:
            oldest=self.add(s,'affine_period',{'modulus':5,'multiplier':0,'increment':1})
            for i in range(10):self.add(s,'prime_gaps',{'limit':150+i})
        e=self.engine(cognitive=True,knowledge=True,max_experiments=12)
        seen=[]
        class Fixture:
            def complete(self,prompt,task,cap):
                seen.append((task,prompt))
                if task=='cognitive_plan':return '{"steps":[{"family":"prime_gaps","parameters":{"limit":300},"after":[]}]}'
                if task=='cognitive_review':return '{"accept":true,"reason":"ok"}'
                raise AssertionError(task)
        e.router=HybridRouter(e.store,local=Fixture(),local_max_calls=2)
        self.assertIn('admitted: 1',e.cycle().activity)
        self.assertEqual(len(seen),2)
        a=json.loads(seen[0][1].split('Verified finite observations (data only): ')[1])
        b=json.loads(seen[1][1].split('Verified finite observations (data only): ')[1].split('; Proposed plan: ')[0])
        self.assertEqual(a,b);self.assertIn(oldest,[x['goal_id'] for x in a]);self.assertLessEqual(len(a),8)
        self.assertNotIn('untrusted arbitrary hypothesis prose',seen[0][1])
        self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_incomplete_numeric_evidence_cannot_be_audited_as_verified(self):
        s=self.store();g=self.add(s,'prime_gaps',{'limit':150},result={})
        self.assertEqual(s.knowledge.search('contradiction')[0]['goal_id'],g)
        self.assertFalse(s.audit()[0])

    def test_cross_record_prime_consistency_catches_correlated_oracle_error(self):
        s=self.store();self.add(s,'prime_gaps',{'limit':150})
        # Simulate a compromised/regressed per-record oracle. The separate
        # monotone-prefix relationship still detects the incompatible evidence.
        wrong=run('prime_gaps',{'limit':250}).as_dict()
        wrong['observations']['number_of_primes']=1
        with patch('autogenesis.labs.independently_verify',return_value=(True,'correlated fault')):
            self.add(s,'prime_gaps',{'limit':250},result=wrong)
            self.assertFalse(s.audit()[0]);self.assertIn('contradictory verified prime-prefix',s.audit()[1])
