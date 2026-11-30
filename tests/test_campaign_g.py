"""Campaign G finite differential checks; legacy tests remain unchanged."""
import itertools
import random
import unittest
from autogenesis import graph_lab as g, structure_lab as s, optimization_lab as o
from autogenesis.registry import REGISTRY, NEW_FAMILIES, build_registry


class CampaignG(unittest.TestCase):
    def test_graph_exhaustive(self):
        count=0
        for n in range(6):
            pairs=list(itertools.combinations(range(n),2))
            for mask in range(1<<len(pairs)):
                es=[e for i,e in enumerate(pairs) if mask>>i&1]
                obs=g.graph_result(n,es)
                self.assertTrue(g.verify_graph(n,es,obs),(n,mask))
                count+=1
        self.assertEqual(count,1100)

    def test_graph_canonical(self):
        for es in ([(0,0)],[(1,0)],[(0,1),(0,1)],[(0,2),(0,1)],[(False,1)],[(0,3)]):
            with self.assertRaises(ValueError):
                g.adjacency(3,es)

    def test_graph_mutations(self):
        es=[(0,1),(0,2),(1,2)]
        obs=g.graph_result(3,es)
        for k,v in [('chromatic_number',2),('degree_sum',True),('bipartite',True),
                    ('coloring',[0,0,0]),('distances',[]),('components',[])]:
            self.assertFalse(g.verify_graph(3,es,{**obs,k:v}),k)

    def test_graph_large(self):
        for seed in range(20):
            for shape in range(7):
                es=g.edges(16,seed,shape)
                self.assertTrue(g.verify_graph(16,es,g.graph_result(16,es)))
                ws=g.weighted_edges(16,seed,shape)
                self.assertTrue(g.verify_weighted(16,ws,g.weighted_result(16,ws)))

    def test_structure_exhaustive(self):
        alphabet=list(itertools.product(range(3),range(2),range(2)))
        for length in range(4):
            for ops in itertools.product(alphabet,repeat=length):
                for f,fn in s.PRODUCERS.items():
                    self.assertEqual(fn(ops),s.reference(f,ops),(f,ops))

    def test_heap_variant_replication(self):
        for seed in range(64):
            ops=s.trace(seed,128,seed%3)
            ref=s.reference('priority_queue',ops)
            self.assertEqual(s.queue_trace(ops),ref)
            self.assertEqual(s.queue_trace(ops,True),ref)

    def test_optimization_holdouts(self):
        for f in ('knapsack','assignment','subset_search'):
            lab=REGISTRY[f]
            for seed in range(20):
                for n in range(6):
                    p=lab.sample(random.Random(seed))
                    p.update(size=n,effort=4096,seed=seed+900000)
                    obs=lab.execute(p)
                    self.assertTrue(lab.verify(p,obs),(f,p,obs))
                    self.assertEqual(obs['optimality'],'exact' if obs['reference_feasible'] else 'infeasible')
                    self.assertFalse(lab.verify(p,{**obs,'objective':1 if obs['objective'] is None else obs['objective']+1}))
                    p['effort']=1
                    obs=lab.execute(p)
                    self.assertTrue(lab.verify(p,obs))
                    if n:
                        self.assertEqual(obs['optimality'],'unknown')
                        self.assertFalse(lab.verify(p,{**obs,'optimality':'exact'}))

    def test_registry_bounds(self):
        # The v1.1 contract pins its original portfolio, not the size of future registries.
        from autogenesis.registry import SCIENCE_FAMILIES
        self.assertEqual(len(set(REGISTRY)-set(SCIENCE_FAMILIES)-{'general_invention','software_invention','composed_lab'}),16)
        self.assertEqual(set(NEW_FAMILIES),{'graph_invariants','weighted_paths','priority_queue','disjoint_set','trie_prefix','interval_query','knapsack','assignment','subset_search'})
        with self.assertRaises(ValueError):
            build_registry([REGISTRY['graph_invariants']]*2)
        for f in NEW_FAMILIES:
            lab=REGISTRY[f]; p=lab.sample(random.Random(2))
            lab.validate(p)
            for bad in (True,2,float('nan'),float('inf'),None):
                with self.assertRaises(ValueError):
                    lab.validate({**p,'version':bad})
            with self.assertRaises(ValueError):
                lab.validate({**p,'extra':0})

    def test_seeded_replay_and_mutations(self):
        for f in NEW_FAMILIES:
            lab=REGISTRY[f]
            for seed in range(5):
                p=lab.sample(random.Random(seed))
                obs=lab.execute(p)
                self.assertEqual(lab.execute(p),obs)
                self.assertTrue(lab.verify(p,obs),(f,p))
                self.assertFalse(lab.verify(p,{}))
                self.assertFalse(lab.verify(p,{**obs,'unexpected':1}))

    def test_engine_opt_in_and_replay(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from autogenesis.config import Config
        from autogenesis.engine import Autogenesis
        from autogenesis.brains import assemble
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            engine=Autogenesis(Config(home=home,enable_coding=False,max_experiments=60,daily_experiment_limit=60,
                                      cognitive=True,knowledge=True,enabled_labs=NEW_FAMILIES))
            try:
                for _ in range(220):
                    engine.cycle()
                    if engine.store.count()==60 and not engine.scheduler.active_count():
                        break
                self.assertEqual(engine.store.count(),60)
                self.assertEqual(engine.scheduler.active_count(),0)
                self.assertTrue(set(NEW_FAMILIES)<=set(engine.store.counts_by_family()))
                self.assertTrue(engine.store.audit()[0])
                self.assertEqual(engine.store.count('rejected'),0)
            finally:
                engine.close()
            engine=Autogenesis(Config(home=home,enable_coding=False,cognitive=True,knowledge=True))
            try:
                self.assertTrue(engine.store.audit()[0])
                self.assertFalse(set(NEW_FAMILIES)&set(engine._families()))
                lab=REGISTRY['weighted_paths']
                candidate=assemble(lab.id,lab.sample(random.Random(888)))
                with self.assertRaises(ValueError):
                    engine.schedule_candidate(engine.store.latest_tick()+1,engine.store.agents()[0]['id'],candidate)
            finally:
                engine.close()

    def test_graph_path_and_cycle_witness(self):
        es=[(0,1),(0,2),(1,2),(2,3)]
        obs=g.graph_result(4,es)
        self.assertEqual(obs['conjecture']['assessment'],'counterexample')
        self.assertFalse(g.verify_graph(4,es,{**obs,'odd_cycle':[0,1,3]}))
        paths=[row[:] for row in obs['paths']]
        paths[0][3]=[0,3]
        self.assertFalse(g.verify_graph(4,es,{**obs,'paths':paths}))
        ws=[(0,1,0),(0,2,2),(1,2,0),(2,3,1)]
        result=g.weighted_result(4,ws)
        self.assertTrue(g.verify_weighted(4,ws,result))
        result['paths'][0][3]=[0,2,3]
        self.assertFalse(g.verify_weighted(4,ws,result))

    def test_persistent_variant_certificate(self):
        from copy import deepcopy
        lab=REGISTRY['priority_queue']
        p={'version':1,'length':128,'seed':42,'pattern':0}
        obs=lab.execute(p)
        self.assertTrue(lab.verify(p,obs))
        self.assertEqual(obs['project'][0]['seed']+500000,obs['project'][1]['seed'])
        bad=deepcopy(obs); bad['project'][1]['variant']['comparisons']+=1
        self.assertFalse(lab.verify(p,bad))

    def test_search_variants_and_budget(self):
        from copy import deepcopy
        for f in ('knapsack','assignment','subset_search'):
            lab=REGISTRY[f]
            for effort in (1,5,50):
                p=lab.sample(random.Random(99)); p.update(size=6,effort=effort)
                obs=lab.execute(p)
                self.assertTrue(lab.verify(p,obs))
                for name in ('beam','branch_bound'):
                    self.assertLessEqual(obs['variants'][name]['expansions'],effort)
                    bad=deepcopy(obs); bad['variants'][name]['expansions']=effort+1
                    self.assertFalse(lab.verify(p,bad))

    def test_assignment_infeasible_and_ties(self):
        lab=REGISTRY['assignment']
        p={'version':1,'size':4,'effort':4096,'seed':1,'constraints':2}
        obs=lab.execute(p)
        self.assertTrue(lab.verify(p,obs))
        self.assertEqual(obs['feasibility'],'infeasible')
        self.assertIsNone(obs['objective'])
        self.assertIsNone(obs['gap'])
        self.assertFalse(lab.verify(p,{**obs,'feasibility':'feasible'}))
        p['effort']=1
        obs=lab.execute(p)
        self.assertTrue(lab.verify(p,obs))
        self.assertEqual(obs['feasibility'],'unknown')
        p.update(effort=4096,constraints=3)
        obs=lab.execute(p)
        self.assertTrue(lab.verify(p,obs))
        self.assertEqual(obs['objective'],0)
        self.assertEqual(obs['gap'],0)

    def test_new_lab_crash_recovery(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import os, subprocess, sys
        from autogenesis.engine import Autogenesis
        from autogenesis.config import Config
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            script="""import os,sys,time
from pathlib import Path
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,enabled_labs=('weighted_paths',)))
t=e.store.latest_tick()+1
a=e.store.agent('origin','generalist',t)
g=e.schedule_candidate(t,a,assemble('weighted_paths',{'version':1,'size':8,'seed':1,'shape':6}))
assert e.scheduler.claim('execute',t,time.time(),families=('weighted_paths',),goal_id=g)
os._exit(17)
"""
            result=subprocess.run([sys.executable,'-c',script,str(home)],timeout=30)
            self.assertEqual(result.returncode,17)
            e=Autogenesis(Config(home=home,enable_coding=False,max_experiments=1))
            try:
                # The inherited scheduler uses a bounded retry delay after
                # interrupted execution. Move the test clock, not the database.
                import time
                from unittest.mock import patch
                future=time.time()+3600
                with patch('autogenesis.engine.time.time',return_value=future):
                    for _ in range(10): e.cycle()
                self.assertEqual(e.store.count('verified'),1)
                self.assertEqual(e.scheduler.counts(),{'succeeded':2})
                self.assertTrue(e.store.audit()[0])
            finally: e.close()

    def test_weighted_input_rejects_bad_edges(self):
        for es in ([(0,1,-1)],[(0,1,True)],[(1,0,1)],[(0,1,10)],[(0,1,1),(0,1,2)]):
            with self.assertRaises(ValueError): g.weighted_result(2,es)

    def test_registry_rejects_modified_descriptor(self):
        from dataclasses import replace
        lab=REGISTRY['graph_invariants']
        for bad in (replace(lab,id='untrusted'),replace(lab,version=2),
                    replace(lab,execute_hook=lambda p: {}),replace(lab,capabilities=('network',))):
            with self.assertRaises(ValueError): build_registry([bad])

    def test_model_plan_cannot_escape_typed_registry(self):
        import json
        from autogenesis.cognition import decode_plan
        good={'version':1,'size':4,'seed':1,'shape':0}
        for family,params in [('os.system',good),('graph_invariants',{**good,'size':17}),
                              ('graph_invariants',{**good,'version':2}),
                              ('graph_invariants',{**good,'seed':True}),
                              ('graph_invariants',{**good,'source':'exec'})]:
            raw=json.dumps({'steps':[{'family':family,'parameters':params,'after':[]}]})
            with self.assertRaises(ValueError):
                decode_plan(raw,allowed=NEW_FAMILIES,max_steps=2,exists=lambda *_:False)

    def test_pending_family_limit_and_procedural_followup(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from autogenesis.config import Config
        from autogenesis.engine import Autogenesis
        from autogenesis.brains import assemble
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,enabled_labs=NEW_FAMILIES))
            try:
                a=e.store.agent('origin','generalist',1)
                f='weighted_paths'
                def candidate(i): return assemble(f,{'version':1,'size':4,'seed':i,'shape':0})
                for i in range(3): e.schedule_candidate(i+1,a,candidate(i))
                self.assertEqual(e.scheduler.active_family(f),6)
                from autogenesis.cognition import CognitiveRuntime
                plan=CognitiveRuntime(e)._fallback((f,),2,first=candidate(10))
                self.assertEqual(len(plan),1)
                e.schedule_candidate(5,a,candidate(11))
                with self.assertRaises(RuntimeError): e.schedule_candidate(6,a,candidate(12))
                self.assertNotIn(f,e._families())
                self.assertIn('graph_invariants',e._families())
                self.assertTrue(e.store.audit()[0])
            finally: e.close()

    def test_crash_during_expansion_admission_and_indexing(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess,sys,time
        from unittest.mock import patch
        from autogenesis.config import Config
        from autogenesis.engine import Autogenesis
        with TemporaryDirectory() as tmp:
            for stage in ('admission','index'):
                home=Path(tmp)/stage
                script="""import os,sys
from pathlib import Path
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,enabled_labs=('weighted_paths',),max_experiments=1))
a=e.store.agent('origin','generalist',1)
candidate=assemble('weighted_paths',{'version':1,'size':6,'seed':17,'shape':6})
if sys.argv[2]=='admission':
    with e.store.atomic():
        e.schedule_candidate(2,a,candidate)
        os._exit(73)
else:
    e.schedule_candidate(2,a,candidate)
    original=e.store.knowledge.refresh
    def crash(row):
        original(row)
        if row['status']=='verified': os._exit(73)
    e.store.knowledge.refresh=crash
    for _ in range(20): e.cycle()
"""
                result=subprocess.run([sys.executable,'-c',script,str(home),stage],timeout=30)
                self.assertEqual(result.returncode,73,stage)
                e=Autogenesis(Config(home=home,enable_coding=False,max_experiments=1))
                try:
                    self.assertTrue(e.store.audit()[0],e.store.audit())
                    if stage=='admission':
                        self.assertEqual(e.store.count(),0)
                        self.assertEqual(e.scheduler.counts(),{})
                    else:
                        self.assertEqual(e.store.count('verified'),0)
                        future=time.time()+3600
                        with patch('autogenesis.engine.time.time',return_value=future):
                            for _ in range(10): e.cycle()
                        self.assertEqual(e.store.count('verified'),1)
                        self.assertEqual(e.scheduler.counts(),{'succeeded':2})
                        self.assertTrue(e.store.audit()[0],e.store.audit())
                finally: e.close()
