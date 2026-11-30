"""Independent finite oracles and adversarial integration for Campaign G."""
from __future__ import annotations

import contextlib
import copy
from dataclasses import replace
import hashlib
from itertools import product
import json
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import time
import unittest

from autogenesis import graph_lab as graph, structure_lab as structures, optimization_lab as opt
from autogenesis.brains import CandidateGenerator, assemble
from autogenesis.cognition import decode_plan, plan_prompt
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.inference import decode_goal, ModelFailure
from autogenesis.labs import run, independently_verify, validate, InvalidExperiment
from autogenesis.registry import REGISTRY, NEW_FAMILIES, LEGACY_FAMILIES, get, build_registry
from autogenesis.store import Store, fingerprint, canon


def graph_p(n=5,seed=0,pattern=0):
    return {'version':1,'n':n,'seed':seed,'pattern':pattern}


def structure_p(seed=1,phase=0,kind=0,length=32):
    return {'version':1,'seed':seed,'phase':phase,'kind':kind,'length':length}


def optimization_p(kind=0,n=4,seed=0,pattern=0,effort=128,split=0):
    return dict(version=1,kind=kind,n=n,seed=seed,pattern=pattern,effort=effort,split=split)


class RegistryTests(unittest.TestCase):
    def test_exact_registered_ids_and_immutable_catalog(self):
        self.assertEqual(len(REGISTRY),11)
        self.assertEqual(set(NEW_FAMILIES),{'graph_topology','graph_shortest_paths','data_structure_trace','combinatorial_optimization'})
        with self.assertRaises(TypeError):
            REGISTRY['bad']=REGISTRY['graph_topology']
        with self.assertRaises(ValueError):
            build_registry([get('graph_topology')]*2)
        for changes in ({'version':2},{'capability':'shell'},{'verify':None},{'bounds':(('x',3,2),)},{'pending_limit':0}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                build_registry([replace(get('graph_topology'),**changes)])

    def test_legacy_sample_and_fingerprint_differential(self):
        for seed in range(50):
            for family in LEGACY_FAMILIES:
                a=random.Random(seed);b=random.Random(seed)
                if family=='affine_period':
                    m=a.randint(2,125);p={'modulus':m,'multiplier':a.randrange(m),'increment':a.randrange(m)}
                elif family=='modular_permutation':
                    m=a.randint(2,200);p={'modulus':m,'factor':a.randrange(m)}
                elif family=='prime_gaps':
                    p={'limit':a.randrange(100,5001,11)}
                elif family=='sort_benchmark':
                    p={'length':a.randint(16,350),'seed':a.randrange(1000000),'pattern':a.randrange(4)}
                elif family=='code_challenge':
                    p={'challenge':a.randrange(6),'seed':a.randrange(1000000)}
                else:
                    p={'topic':a.randrange(6),'seed':a.randrange(1000000)}
                self.assertEqual(CandidateGenerator(b).sample(family),assemble(family,p))
                self.assertEqual(a.getstate(),b.getstate())
                self.assertEqual(fingerprint(family,p),hashlib.sha256(canon({'family':family,'parameters':p}).encode()).hexdigest())
        p=dict(width=4,seed=12,effort=5,stage=0)
        self.assertEqual(fingerprint('algorithm_invention',p),hashlib.sha256(canon({'family':'algorithm_invention','parameters':p}).encode()).hexdigest())

    def test_strict_new_bounds_and_model_admission(self):
        p=graph_p()
        for bad in ({**p,'version':2},{**p,'n':True},{**p,'seed':float('nan')},
                    {**p,'n':13},{**p,'seed':1024},{**p,'url':'https://example.com'},
                    {k:v for k,v in p.items() if k!='version'}):
            with self.subTest(bad=bad),self.assertRaises(InvalidExperiment):
                validate('graph_topology',bad)
            with self.assertRaises(ModelFailure):
                decode_goal({'family':'graph_topology','parameters':bad})
        with self.assertRaises(InvalidExperiment):
            validate('graph_shortest_paths',{**graph_p(n=2),'source':2})
        raw=canon({'steps':[{'family':'graph_topology','parameters':p,'after':[]}]})
        with self.assertRaises(ValueError):
            decode_plan(raw,allowed=LEGACY_FAMILIES,max_steps=3,exists=lambda *_:False)
        self.assertEqual(len(decode_plan(raw,allowed=NEW_FAMILIES,max_steps=3,exists=lambda *_:False)),1)
        self.assertIn('version:1..1',plan_prompt([],NEW_FAMILIES,3))
        with self.assertRaises(ValueError):
            decode_plan(raw,allowed=NEW_FAMILIES,max_steps=3,exists=lambda *_:False,family_budget=lambda _:0)
        with self.assertRaises(ValueError):
            Config(Path('/tmp/unused'),enabled_labs=('shell',))
        with self.assertRaises(ValueError):
            Config(Path('/tmp/unused'),enabled_labs=('graph_topology',)*2)

    def test_graph_canonical_fingerprints_and_duplicate_plan(self):
        # Triangle mask 7, complete recipe and cycle recipe all name the same graph.
        f='graph_topology'
        a=graph_p(3,7,0);b=graph_p(3,111,3);c=graph_p(3,1,2)
        self.assertEqual(fingerprint(f,a),fingerprint(f,b))
        self.assertEqual(fingerprint(f,b),fingerprint(f,c))
        self.assertNotEqual(fingerprint(f,a),fingerprint(f,graph_p(3,1,0)))
        raw=canon({'steps':[{'family':f,'parameters':a,'after':[]},{'family':f,'parameters':b,'after':[0]}]})
        with self.assertRaisesRegex(ValueError,'duplicate'):
            decode_plan(raw,allowed=NEW_FAMILIES,max_steps=3,exists=lambda *_:False)

    def test_cli_inspection_without_writing_habitat(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)/'unused'
            cmd=[sys.executable,'-m','autogenesis','--home',str(home),'labs','list']
            result=subprocess.run(cmd,capture_output=True,check=True,timeout=15)
            self.assertEqual({d['id'] for d in json.loads(result.stdout)},set(REGISTRY))
            self.assertFalse(home.exists())


class GraphTests(unittest.TestCase):
    def test_all_labeled_simple_graphs_through_five(self):
        count=0
        for n in range(6):
            for mask in range(1<<(n*(n-1)//2)):
                p=graph_p(n,mask)
                obs=run('graph_topology',p).observations
                self.assertTrue(independently_verify('graph_topology',p,obs)[0],(n,mask,obs))
                edges=obs['edges']
                self.assertEqual(len(edges),len({tuple(e) for e in edges}))
                self.assertEqual(edges,sorted(edges))
                self.assertTrue(all(0<=a<b<n for a,b in edges))
                count+=1
                if n:
                    q={**p,'source':mask%n}
                    obs=run('graph_shortest_paths',q).observations
                    self.assertTrue(independently_verify('graph_shortest_paths',q,obs)[0],(n,mask,obs))
        self.assertEqual(count,sum(2**(n*(n-1)//2) for n in range(6)))
        self.assertEqual(count,1100)

    def test_larger_patterns_and_weighted_samples(self):
        for pattern in range(7):
            for seed in (0,1,29,1009,88291):
                p=graph_p(12,seed,pattern)
                obs=run('graph_topology',p).observations
                self.assertEqual(obs['chromatic'],-1)
                self.assertTrue(independently_verify('graph_topology',p,obs)[0])
                q={**p,'n':16,'source':seed%16}
                obs=run('graph_shortest_paths',q).observations
                self.assertTrue(independently_verify('graph_shortest_paths',q,obs)[0])

    def test_reduced_counterexample_and_forged_certificates(self):
        # Four-clique plus an isolated vertex: six edges, threshold four.
        edges=graph.graph(5,3,0)
        mask=sum(1<<i for i,(a,b) in enumerate(edges) if b<4)
        p=graph_p(5,mask)
        obs=run('graph_topology',p).observations
        self.assertTrue(obs['edge_threshold_refuted'])
        self.assertEqual(len(obs['edge_threshold_counterexample']),4)
        for key,bad in [('connected',True),('edge_count',True),('coloring',[0]*5),
                        ('edge_threshold_counterexample',[]),('chromatic',1),('version',True),
                        ('predicates',{})]:
            forged=copy.deepcopy(obs);forged[key]=bad
            self.assertFalse(independently_verify('graph_topology',p,forged)[0],key)
        q={**graph_p(5,0,1),'source':0}
        obs=run('graph_shortest_paths',q).observations
        forged=copy.deepcopy(obs);forged['paths'][4]=[0,4]
        self.assertFalse(independently_verify('graph_shortest_paths',q,forged)[0])
        forged=copy.deepcopy(obs);forged['distances'][0]=False
        self.assertFalse(independently_verify('graph_shortest_paths',q,forged)[0])

    def test_empty_and_disconnected_contracts(self):
        a=run('graph_topology',graph_p(0)).observations
        self.assertEqual(a['components'],[])
        self.assertFalse(a['connected']);self.assertTrue(a['bipartite']);self.assertEqual(a['chromatic'],0)
        p={**graph_p(3,0),'source':1}
        a=run('graph_shortest_paths',p).observations
        self.assertEqual(a['distances'],[None,0,None])
        self.assertEqual(a['paths'],[None,[1],None])


class StructureTests(unittest.TestCase):
    def test_exhaustive_small_operation_sequences(self):
        alphabet=list(product(range(4),range(2),range(2)))
        for kind in range(4):
            for seq in product(alphabet,repeat=3):
                ops=[list(x) if kind!=3 else [x[0],min(x[1:]),max(x[1:])] for x in seq]
                actual,metrics=structures.variant(kind,ops)
                expected,_=structures.reference(kind,ops)
                self.assertEqual(actual,expected,(kind,ops))
                self.assertEqual(metrics['operations'],3)

    def test_random_holdouts_and_cost_tampering(self):
        for kind in range(4):
            for seed in (0,1,25,493,998999):
                for phase in range(3):
                    p=structure_p(seed,phase,kind,64)
                    obs=run('data_structure_trace',p).observations
                    self.assertTrue(independently_verify('data_structure_trace',p,obs)[0])
                    forged=copy.deepcopy(obs);forged['candidate_cost']['work']+=1
                    self.assertFalse(independently_verify('data_structure_trace',p,forged)[0])
                    forged=copy.deepcopy(obs);forged['candidate'][0]='bogus'
                    self.assertFalse(independently_verify('data_structure_trace',p,forged)[0])
                self.assertNotEqual(structures.trace(64,seed,kind,0),structures.trace(64,seed,kind,1))


class OptimizationTests(unittest.TestCase):
    def test_bounded_small_domains_and_budget_exhaustion(self):
        for kind,n,pattern,seed,effort in product(range(3),range(5),range(4),range(4),(1,4,128)):
            p=optimization_p(kind,n,seed,pattern,effort,split=1)
            obs=run('combinatorial_optimization',p).observations
            self.assertTrue(independently_verify('combinatorial_optimization',p,obs)[0],p)
            for r in obs['variants'].values():
                self.assertLessEqual(r['expansions'],effort)
            if effort==128:
                self.assertIn(obs['variants']['branch_bound']['status'],('optimal','infeasible'))
            if effort==1 and n>0 and obs['variants']['branch_bound']['status']=='unknown':
                self.assertFalse(obs['optimum_proven'])

    def test_large_held_out_instances_and_false_claims(self):
        for kind,pattern,seed in product(range(3),range(4),(55,903,999999)):
            p=optimization_p(kind,7,seed,pattern,128,1)
            obs=run('combinatorial_optimization',p).observations
            self.assertTrue(independently_verify('combinatorial_optimization',p,obs)[0])
            forged=copy.deepcopy(obs);forged['reference_optimum']=-100
            self.assertFalse(independently_verify('combinatorial_optimization',p,forged)[0])
        p=optimization_p(1,7,5,0,1)
        obs=run('combinatorial_optimization',p).observations
        self.assertEqual(obs['variants']['branch_bound']['status'],'unknown')
        forged=copy.deepcopy(obs)
        forged['variants']['branch_bound'].update(complete=True,status='infeasible')
        self.assertFalse(independently_verify('combinatorial_optimization',p,forged)[0])


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)/'habitat'

    def engine(self,enabled=NEW_FAMILIES,**kw):
        return Autogenesis(Config(home=self.home,enable_coding=False,enabled_labs=enabled,**kw))

    def test_opt_out_and_existing_work_drains(self):
        with contextlib.closing(self.engine(enabled=())) as e:
            a=e.store.agent('origin','generalist',1)
            with self.assertRaisesRegex(ValueError,'disabled'):
                e.schedule_candidate(1,a,assemble('graph_topology',graph_p()))
            self.assertEqual(e.store.count(),0)
        with contextlib.closing(self.engine(max_experiments=1)) as e:
            e.schedule_candidate(2,1,assemble('graph_topology',graph_p()))
        with contextlib.closing(self.engine(enabled=(),max_experiments=1)) as e:
            e.run(10)
            self.assertEqual(e.store.count('verified'),1)
            self.assertTrue(e.store.audit()[0],e.store.audit())
            self.assertNotIn('graph_topology',e._families())
            self.assertEqual(e.store.knowledge.search('graph')[0]['evidence_kind'],'finite_observation')

    def test_staged_structure_project_and_verified_predecessors(self):
        f='data_structure_trace'
        with contextlib.closing(self.engine(max_experiments=3)) as e:
            a=e.store.agent('origin','generalist',1)
            with self.assertRaisesRegex(ValueError,'predecessor'):
                e.schedule_candidate(1,a,assemble(f,structure_p(phase=1)))
            ids=[]
            for phase in range(3):
                deps=() if phase==0 else (e.scheduler.task_for(ids[-1],'verify')['id'],)
                ids.append(e.schedule_candidate(1+phase,a,assemble(f,structure_p(phase=phase)),dependencies=deps))
            self.assertIsNone(e.scheduler.claim('execute',4,time.time(),families=(f,),goal_id=ids[1]))
            e.run(20)
            self.assertEqual(e.scheduler.counts(),{'succeeded':6})
            self.assertEqual(e.store.knowledge.lineage(ids[2])['predecessors'],[ids[1]])
            self.assertTrue(e.store.audit()[0],e.store.audit())
            observations=[json.loads(r[0])['observations'] for r in e.store.db.execute('SELECT result_json FROM goals ORDER BY id')]
            self.assertEqual([o['phase'] for o in observations],[0,1,2])
            self.assertNotEqual(observations[0]['trace'],observations[1]['trace'])

    def test_pending_family_budget_and_model_phase_bypass(self):
        with contextlib.closing(self.engine()) as e:
            a=e.store.agent('origin','generalist',1)
            for i in range(4):
                e.schedule_candidate(i+1,a,assemble('data_structure_trace',structure_p(seed=i)))
            with self.assertRaisesRegex(RuntimeError,'laboratory pending'):
                e.schedule_candidate(5,a,assemble('data_structure_trace',structure_p(seed=5)))
            self.assertEqual(e.store.count(),4)
            self.assertNotIn('data_structure_trace',e._families())
            self.assertTrue(e.store.audit()[0],e.store.audit())
        raw=canon({'steps':[{'family':'data_structure_trace','parameters':structure_p(phase=1),'after':[]}]})
        with self.assertRaisesRegex(ValueError,'prior phase'):
            decode_plan(raw,allowed=NEW_FAMILIES,max_steps=3,exists=lambda *_:False)

    def test_crash_after_admission_writes_rolls_back(self):
        script="""from pathlib import Path
import os,sys
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,enabled_labs=('graph_topology',)))
a=e.store.agent('origin','generalist',1)
original=e.scheduler.enqueue
def crash(*a,**kw):
    original(*a,**kw)
    os._exit(47)
e.scheduler.enqueue=crash
e.schedule_candidate(2,a,assemble('graph_topology',dict(version=1,n=3,pattern=0,seed=7)))
"""
        child=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=20)
        self.assertEqual(child.returncode,47,child.stderr)
        with contextlib.closing(self.engine()) as e:
            self.assertEqual(e.store.count(),0)
            self.assertEqual(e.scheduler.active_count(),0)
            self.assertTrue(e.store.audit()[0],e.store.audit())

    def test_crash_during_new_verifier_projection_recovers(self):
        script="""from pathlib import Path
import os,sys,time
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,enabled_labs=('graph_topology',)))
a=e.store.agent('origin','generalist',1)
e.schedule_candidate(1,a,assemble('graph_topology',dict(version=1,n=3,pattern=0,seed=7)))
t=e.scheduler.claim('execute',2,time.time(),families=('graph_topology',))
e._execute_task(t,3)
original=e.store.knowledge.refresh
def crash(row):
    original(row)
    os._exit(48)
e.store.knowledge.refresh=crash
e._verify_one(4,a)
"""
        child=subprocess.run([sys.executable,'-c',script,str(self.home)],capture_output=True,timeout=20)
        self.assertEqual(child.returncode,48,child.stderr)
        with contextlib.closing(self.engine(max_experiments=1)) as e:
            self.assertEqual(e.store.count('needs_verification'),1)
            self.assertEqual(e.store.knowledge.search(),[])
            row=e.scheduler.task_for(1,'verify')
            self.assertEqual(row['state'],'retry')
            # Advance only the scheduler clock through its documented retry deadline.
            from unittest.mock import patch
            with patch('autogenesis.engine.time.time',return_value=row['ready_at']+1):
                self.assertEqual(e._verify_one(10,1),'verified')
            self.assertTrue(e.store.audit()[0],e.store.audit())
            self.assertEqual(e.store.count(),1)


if __name__=='__main__':
    unittest.main()
