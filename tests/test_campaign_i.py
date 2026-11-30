"""Cross-domain data flow, adversarial provenance, opportunity and migration gates."""
import json
import random
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from autogenesis import director as d,director_graph as g,director_corpus as corpus
from autogenesis.director_types import hypothesis,assess,adapt,concepts,digest,ADAPTERS
from autogenesis.opportunity import choose
from autogenesis.store import Store,canon,fingerprint
from autogenesis.registry import REGISTRY,EXPANSION_FAMILIES
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble

META={'title':'Synthetic fixtures','author':'Test author','license':'CC0-1.0',
      'version':'1','retrieved':'2026-11-30','kind':'full_text'}


def predicate(**changes):
    return dict(version=1,family='graph_invariants',field='edge_count',unit='edges',
                op='le',value=10,scope={},parent=None,**{}) | changes


def run_to(engine,limit):
    for _ in range(10*limit+40):
        engine.cycle()
        if engine.store.count()==limit and not engine.scheduler.active_count(): break
    if engine.store.count()!=limit or engine.scheduler.active_count():
        raise AssertionError((engine.store.count(),engine.scheduler.counts()))


class CampaignI(unittest.TestCase):
    def test_typed_predicates_scope_and_unknown(self):
        h=hypothesis(predicate(scope={'size':[2,5]}))
        src={'family':'graph_invariants','parameters':{'size':3},'status':'verified','observations':{'edge_count':2}}
        self.assertEqual(assess(h,src),'supports')
        self.assertEqual(assess(h,{**src,'observations':{'edge_count':11}}),'counterexample')
        self.assertEqual(assess(h,{**src,'observations':{'edge_count':True}}),'unknown')
        self.assertEqual(assess(h,{**src,'status':'rejected'}),'unknown')
        self.assertEqual(assess(h,{**src,'parameters':{'size':1}}),'out_of_scope')
        for change in ({'unit':'nodes'},{'op':'eval'},{'value':float('nan')},{'value':True},
                       {'version':True},{'scope':{'size':[0,99]}},{'field':'__import__'},
                       {'parent':'unknown'},{'family':'deep_research'}):
            with self.assertRaises(ValueError):hypothesis(predicate(**change))

    def test_revision_and_immutable_corpus(self):
        with TemporaryDirectory() as tmp:
            s=Store(Path(tmp)/'state.sqlite3')
            try:
                self.assertFalse(d.available(s))
                h=d.propose(s,predicate())
                child=d.propose(s,predicate(parent=h,value=8))
                self.assertNotEqual(h,child)
                self.assertEqual(d.propose(s,predicate()),h)
                with self.assertRaises(ValueError):d.propose(s,predicate(parent='a'*64))
                with self.assertRaises(ValueError):d.propose(s,predicate(parent=h,field='component_count',unit='components'))
                self.assertEqual(len(s.knowledge.hypotheses()),6)
                doc=corpus.normalized(META,'line one\nline two\n')
                sid=d.ingest(s,doc)
                self.assertEqual(d.ingest(s,doc),sid)
                self.assertNotEqual(d.ingest(s,corpus.normalized({**META,'version':'2'},doc['text'])),sid)
                c=corpus.cite(doc,1,2)
                packet=d.packet(s,'A bounded claim',[c],[h,child])
                self.assertEqual(g.packet_graph(s,packet)['edges'][0]['type'],'cites_source')
                bad={**c,'quote':'fabricated'}
                with self.assertRaises(ValueError):d.packet(s,'forged',[bad],[h])
                with self.assertRaises(ValueError):d.packet(s,'forged',[{**c,'semantic_validation':0}],[h])
                self.assertTrue(s.audit()[0],s.audit())
                s.db.execute("UPDATE director_records SET payload='{}' WHERE kind='source' AND key=?",(sid,));s.db.commit()
                self.assertFalse(s.audit()[0])
            finally:s.close()

    def test_corpus_bounds_and_metadata_separation(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'local.txt';p.write_text('fixture\n',encoding='utf-8')
            a=corpus.load_local(p,META);self.assertEqual(a['text'],'fixture\n')
            b=corpus.load_local(p,{**META,'kind':'bibliographic_metadata'})
            self.assertNotEqual(digest(a),digest(b))
            self.assertEqual(corpus.cite(b,1,1)['kind'],'bibliographic_metadata')
            for change in ({'license':'unknown'},{'retrieved':'2026-02-30'},{'kind':'claim'}):
                with self.assertRaises(ValueError):corpus.load_local(p,{**META,**change})
            p.write_bytes(b'a'*(corpus.MAX_BYTES+1))
            with self.assertRaises(ValueError):corpus.load_local(p,META)
            p.write_bytes(b'\xff')
            with self.assertRaises(ValueError):corpus.load_local(p,META)
            with self.assertRaises(ValueError):corpus.cite(a,0,1)

    def test_adapter_reference_and_invalid_coercion(self):
        src={'family':'graph_invariants','parameters':{'version':1,'size':6,'seed':2,'shape':0},
             'status':'verified','observations':{'edge_count':12}}
        f,p=adapt('graph_knapsack_v1',src)
        self.assertEqual(f,'knapsack');self.assertEqual(p['capacity'],12);self.assertEqual(p['size'],6)
        self.assertNotEqual(adapt('graph_knapsack_v1',src,1)[1]['seed'],p['seed'])
        for bad in ({**src,'status':'needs_verification'},{**src,'observations':{'edge_count':16}},
                    {**src,'observations':{'edge_count':True}}):
            with self.assertRaises(ValueError):adapt('graph_knapsack_v1',bad)
        with self.assertRaises(ValueError):adapt('automaton_sampling_v1',src)
        for width in range(1,17):
            for active in range(width+1):
                x={'family':'cellular_automaton','parameters':{'version':1,'width':width,'seed':2,'rule':30,'steps':4},
                   'status':'verified','observations':{'active_cells':active}}
                f,p=adapt('automaton_sampling_v1',x)
                from fractions import Fraction
                expected=min(range(9),key=lambda q:(abs(Fraction(q,8)-Fraction(active,width)),-q))
                self.assertEqual(p['success_eighths'],expected)

    def test_opportunity_selection_and_starvation(self):
        families=('finite_automata','priority_queue','trie_prefix')
        candidates=[]
        for i,f in enumerate(families):
            p=REGISTRY[f].sample(random.Random(i))
            candidates.append(dict(family=f,parameters=p,fingerprint=fingerprint(f,p),
                age=i*5,visits=0,failure_count=0,novelty=1,cost=REGISTRY[f].cost,source=None,mode='exploration'))
        for policy in ('fair_v1','adaptive_v1'):
            self.assertEqual(choose(candidates,policy)['selected'],candidates[-1]['fingerprint'])
        bad=deepcopy(candidates);bad[0]['cost']=0
        with self.assertRaises(ValueError):choose(bad,'adaptive_v1')
        bad=deepcopy(candidates);bad[0]['fingerprint']='forged'
        with self.assertRaises(ValueError):choose(bad,'fair_v1')

    def test_pipeline_projects_typed_evidence_and_policy(self):
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            cfg=Config(home=home,enable_coding=False,cognitive=True,knowledge=True,research_director=True,
                enabled_labs=EXPANSION_FAMILIES,max_experiments=60,daily_experiment_limit=60)
            e=Autogenesis(cfg)
            try:
                run_to(e,60)
                self.assertTrue(e.store.audit()[0],e.store.audit())
                projects=g.projects(e.store,limit=50)
                self.assertEqual({p['data']['adapter'] for p in projects if p['state']=='completed'},set(ADAPTERS))
                for p in projects:
                    if p['state']!='completed':continue
                    link=p['link'];src=d.source_goal(e.store,link['source']);target=d.source_goal(e.store,link['target'])
                    self.assertNotEqual(REGISTRY[src['family']].domain,REGISTRY[target['family']].domain)
                    self.assertEqual(adapt(link['adapter'],src,link['replicate']),(target['family'],target['parameters']))
                    self.assertEqual(target['status'],'verified')
                    edges=g.graph(e.store,link['target'])['edges']
                    self.assertTrue({'depends_on','derived_from'}<={x['type'] for x in edges})
                    bad={**link,'source_seal':'0'*64}
                    with self.assertRaises(ValueError):d.validate_record(e.store,'link',p['id'],bad,2**63-1)
                ops=d.scan(e.store,'opportunity',limit=50)
                self.assertEqual({r['data']['requested_mode'] for r in ops},{'exploration','exploitation','replication','negative_followup'})
                self.assertTrue(all(r['data']['decision']==choose(r['data']['candidates'],r['data']['policy']) for r in ops))
                entries=g.retrieve(e.store,limit=8)
                self.assertGreaterEqual(len({x['domain'] for x in entries}),3)
                with self.assertRaises(ValueError):g.retrieve(e.store,['network'])
                with self.assertRaises(ValueError):g.edge('a','b','implies','forged')
                self.assertEqual(len(e.store.knowledge.hypotheses()),6)
                # Retain exact old projection after an opt-out/restart.
            finally:e.close()
            e=Autogenesis(Config(home=home,enable_coding=False))
            try:self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_hypothesis_counterexample_and_packet_contradictions(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,enabled_labs=('graph_invariants',),max_experiments=1))
            try:
                h=d.propose(e.store,predicate(value=-1))
                agent=e.store.agent('origin','generalist',1)
                p={'version':1,'size':3,'seed':1,'shape':1}
                gid=e.schedule_candidate(2,agent,assemble('graph_invariants',p))
                run_to(e,1)
                a=d.get(e.store,'assessment',h+':'+str(gid))
                self.assertEqual(a['verdict'],'counterexample')
                self.assertEqual(a['evidence_role'],'prospective')
                retrospective=d.propose(e.store,predicate(value=99))
                with e.store.atomic():d.observe(e.store,gid)
                self.assertEqual(d.get(e.store,'assessment',retrospective+':'+str(gid))['evidence_role'],'retrospective')
                sid=d.ingest(e.store,corpus.normalized(META,'A fixture.'))
                c=corpus.cite(d.get(e.store,'source',sid),1,1)
                key=d.packet(e.store,'Unverified claim',[c],[h])
                record=d.get(e.store,'packet',key)
                self.assertEqual(record['assessments'][0]['counts'],{'counterexample':1})
                forged={**record,'assessments':[]}
                with self.assertRaises(ValueError):d.append(e.store,'packet',digest(forged),forged)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_research_director_crash_atomicity(self):
        import subprocess,sys
        script="""import os,sys
from pathlib import Path
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis import director
e=Autogenesis(Config(home=Path(sys.argv[1]),enable_coding=False,cognitive=True,knowledge=True,research_director=True,enabled_labs=('graph_invariants','knapsack'),max_experiments=4))
original=director.append
def crash(store,kind,key,data):
    if kind=='project':os._exit(79)
    return original(store,kind,key,data)
director.append=crash
for _ in range(20):e.cycle()
"""
        with TemporaryDirectory() as tmp:
            home=Path(tmp)
            r=subprocess.run([sys.executable,'-c',script,str(home)],timeout=30)
            self.assertEqual(r.returncode,79)
            e=Autogenesis(Config(home=home,enable_coding=False,cognitive=True,knowledge=True,research_director=True,
                                  enabled_labs=('graph_invariants','knapsack'),max_experiments=8,daily_experiment_limit=8))
            try:
                self.assertEqual(e.store.count(),0)
                self.assertFalse(d.available(e.store))
                run_to(e,8)
                self.assertTrue(e.store.audit()[0],e.store.audit())
                self.assertTrue(any(x['state']=='completed' for x in g.projects(e.store)))
            finally:e.close()

    def test_project_contract_rejects_cycles_coercion_and_overrides(self):
        from autogenesis.cognition import decode_project_plan
        from autogenesis.director_types import make_plan
        plan=make_plan('graph_knapsack_v1',{'version':1,'size':6,'seed':2,'shape':0})
        allowed=('graph_invariants','knapsack')
        self.assertEqual(decode_project_plan(canon(plan),allowed=allowed),plan)
        for modification in ({'after':[1]},{'after':[False]},{'adapter':'automaton_sampling_v1'},
                             {'parameters':{'capacity':1}},{'family':'assignment'}):
            q=deepcopy(plan);q['steps'][1].update(modification)
            with self.assertRaises(ValueError):decode_project_plan(canon(q),allowed=allowed)
        with self.assertRaises(ValueError):decode_project_plan(canon(plan),allowed=allowed,max_cost=1)
        with self.assertRaises(ValueError):decode_project_plan(canon(plan),allowed=('graph_invariants',))

    def test_discovery_revision_is_not_confirmation(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,cognitive=True,knowledge=True,research_director=True,
                enabled_labs=('graph_invariants',),max_experiments=1))
            try:
                h=d.propose(e.store,predicate(value=-1))
                agent=e.store.agent('origin','generalist',1)
                gid=e.schedule_candidate(2,agent,assemble('graph_invariants',{'version':1,'size':3,'seed':2,'shape':1}))
                run_to(e,1)
                origins=d.scan(e.store,'proposal_origin')
                self.assertEqual(len(origins),1)
                child=origins[0]['id'];self.assertEqual(origins[0]['data']['parent'],h)
                self.assertEqual(d.get(e.store,'hypothesis',child)['parent'],h)
                with e.store.atomic():d.observe(e.store,gid)
                with self.assertRaises(ValueError):d.get(e.store,'assessment',child+':'+str(gid))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_unrelated_concept_names_remain_distinct(self):
        self.assertIn('graph_theory:v1:graph',concepts('graph_invariants'))
        self.assertNotEqual(set(concepts('cellular_automaton')),set(concepts('finite_automata')))
        self.assertTrue(all(':' in t for t in concepts('prime_gaps')))

    def test_single_step_budget_disables_new_projects(self):
        with TemporaryDirectory() as tmp:
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,cognitive=True,knowledge=True,research_director=True,
                director_policy='fair_v1',cognitive_max_steps=1,enabled_labs=('graph_invariants','knapsack'),
                max_experiments=8,daily_experiment_limit=8))
            try:
                run_to(e,8)
                self.assertEqual(g.projects(e.store),[])
                self.assertTrue(d.scan(e.store,'opportunity'))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_default_flag_and_bounds(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):Config(home=Path(tmp),research_director=True)
            with self.assertRaises(ValueError):Config(home=Path(tmp),director_policy='untrusted')
            e=Autogenesis(Config(home=Path(tmp),enable_coding=False,max_experiments=3))
            try:
                run_to(e,3)
                self.assertFalse(d.available(e.store))
                self.assertTrue(e.store.audit()[0])
            finally:e.close()
