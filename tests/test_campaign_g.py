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
                    self.assertEqual(obs['optimality'],'exact')
                    self.assertFalse(lab.verify(p,{**obs,'objective':obs['objective']+1}))
                    p['effort']=1
                    obs=lab.execute(p)
                    self.assertTrue(lab.verify(p,obs))
                    if n:
                        self.assertEqual(obs['optimality'],'unknown')
                        self.assertFalse(lab.verify(p,{**obs,'optimality':'exact'}))

    def test_registry_bounds(self):
        self.assertEqual(len(REGISTRY),16)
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
