"""Independent finite, analytical, stochastic and integration falsification gates."""
import itertools
import json
import math
import random
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from autogenesis.registry import REGISTRY,SCIENCE_FAMILIES,G_FAMILIES,EXPANSION_FAMILIES,build_registry
from autogenesis import physics_lab as phys,statistics_lab as stats,ecology_lab as eco,economics_lab as econ,language_lab as lang
from autogenesis.science_common import METHODS,draws,trial_seed
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
from autogenesis.cognition import decode_plan
from autogenesis.labs import run,independently_verify


class CampaignH(unittest.TestCase):
    def test_registry_and_hostile_parameters(self):
        self.assertEqual(len(set(REGISTRY)-{'general_invention','software_invention','composed_lab'}),31)
        self.assertEqual(len(SCIENCE_FAMILIES),15)
        self.assertEqual({lab.method_class for lab in REGISTRY.values()},set(METHODS))
        for f in SCIENCE_FAMILIES:
            lab=REGISTRY[f];p=lab.sample(random.Random(5))
            self.assertEqual(lab.metadata()['method_class'],lab.method_class)
            for value in (True,None,1.0,float('nan'),float('inf'),2):
                with self.assertRaises(ValueError): lab.validate({**p,'version':value})
            for k,lo,hi in lab.bounds:
                for v in (lo-1,hi+1):
                    with self.assertRaises(ValueError): lab.validate({**p,k:v})
            with self.assertRaises(ValueError): lab.validate({**p,'script':'exec'})
            self.assertTrue(all(sum(p[k]!=q[k] for k in p)==1 for q in lab.followups(p)))

    def test_replay_and_mutations_all_families(self):
        for f in SCIENCE_FAMILIES:
            lab=REGISTRY[f]
            for seed in range(3):
                p=lab.sample(random.Random(seed+8100))
                obs=run(f,p).observations
                self.assertEqual(obs,lab.execute(p))
                self.assertTrue(independently_verify(f,p,obs)[0],(f,p))
                self.assertEqual(obs['evidence']['method_class'],lab.method_class)
                bad=deepcopy(obs);bad['evidence']['empirical_validation']=True
                self.assertFalse(lab.verify(p,bad))
                bad=deepcopy(obs);bad['evidence']['method_class']='exact_finite' if lab.method_class!='exact_finite' else 'simulation'
                self.assertFalse(lab.verify(p,bad))
                self.assertFalse(lab.verify(p,{**obs,'extra':0}))
                key=lab.observations[0];bad=deepcopy(obs);bad[key]=None
                self.assertFalse(lab.verify(p,bad))

    def test_harmonic_analytic_refinement(self):
        lab=REGISTRY['harmonic_oscillator']
        p={'version':1,'position':1,'velocity':0,'coefficient':2,'steps':8}
        r=lab.execute(p);self.assertTrue(lab.verify(p,r))
        for m,rows in r['integrators'].items():
            errs=[x['max_state_error_nano'] for x in rows]
            self.assertGreater(errs[0],errs[1]);self.assertGreater(errs[1],errs[2])
            self.assertGreater(errs[0]/errs[1],1.5 if m=='explicit_euler' else 3.2)
        q,v=phys.analytic(lab.id,1,0,2,Fraction(1))
        self.assertAlmostEqual(float(q),math.cos(2),places=14)
        self.assertAlmostEqual(float(v),-2*math.sin(2),places=14)
        p.update(position=0,velocity=0)
        z=lab.execute(p)
        self.assertEqual(z['verlet_error_nano'],0)
        self.assertEqual(z['euler_error_nano'],0)
        with self.assertRaises(ValueError): lab.execute({**p,'steps':1})
        with self.assertRaises(ValueError): lab.execute({**p,'coefficient':100})

    def test_conservative_fall_exact_verlet_and_drift(self):
        lab=REGISTRY['conservative_fall']
        p={'version':1,'position':2,'velocity':3,'coefficient':4,'steps':8}
        r=lab.execute(p);self.assertTrue(lab.verify(p,r))
        self.assertEqual(r['integrators']['velocity_verlet'][-1]['endpoint'],[3*10**9,-10**9])
        self.assertEqual(r['verlet_drift_nano'],0)
        self.assertEqual(r['verlet_error_nano'],0)
        self.assertGreater(r['euler_error_nano'],0)
        bad=deepcopy(r);bad['integrators']['velocity_verlet'][0]['endpoint'][0]+=1
        self.assertFalse(lab.verify(p,bad))

    def test_exact_probability_distributions_brute(self):
        from collections import Counter
        for n in range(1,7):
            keys,weights,den=stats.distribution('random_walk',{'steps':n})
            c=Counter(sum(w) for w in itertools.product((-1,1),repeat=n))
            self.assertEqual(weights,[c[k] for k in keys]);self.assertEqual(den,2**n)
            for b in range(2,5):
                keys,weights,den=stats.distribution('occupancy',{'steps':n,'bins':b})
                c=Counter(len(set(w)) for w in itertools.product(range(b),repeat=n))
                self.assertEqual(weights,[c[k] for k in keys]);self.assertEqual(den,b**n)

    def test_fixed_split_and_interval_coverage(self):
        lab=REGISTRY['sampling_estimator']
        for n in (16,64,128):
            for prob in (0,1,4,7,8):
                p={'version':1,'seed':100,'samples':n,'steps':1,'success_eighths':prob}
                r=lab.execute(p)
                self.assertTrue(lab.verify(p,r))
                self.assertGreaterEqual(r['exact_interval_coverage_ppm'],975000)
                d,h=r['splits']['discovery'],r['splits']['holdout']
                self.assertNotEqual(d['seed_namespace_hex'],h['seed_namespace_hex'])
                self.assertEqual(sum(h['histogram']),n)
                self.assertEqual(h['effect_ppm'],round(Fraction(h['successes'],n)*10**6-Fraction(prob,8)*10**6))
                bad=deepcopy(r);bad['splits']['holdout']['coverage_counts'][0]+=1
                self.assertFalse(lab.verify(p,bad))
                bad=deepcopy(r);bad['simultaneous_alpha_ppm']=1
                self.assertFalse(lab.verify(p,bad))
        self.assertNotEqual(trial_seed('random_walk',1,'discovery',0),trial_seed('random_walk',1,'holdout',0))
        self.assertNotEqual(trial_seed('random_walk',1,'holdout',0),trial_seed('random_walk',2,'discovery',0))

    def test_population_invariants_and_limits(self):
        for f in ('predator_prey','population_growth'):
            lab=REGISTRY[f]
            for x in (0,1,50,100):
                p={k:hi for k,lo,hi in lab.bounds};p.update(prey=x,steps=8)
                r=lab.execute(p);self.assertTrue(lab.verify(p,r))
                self.assertTrue(all(0<=v<=eco.CAP for row in r['fine'] for v in row))
                if not x:self.assertTrue(all(row[0]==0 for row in r['fine']))
                if f=='population_growth':
                    self.assertTrue(all(a[0]<=b[0] for a,b in zip(r['fine'],r['fine'][1:])))
                    if x==100:self.assertEqual(r['prey_final_milli'],eco.CAP)
                p.update(growth=0)
                if f=='predator_prey':p.update(interaction=0,mortality=0)
                self.assertEqual(lab.execute(p)['endpoint_sensitivity_milli'],[0,0])

    def test_cellular_automata_exhaustive_small(self):
        for width in range(1,5):
            for initial in itertools.product(range(2),repeat=width):
                for rule in range(256):
                    self.assertEqual(eco.evolve(initial,rule,2),eco.evolve(initial,rule,2,True))
        self.assertEqual(eco.evolve([1,0,1],0,1)[-1],[0,0,0])
        self.assertEqual(eco.evolve([0,1,0],255,1)[-1],[1,1,1])

    def test_allocation_accounting_exhaustive(self):
        for initial in itertools.product(range(3),repeat=3):
            for demand in itertools.product(range(3),repeat=3):
                a=econ.allocation(list(initial),list(demand),4)
                self.assertEqual(a,econ.allocation(list(initial),list(demand),4,True))
                self.assertEqual(a['total'],sum(initial))
                self.assertTrue(all(x>=0 for x in a['holdings']))
                self.assertLessEqual(a['unmet'],sum(max(0,b-a) for a,b in zip(initial,demand)))

    def test_market_matching_brute_and_sensitivity(self):
        for bids in itertools.product(range(3),repeat=3):
            for asks in itertools.product(range(3),repeat=3):
                a=econ.market(list(bids),list(asks),True)
                candidates=[(0,0)]
                for q in range(1,4):
                    for bb in itertools.combinations(bids,q):
                        for aa in itertools.combinations(asks,q):
                            if min(bb)>=max(aa):candidates.append((q,sum(bb)-sum(aa)))
                q,surplus=max(candidates)
                self.assertEqual((a['quantity'],a['surplus']),(q,surplus))
                self.assertEqual(a['buyer_payment'],a['seller_receipts'])
                if q:self.assertLessEqual(a['price_interval'][0],a['price_interval'][1])
                b=econ.market([x+1 for x in bids],list(asks))
                self.assertGreaterEqual(b['quantity'],q)

    def test_uniform_price_is_not_bilateral_matching(self):
        # Two separate bilateral trades would be feasible, but there is no
        # common price for two trades: the uniform-price quantity is one.
        bids=[2,1];asks=[1,2]
        result=econ.market(bids,asks,True)
        self.assertEqual(result['quantity'],1)
        self.assertEqual(result['surplus'],1)
        self.assertEqual(result['price_interval'],[1,2])
        self.assertEqual(econ.uniform_reference(bids,asks),(1,1))

    def test_network_diffusion_monotonicity(self):
        lab=REGISTRY['network_diffusion']
        for seed in range(10):
            p={'version':1,'seed':seed,'size':8,'steps':12,'threshold':seed%9}
            r=lab.execute(p);self.assertTrue(lab.verify(p,r))
            self.assertLessEqual(r['active_scenario'],r['active_baseline'])
            for row,nextrow in zip(r['baseline'],r['baseline'][1:]):
                self.assertTrue(all(a<=b for a,b in zip(row,nextrow)))

    def test_languages_exhaustive(self):
        for n in range(9):
            for word in map(''.join,itertools.product('ab',repeat=n)):
                for grammar in range(3):
                    self.assertEqual(lang.dfa(word,grammar),lang.dfa_ref(word,grammar))
                    self.assertEqual(lang.grammar(word,grammar),lang.grammar_ref(word,grammar))

    def test_edit_distance_and_entropy_known_cases(self):
        words=[''.join(w) for n in range(5) for w in itertools.product('ab',repeat=n)]
        for a,b in itertools.product(words,repeat=2):
            self.assertEqual(lang.edit_distance(a,b),lang.edit_ref(a,b))
            self.assertEqual(lang.edit_distance(a,b),lang.edit_distance(b,a))
            self.assertGreaterEqual(lang.edit_distance(a,b),abs(len(a)-len(b)))
        self.assertEqual(lang.corpus('')['entropy_microbits'],0)
        self.assertEqual(lang.corpus('alpha alpha')['entropy_microbits'],0)
        self.assertEqual(lang.corpus('alpha beta')['entropy_microbits'],1000000)
        self.assertEqual(lang.corpus('a b c d')['entropy_microbits'],2000000)
        self.assertEqual(lang.corpus('a a b'),lang.corpus('a a b',True))

    def test_science_model_plan_allowlist(self):
        f='harmonic_oscillator';p=REGISTRY[f].sample(random.Random(1))
        raw=json.dumps({'steps':[{'family':f,'parameters':p,'after':[]}]})
        self.assertEqual(decode_plan(raw,allowed=SCIENCE_FAMILIES,max_steps=2,exists=lambda *_:False)[0].candidate['family'],f)
        with self.assertRaises(ValueError):
            decode_plan(raw,allowed=G_FAMILIES,max_steps=2,exists=lambda *_:False)
        with self.assertRaises(ValueError):
            decode_plan(raw.replace('"steps": 16','"steps": 0') if p['steps']==16 else json.dumps({'steps':[{'family':f,'parameters':{**p,'steps':0},'after':[]}]}),
                        allowed=SCIENCE_FAMILIES,max_steps=2,exists=lambda *_:False)

    def test_pipeline_diversity_and_typed_knowledge(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp);cfg=Config(home=home,enable_coding=False,cognitive=True,knowledge=True,
                enabled_labs=EXPANSION_FAMILIES,max_experiments=85,daily_experiment_limit=85)
            e=Autogenesis(cfg)
            try:
                for _ in range(450):
                    e.cycle()
                    if e.store.count()==85 and not e.scheduler.active_count(): break
                self.assertEqual(e.store.count(),85)
                self.assertEqual(e.scheduler.counts(),{'succeeded':170})
                self.assertTrue(set(EXPANSION_FAMILIES)<=set(e.store.counts_by_family()))
                for f in SCIENCE_FAMILIES:
                    row=e.store.db.execute('SELECT * FROM goals WHERE family=? LIMIT 1',(f,)).fetchone()
                    evidence=json.loads(row['verification_json'])
                    self.assertEqual(evidence['method_class'],REGISTRY[f].method_class)
                    self.assertIs(evidence['empirical_validation'],False)
                    entry=e.store.knowledge._checked(row['id'])
                    self.assertEqual(entry['method_class'],REGISTRY[f].method_class)
                self.assertTrue(e.store.audit()[0],e.store.audit())
                context=e.store.knowledge.context(SCIENCE_FAMILIES,e.store.latest_tick()+1)
                self.assertEqual(len({REGISTRY[x['family']].domain for x in context}),5)
            finally:e.close()
            e=Autogenesis(Config(home=home,enable_coding=False))
            try:
                self.assertFalse(set(SCIENCE_FAMILIES)&set(e._families()))
                self.assertTrue(e.store.audit()[0])
                f='population_growth';p=REGISTRY[f].sample(random.Random(4))
                with self.assertRaises(ValueError):e.schedule_candidate(e.store.latest_tick()+1,1,assemble(f,p))
            finally:e.close()

    def test_procedural_science_coverage_and_no_default_activation(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,enabled_labs=SCIENCE_FAMILIES,
                                  max_experiments=30,daily_experiment_limit=30))
            try:
                for _ in range(150):
                    e.cycle()
                    if e.store.count()==30 and not e.scheduler.active_count():break
                self.assertTrue(set(SCIENCE_FAMILIES)<=set(e.store.counts_by_family()))
                self.assertTrue(e.store.audit()[0])
            finally:e.close()

    def test_science_crash_recovery_admission_execute_index(self):
        import subprocess,sys,time
        from unittest.mock import patch
        script="""import os,sys,time
from pathlib import Path
from autogenesis.engine import Autogenesis
from autogenesis.config import Config
from autogenesis.brains import assemble
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,enabled_labs=('population_growth',),max_experiments=1))
a=e.store.agent('origin','generalist',1)
p={'version':1,'prey':30,'growth':3,'steps':8}
c=assemble('population_growth',p)
mode=sys.argv[2]
if mode=='admission':
    with e.store.atomic():
        e.schedule_candidate(2,a,c)
        os._exit(73)
g=e.schedule_candidate(2,a,c)
if mode=='execute':
    assert e.scheduler.claim('execute',2,time.time(),families=('population_growth',),goal_id=g)
    os._exit(73)
original=e.store.knowledge.refresh
def crash(row):
    original(row)
    if row['status']=='verified': os._exit(73)
e.store.knowledge.refresh=crash
for _ in range(20):e.cycle()
"""
        with TemporaryDirectory() as tmp:
            for stage in ('admission','execute','index'):
                home=Path(tmp)/stage
                result=subprocess.run([sys.executable,'-c',script,str(home),stage],timeout=30)
                self.assertEqual(result.returncode,73,stage)
                e=Autogenesis(Config(home=home,enable_coding=False,max_experiments=1))
                try:
                    self.assertTrue(e.store.audit()[0],e.store.audit())
                    if stage=='admission':
                        self.assertEqual(e.store.count(),0);self.assertEqual(e.scheduler.counts(),{})
                    else:
                        self.assertEqual(e.store.count('verified'),0)
                        with patch('autogenesis.engine.time.time',return_value=time.time()+3600):
                            for _ in range(10):e.cycle()
                        self.assertEqual(e.store.count('verified'),1)
                        self.assertEqual(e.scheduler.counts(),{'succeeded':2})
                        self.assertTrue(e.store.audit()[0])
                finally:e.close()
