"""Campaign J falsifiers: independent finite oracles, partition isolation and artifacts."""
import itertools
import json
import random
import unittest
from bisect import bisect_left,bisect_right
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from autogenesis import invention_spaces as s,symbolic_invention as sym,software_invention as sw,invention_artifacts as art
from autogenesis.registry import REGISTRY,J_FAMILIES,EXPANSION_FAMILIES
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.store import Store,canon
from autogenesis.coding import validate_source
from autogenesis.labs import independently_verify


def params(domain=0,seed=17,effort=4):
    return {'version':1,'domain':domain,'seed':seed,'effort':effort}


def drain(e,limit):
    for _ in range(10*limit+60):
        e.cycle()
        if e.store.count()==limit and not e.scheduler.active_count():break
    if e.store.count()!=limit or e.scheduler.active_count():
        raise AssertionError((e.store.count(),e.scheduler.counts()))


class CampaignJ(unittest.TestCase):
    def test_graph_exhaustive_small_independent_oracle(self):
        for n in range(1,5):
            pairs=list(itertools.combinations(range(n),2))
            for mask in range(1<<len(pairs)):
                edges=[list(x) for i,x in enumerate(pairs) if mask>>i&1]
                for a,b in itertools.product(range(n),repeat=2):
                    case={'n':n,'edges':edges,'source':a,'target':b}
                    expected=s.graph_ref(case)
                    for strategy in ('bfs','bidirectional_bfs','full_bfs'):
                        actual,count=s.graph_run(strategy,case)
                        self.assertEqual(actual,expected)
                        self.assertGreaterEqual(count,0)
        case={'n':3,'edges':[[0,1],[0,2],[1,2]],'source':0,'target':2}
        self.assertEqual(s.graph_ref(case),1)
        self.assertEqual(s.graph_run('first_dfs_path',case)[0],2)

    def test_range_duplicates_empty_and_all_strategies(self):
        for n in range(6):
            for values in itertools.combinations_with_replacement(range(-2,3),n):
                queries=[[a,b] for a in range(-3,4) for b in range(a,4)]
                case={'values':list(values),'queries':queries}
                expected=[bisect_right(values,b)-bisect_left(values,a) for a,b in queries]
                for strategy in s.STRATEGIES[1]:
                    self.assertEqual(s.range_run(strategy,case)[0],expected)
                self.assertEqual(s.range_ref(case),expected)

    def test_knapsack_independent_exhaustion(self):
        rng=random.Random(18)
        for n in range(8):
            for _ in range(20):
                items=[[rng.randint(1,5),rng.randint(0,7)] for i in range(n)]
                cap=rng.randint(0,12)
                best=max(sum(v for i,(w,v) in enumerate(items) if mask>>i&1)
                         for mask in range(1<<n) if sum(w for i,(w,v) in enumerate(items) if mask>>i&1)<=cap)
                case={'items':items,'capacity':cap}
                self.assertEqual(s.knapsack_ref(case),best)
                for strategy in s.STRATEGIES[2]:self.assertEqual(s.knapsack_run(strategy,case)[0],best)

    def test_disjoint_partitions_and_replay(self):
        for domain in range(3):
            for seed in range(4):
                p=params(domain,seed)
                sets=[{canon(c) for c in s.cases(domain,seed,x)} for x in s.PARTITIONS]
                for a,b in itertools.combinations(sets,2):self.assertFalse(a&b)
                r=s.discover(p);self.assertTrue(s.verify(p,r))
                self.assertEqual(len(r['discovery']),4)
                self.assertEqual({x['strategy'] for x in r['discovery']},set(s.STRATEGIES[domain]))
                self.assertEqual(r['checks']['holdout']['selected']['strategy'],r['selected'])
                self.assertNotEqual(r['checks']['holdout']['selected']['input_sha256'],r['checks']['replication']['selected']['input_sha256'])
                bad=deepcopy(r);bad['holdout_cost']+=1
                self.assertFalse(s.verify(p,bad))
                bad=deepcopy(r);bad['discovery'].pop()
                self.assertFalse(s.verify(p,bad))
                if r['improved']:
                    self.assertTrue(all(x['selected']['cost']<x['baseline']['cost'] for x in r['checks'].values()))

    def test_holdout_cannot_reselect_candidate(self):
        p=params(0,32);original=s.cases;prior=s.discover(p)
        def changed(domain,seed,part):
            result=original(domain,seed,part)
            if part=='holdout':
                return [{**c,'edges':[]} for c in result]
            return result
        with patch.object(s,'cases',side_effect=changed):
            new=s.discover(p)
        self.assertEqual(prior['selected'],new['selected'])
        self.assertEqual(prior['discovery'],new['discovery'])
        self.assertNotEqual(prior['checks']['holdout']['selected']['input_sha256'],new['checks']['holdout']['selected']['input_sha256'])

    def test_symbolic_exact_types_and_counterexamples(self):
        from fractions import Fraction
        for ast in sym.candidates():
            normalized,typ=sym.normalize(ast)
            self.assertEqual(typ,'bool')
            self.assertEqual(sym.normalize(normalized),(normalized,typ))
            for n in range(2,30):
                self.assertEqual(sym.evaluate(ast,n),sym.evaluate(ast,n,reference=True))
        self.assertEqual(sym.evaluate(sym.B('add',sym.C(1,3),sym.C(1,6)),0),[1,2])
        self.assertEqual(sym.evaluate(sym.R(sym.B('add',sym.V('prev'),sym.V('i'))),6),[21,1])
        self.assertFalse(sym.evaluate(sym.candidates()[1],2))
        r=s.discover(params(3));self.assertTrue(s.verify(params(3),r))
        self.assertNotEqual(r['origin'],s.discover(params(3,18))['origin'])
        self.assertTrue(all(not set(r['origin']['fit_inputs'])&set(c['checks']['holdout']['inputs']) for c in r['candidates']))
        self.assertEqual(sym.evaluate(sym.B('choose',sym.C(1),sym.C(3)),0),[0,1])
        self.assertIn('counterexample',{c['verdict'] for c in r['candidates']})
        self.assertIn('finite_survival',{c['verdict'] for c in r['candidates']})
        self.assertEqual(r['acceptance'],'finite_conjecture_evidence')
        for bad in ({'op':'eval','code':'1'},sym.V('__import__'),sym.C(True),sym.C(1,0),
                    sym.B('mod',sym.C(1,2),sym.C(1)),sym.B('add',sym.B('eq',sym.C(1),sym.C(1)),sym.C(1))):
            with self.assertRaises(ValueError):sym.normalize(bad)
        expr=sym.C(1)
        for _ in range(15):expr=sym.B('add',expr,sym.C(1))
        with self.assertRaises(ValueError):sym.normalize(expr)
        with self.assertRaises(ArithmeticError):sym.evaluate(sym.B('div',sym.C(1),sym.C(0)),1)
        with self.assertRaises(ValueError):sym.evaluate(sym.C(1),65)

    def test_generated_symbolic_fit_independent_closed_form(self):
        for seed in range(24):
            p=params(3,seed);r=s.discover(p);origin=r['origin']
            selected=next(c for c in r['candidates'] if c['candidate']==0)
            for n in (0,1,2,3,8,16,24,64):
                direct=sum(origin['coefficient']*i**origin['power']+origin['offset'] for i in range(1,n+1))
                from math import comb
                from fractions import Fraction
                fitted=sum(Fraction(*v)*(comb(n,k) if k<=n else 0)
                           for k,v in enumerate(origin['basis_coefficients']))
                self.assertEqual(fitted,direct)
                self.assertTrue(sym.evaluate(selected['predicate'],n,reference=True))
            self.assertEqual(selected['verdict'],'finite_survival')

    def test_software_records_not_isolated_evidence(self):
        p={'version':1,'seed':3,'effort':3}
        for source in sw.SOURCES.values():validate_source(source)
        inputs=sw.cases(p,'discovery');outputs=[sw.reference(x) for x in inputs]
        good=sw.record('binary_index',inputs,outputs)
        bad=sw.record('exclusive_upper',inputs,[[sum(lo<=v<hi for v in x['values']) for lo,hi in x['queries']] for x in inputs])
        self.assertTrue(good['all_passed']);self.assertFalse(bad['all_passed'])
        self.assertTrue(sw.check_record('binary_index',inputs,good))
        mutated=deepcopy(good);mutated['outputs'][0][0]=True
        self.assertFalse(sw.check_record('binary_index',inputs,mutated))
        self.assertFalse(sw.verified(p,{},None))
        self.assertFalse(independently_verify('software_invention',p,{})[0])
        self.assertFalse(REGISTRY['software_invention'].verify(p,{}))
        partitions=[{canon(c) for c in sw.cases(p,part)} for part in s.PARTITIONS]
        for a,b in itertools.combinations(partitions,2):self.assertFalse(a&b)

    def test_registry_and_hostile_contracts(self):
        self.assertEqual(set(J_FAMILIES),{'general_invention','software_invention'})
        self.assertFalse(set(J_FAMILIES)&set(EXPANSION_FAMILIES))
        self.assertEqual(len(set(REGISTRY)-{'composed_lab'}),33)
        for p in (params(domain=4),params(seed=-1),params(effort=0),{**params(),'domain':True},{**params(),'script':'exec'}):
            with self.assertRaises(ValueError):s.discover(p)
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):Config(home=Path(tmp),generalized_invention=True)
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,max_experiments=1))
            try:
                a=e.store.agent('origin','generalist',1)
                with self.assertRaises(ValueError):e.schedule_candidate(2,a,assemble('general_invention',params()))
                drain(e,1)
                self.assertFalse(set(J_FAMILIES)&set(e.store.counts_by_family()))
            finally:e.close()

    def test_autonomous_pipeline_and_artifact_restoration(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat'
            e=Autogenesis(Config(home=home,enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,
                enabled_labs=EXPANSION_FAMILIES,max_experiments=26,daily_experiment_limit=26))
            try:
                drain(e,26)
                self.assertEqual(e.scheduler.counts(),{'succeeded':52})
                self.assertTrue(e.store.audit()[0],e.store.audit())
                catalog=art.catalog(e.store,limit=50)
                self.assertEqual({x['parameters']['domain'] for x in catalog},{0,1,2,3})
                self.assertTrue(all(x['status']=='verified' for x in catalog))
                item=next(x for x in catalog if x['exportable'])
                folder=art.export(e.store,e.cfg.artifacts_dir,item['goal_id'])
                self.assertEqual(art.export(e.store,e.cfg.artifacts_dir,item['goal_id']),folder)
                m=art.reuse(e.store,e.cfg.artifacts_dir,folder.name,item['observation']['domain'])
                self.assertEqual(m['parent_goal'],item['goal_id'])
                self.assertTrue(art.replay_artifact(e.store,e.cfg.artifacts_dir,folder.name,item['observation']['domain'])['replayed'])
                self.assertEqual(len(list(art.export_events(e.store))),1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
                with self.assertRaises(ValueError):art.reuse(e.store,e.cfg.artifacts_dir,folder.name,'other')
                with self.assertRaises(ValueError):art.reuse(e.store,e.cfg.artifacts_dir,'../escape',item['observation']['domain'])
            finally:e.close()
            snapshot=archive_habitat(home,root/'snapshot')
            self.assertTrue(verify_snapshot(snapshot)[0])
            restore_snapshot(snapshot,root/'restored')
            st=Store(root/'restored'/'state.sqlite3')
            try:
                self.assertTrue(st.audit()[0],st.audit())
                self.assertEqual(art.reuse(st,root/'restored'/'artifacts',folder.name,item['observation']['domain']),m)
                bad=root/'restored'/'artifacts'/'generalized_invention'/folder.name/'recipe.json'
                bad.write_text('{}')
                with self.assertRaises(ValueError):art.verify_exports(st,root/'restored'/'artifacts')
            finally:st.close()

    def test_artifact_missing_and_forged_event_are_detected(self):
        import shutil
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,max_experiments=1))
            try:
                drain(e,1)
                item=art.catalog(e.store)[0]
                folder=art.export(e.store,e.cfg.artifacts_dir,item['goal_id'])
                shutil.rmtree(folder)
                with self.assertRaises(ValueError):art.verify_exports(e.store,e.cfg.artifacts_dir)
                with self.assertRaises(ValueError):art.export(e.store,e.cfg.artifacts_dir,item['goal_id'])
                e.store.event(e.store.latest_tick(),art.EVENT,{'address':'0'*64},goal_id=item['goal_id'])
                self.assertFalse(e.store.audit()[0])
            finally:e.close()

    def test_interrupted_export_recovers_only_exact_bytes(self):
        import subprocess,sys
        script="""import os,sys
from pathlib import Path
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis import invention_artifacts as art
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,max_experiments=1))
for _ in range(30):
    e.cycle()
    if e.store.count('verified')==1 and not e.scheduler.active_count():break
art.export_record=lambda *args:os._exit(82)
art.export(e.store,e.cfg.artifacts_dir,1)
"""
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat'
            result=subprocess.run([sys.executable,'-c',script,str(home)],timeout=30)
            self.assertEqual(result.returncode,82)
            e=Autogenesis(Config(home=home,enable_coding=False,max_experiments=1))
            try:
                self.assertEqual(len(list(art.export_events(e.store))),0)
                with self.assertRaises(ValueError):art.verify_exports(e.store,e.cfg.artifacts_dir)
                folder=art.export(e.store,e.cfg.artifacts_dir,1)
                self.assertEqual(len(list(art.export_events(e.store))),1)
                art.verify_exports(e.store,e.cfg.artifacts_dir)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
            snapshot=archive_habitat(home,root/'snapshot')
            self.assertTrue(verify_snapshot(snapshot)[0])

    def test_software_admission_requires_ready_isolation(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,max_experiments=1))
            try:
                a=e.store.agent('origin','generalist',1)
                with self.assertRaises(ValueError):
                    e.schedule_candidate(2,a,assemble('software_invention',{'version':1,'seed':1,'effort':3}))
                self.assertEqual(e.store.count(),0)
                self.assertEqual(e.scheduler.counts(),{})
            finally:e.close()

    def test_interrupted_invention_admission_is_atomic(self):
        import subprocess,sys
        script="""import os,sys
from pathlib import Path
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis import generalized
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,max_experiments=1))
a=e.store.agent('origin','generalist',1)
with e.store.atomic():
    assert generalized.admit(e,2,a)
    os._exit(81)
"""
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            self.assertEqual(subprocess.run([sys.executable,'-c',script,str(home)],timeout=30).returncode,81)
            e=Autogenesis(Config(home=home,enable_coding=False,cognitive=True,knowledge=True,generalized_invention=True,max_experiments=1))
            try:
                self.assertEqual(e.store.count(),0);self.assertEqual(e.scheduler.counts(),{})
                drain(e,1)
                self.assertEqual(e.store.count('verified'),1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
