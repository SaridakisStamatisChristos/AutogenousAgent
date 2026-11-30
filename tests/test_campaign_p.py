"""P falsification: independent arithmetic, proof rules, dependency and durability."""
from contextlib import closing
import copy
from fractions import Fraction
from itertools import product
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from autogenesis import math_statements as m,math_proof as p,math_search as s,math_store as j
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import SearchSpace,advance,Checkpoint
from autogenesis.habitat import archive_habitat,verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio,Rule
from autogenesis.symbolic_invention import candidates,evaluate
from autogenesis.store import Store

def eq(a,b):return m.B("eq",a,b)
def add(a,b):return m.B("add",a,b)
def mul(a,b):return m.B("mul",a,b)
def sub(a,b):return m.B("sub",a,b)
def rat(n,d):return m.C(n,d)
def intdom():return {"kind":"int"}
def natdom():return {"kind":"nat"}


class Statements(unittest.TestCase):
    def test_strict_types_and_capture(self):
        for bad in (m.V(1),m.V(True),m.B("div",m.V(),m.C(0)),m.B("div",m.V(),m.V()),
                    {"op":"exec","arg":"print(1)"},m.P(m.V(),65),
                    {"op":"const","num":True,"den":1},m.C(1,0),m.U("edges",m.V())):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                m.statement([intdom()],eq(bad,m.C(0)))
        for d in ({"kind":"graph","width":6},{"kind":"finite_int","lo":3,"hi":2},
                  {"kind":"finite_rat","lo":0,"hi":1,"den":0},{"kind":"int","width":1}):
            with self.assertRaises(ValueError):m.statement([d],eq(m.V(),m.V()))
        # Under sum binder slot 0 is i; outer x/y are slots 1/2.
        term=m.S(m.V(),add(m.V(),m.V(1)))
        got=m.substitute(term,0,m.V(1))
        self.assertEqual(got,m.S(m.V(1),add(m.V(),m.V(2))))
        st=m.statement([natdom(),natdom()],eq(got,m.S(m.V(1),add(m.V(),m.V(2)))))
        self.assertEqual(m.evaluate(st,[1,3]),"true")
        st=m.statement([natdom(),natdom()],eq(got,m.C(12)))
        self.assertEqual(m.evaluate(st,[1,3]),"false") # 1+2+3 + 3*3 = 15
        with self.assertRaises(ValueError):m.strict_load('{"x":1,"x":2}')
        with self.assertRaises(ValueError):m.strict_load('{"x":NaN}')

    def test_independent_exact_numeric_domains(self):
        x,y=m.V(),m.V(1)
        st=m.statement([{"kind":"rat"},intdom()],
            eq(m.B("div",mul(add(x,y),m.C(6)),m.C(3)),add(mul(m.C(2),x),mul(m.C(2),y))))
        for a,b,c in product(range(-4,5),range(1,4),range(-3,4)):
            q=Fraction(a,b);v=[[q.numerator,q.denominator],c]
            self.assertEqual(m.evaluate(st,v),"true")
            self.assertEqual(m.evaluate(st,v,reference=True),"true")
        with self.assertRaises(ValueError):m.evaluate(st,[[2,4],0])
        with self.assertRaises(ValueError):m.evaluate(st,[[1,2],True])
        self.assertEqual(m.normalize(st),st)
        self.assertEqual(m.identity(st),m.identity(copy.deepcopy(st)))

    def test_finite_product_and_graph_oracles(self):
        ds=[{"kind":"finite_int","lo":-2,"hi":2},{"kind":"finite_rat","lo":-2,"hi":2,"den":2}]
        st=m.statement(ds,eq(add(m.V(),m.V(1)),add(m.V(1),m.V())))
        expected={m.canonical([i,[q.numerator,q.denominator]]) for i in range(-2,3) for q in (Fraction(a,2) for a in range(-2,3))}
        self.assertEqual(m.finite_total(st),25)
        self.assertEqual({m.canonical(x) for x in m.cases(st)},expected)
        for width in range(5):
            for mask in range(1<<(width*(width-1)//2)):
                edges=[(a,b) for a in range(width) for b in range(a+1,width)]
                deg=sum(sum(bool(mask&(1<<i)) for i,e in enumerate(edges) if v in e) for v in range(width))
                q=m.statement([{"kind":"graph","width":width}],eq(m.U("degree_sum",m.V()),m.C(deg)))
                self.assertEqual(m.evaluate(q,[mask]),"true");self.assertEqual(m.evaluate(q,[mask],reference=True),"true")
        for width in range(5):
            for mask in range(1<<width):
                q=m.statement([{"kind":"set","width":width}],eq(m.U("card",m.U("complement",m.V())),m.C(width-mask.bit_count())))
                self.assertEqual(m.evaluate(q,[mask]),"true");self.assertEqual(m.evaluate(q,[mask],reference=True),"true")

    def test_rank_strata_and_no_historical_reinterpretation(self):
        rows=[m.generated(i) for i in range(120)]
        self.assertEqual(len({m.identity(x) for x in rows}),len(rows))
        self.assertGreater(m.complexity(m.generated(12000)),m.complexity(m.generated(0)))
        self.assertEqual(m.generated(0)["conclusion"]["args"][0]["exponent"],2)
        self.assertGreater(m.generated(12000)["conclusion"]["args"][0]["exponent"],2)
        c=SearchSpace("p_conjecture").candidate(m.MAX_RANK)
        self.assertGreater(c.complexity,0);self.assertEqual(c.length,1)
        old=candidates()
        self.assertIs(evaluate(old[0],8),True)
        self.assertIs(evaluate(old[1],8),False)


class Certificates(unittest.TestCase):
    def test_generated_states_and_exact_witness_minimization(self):
        states=("proved","proved","refuted","proved","proved","finite_verified","finite_verified",
                "finite_surviving","refuted","finite_surviving","proved","unknown")
        for i,state in enumerate(states):
            r=s.research(m.generated(i))
            self.assertEqual(r["state"],state,(i,r["attempts"]))
            self.assertTrue(s.verify_record(r),i)
            if state=="refuted":
                w=r["observations"]["witness"];self.assertTrue(w["minimized"])
                self.assertEqual(m.evaluate(r["statement"],w["assignment"],reference=True),"false")
                self.assertTrue(all(x["result"]!="false" for x in r["observations"]["rows"][:-1]))
        r=s.research(m.generated(2));self.assertEqual(r["observations"]["witness"]["assignment"],[1])
        self.assertGreater(r["observations"]["modular_rejections"],0)
        self.assertEqual(s.research(m.generated(8))["observations"]["witness"]["assignment"],[1])

    def test_polynomial_cert_and_multivariate_rational_identity(self):
        x,y=m.V(),m.V(1)
        st=m.statement([{"kind":"rat"},intdom()],eq(m.P(add(x,y),2),add(add(m.P(x,2),mul(m.C(2),mul(x,y))),m.P(y,2))))
        c=p.produce(st,"ring")
        self.assertIsNotNone(c);self.assertTrue(p.check(st,c))
        self.assertEqual(p.verified_class(st,c),"proved")
        for mutate in (lambda z:z["payload"]["normal_forms"][0]["left"].pop(),
                       lambda z:z.__setitem__("statement","0"*64),
                       lambda z:z.__setitem__("version",True),
                       lambda z:z.__setitem__("rule","admitted"),
                       lambda z:z.__setitem__("dependencies",[{"statement":"x","certificate_sha256":"y"}]),
                       lambda z:z["payload"].__setitem__("axiom","sorry")):
            bad=copy.deepcopy(c);mutate(bad);self.assertFalse(p.check(st,bad))
        changed=copy.deepcopy(st);changed["conclusion"]["args"][1]=m.C(0)
        self.assertFalse(p.check(changed,c))
        # Forging the new statement digest and equal asserted forms still fails.
        bad=copy.deepcopy(c);bad["statement"]=m.identity(changed)
        self.assertFalse(p.check(changed,bad))

    def test_induction_and_premises(self):
        st=m.generated(4);c=p.produce(st,"induction");self.assertTrue(p.check(st,c))
        self.assertEqual(len(c["payload"]["normal_forms"]),2)
        wrong=copy.deepcopy(st);wrong["conclusion"]["args"][1]=add(wrong["conclusion"]["args"][1],m.C(1))
        self.assertIsNone(p.produce(wrong,"induction"))
        self.assertFalse(p.check(wrong,c))
        bad=copy.deepcopy(c);bad["payload"]["normal_forms"].pop();self.assertFalse(p.check(st,bad))
        dependent=m.statement([natdom()],eq(m.S(m.V(),m.V(1)),mul(m.V(),m.V())))
        self.assertIsNone(p.produce(dependent,"induction")) # sum body depends on n
        premise=m.generated(10);cert=p.produce(premise,"premise");self.assertTrue(p.check(premise,cert))
        no=copy.deepcopy(premise);no["assumptions"]=[];forged=copy.deepcopy(cert);forged["statement"]=m.identity(no)
        self.assertFalse(p.check(no,forged))

    def test_finite_exhaustion_not_unbounded(self):
        st=m.generated(5);c=p.produce(st,"finite");self.assertTrue(p.check(st,c))
        self.assertEqual(p.verified_class(st,c),"finite_verified")
        self.assertEqual(c["payload"]["count"],64)
        bad=copy.deepcopy(c);bad["payload"]["count"]-=1;self.assertFalse(p.check(st,bad))
        bad=copy.deepcopy(c);bad["payload"]["rows_sha256"]="0"*64;self.assertFalse(p.check(st,bad))
        self.assertIsNone(p.produce(m.generated(9),"finite"))
        self.assertIsNone(p.produce(m.generated(7),"finite"))
        self.assertIsNone(p.produce(m.generated(8),"finite"))

    def test_dependency_context_and_cycle(self):
        a,b=m.generated(0),m.generated(1);root=p.produce(a,"ring")
        lemma={"statement":a,"certificate":root};prior={m.identity(a):lemma}
        c=p.produce(b,"bridge",lemma);self.assertTrue(p.check(b,c,prior));self.assertFalse(p.check(b,c))
        self.assertEqual(s.research(b,priors=[lemma])["certificate"]["rule"],"bridge")
        bad=copy.deepcopy(c);bad["dependencies"][0]["certificate_sha256"]="0"*64;self.assertFalse(p.check(b,bad,prior))
        wrong=copy.deepcopy(lemma);wrong["statement"]["assumptions"]=[eq(m.V(),m.C(0))]
        self.assertIsNone(p.produce(b,"bridge",wrong))
        # A self-reference with a syntactically valid certificate cannot justify itself.
        selfref=p.produce(b,"bridge",{"statement":b,"certificate":p.produce(b,"ring")})
        self.assertFalse(p.check(b,selfref,{m.identity(b):{"statement":b,"certificate":selfref}}))
        # Mutated lemma payload fails even if the dependency hash is recomputed.
        wrong=copy.deepcopy(lemma);wrong["certificate"]["payload"]["normal_forms"][0]["left"]=[]
        made=p.produce(b,"bridge",wrong)
        self.assertFalse(p.check(b,made,{m.identity(a):wrong}))
        with self.assertRaises(ValueError):s.research(b,priors=[wrong])

    def test_budget_and_record_tampering(self):
        r=s.research(m.generated(11));self.assertEqual(r["state"],"unknown")
        self.assertTrue(r["observations"]["unknown_evaluations"])
        self.assertIsNone(r["certificate"])
        r=s.research(m.generated(2))
        for mutate in (lambda z:z.__setitem__("state","proved"),
                       lambda z:z["observations"]["witness"].__setitem__("assignment",[2]),
                       lambda z:z["observations"]["rows"][0].__setitem__("result","false"),
                       lambda z:z["observations"].__setitem__("modular_rejections",0),
                       lambda z:z["scope"].__setitem__("assignment_budget",1)):
            bad=copy.deepcopy(r);mutate(bad);self.assertFalse(s.verify_record(bad))
        r=s.research(m.generated(4))
        for mutate in (lambda z:z.__setitem__("certificate_sha256","0"*64),
                       lambda z:z["attempts"][0].__setitem__("rule","ring"),
                       lambda z:z["certificate"]["payload"]["normal_forms"].pop()):
            bad=copy.deepcopy(r);mutate(bad);self.assertFalse(s.verify_record(bad))


class Durable(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def engine(self,name="home",**kw):
        portfolio=Portfolio("math", (Rule("general_invention",1,100),Rule("modular_permutation",1,1)),False,"fair_v1")
        return Autogenesis(Config(home=self.root/name,open_ended=True,mathematical_discovery=kw.pop("mathematical_discovery",True),
                    enable_coding=False,max_experiments=kw.pop("max_experiments",None),daily_experiment_limit=200,
                    portfolio=portfolio,**kw))
    def fill(self,e,n):
        for _ in range(6*n+12):
            if len(j.page(e.store,limit=50)["rows"])>=n:break
            self.assertIsNotNone(e.frontier.step(supervised=False))
        self.assertEqual(len(j.page(e.store,limit=50)["rows"]),n)

    def test_durable_lemma_reuse_and_snapshot(self):
        e=self.engine()
        try:
            self.fill(e,5);rows=j.page(e.store)["rows"]
            self.assertEqual([x["research"]["state"] for x in rows],["proved","proved","refuted","proved","proved"])
            self.assertEqual(rows[1]["research"]["certificate"]["rule"],"bridge")
            seq,plan=j._one(e.store,j.PLAN,rows[1]["node"])
            self.assertEqual(plan["prior_refs"][0]["seq"],rows[0]["seq"]);self.assertLess(rows[0]["seq"],seq)
            data=j.bundle(e.store,rows[1]["node"]);self.assertTrue(j.verify_bundle(data))
            bad=copy.deepcopy(data);bad["dependencies"]=[];self.assertFalse(j.verify_bundle(bad))
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()
        snap=archive_habitat(self.root/"home",self.root/"snap");self.assertTrue(verify_snapshot(snap)[0])
        restore_snapshot(snap,self.root/"restored")
        e=self.engine("restored")
        try:self.assertEqual(j.page(e.store)["rows"],rows);self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_atomic_completion_and_stale_fence(self):
        e=self.engine()
        try:
            # First rank in the shared family is M expression, next is P.
            self.assertIsNotNone(e.frontier.step(supervised=False))
            w=e.frontier.claim();self.assertEqual(w.candidate.space.name,"p_conjecture")
            cp,done=advance(w)
            original=j.record
            def fail(*args):
                original(*args);raise RuntimeError("after proof journal")
            with patch.object(j,"record",side_effect=fail):
                with self.assertRaises(RuntimeError):e.frontier.complete(w,cp,done)
            self.assertFalse(j.page(e.store)["rows"])
            self.assertIsNone(e.store.db.execute("SELECT fence FROM m_receipts WHERE fence=?",(w.fence,)).fetchone())
        finally:e.close()
        e=self.engine()
        try:
            self.fill(e,1);rows=j.page(e.store)["rows"];self.assertGreater(rows[0]["fence"],w.fence)
            with self.assertRaises(RuntimeError):e.frontier.complete(w,cp,done)
            self.assertTrue(e.store.audit()[0])
            e.store.db.execute("DELETE FROM events WHERE type=?",(j.RECORD,))
            self.assertFalse(j.audit(e.store)[0]);e.store.db.rollback()
        finally:e.close()

    def test_opt_in_and_shared_quota(self):
        with self.assertRaises(ValueError):Config(home=self.root,mathematical_discovery=True)
        with self.assertRaises(ValueError):Config(home=self.root,proof_policy="fixed_v1")
        e=self.engine(max_experiments=2)
        try:
            self.fill(e,1)
            self.assertEqual(e.store.budget_count(),2)
            self.assertEqual(e.store.budget_family_counts(),{"general_invention":2})
            self.assertIsNone(e.frontier.claim())
        finally:e.close()
        e=self.engine(mathematical_discovery=False,max_experiments=4)
        try:
            for _ in range(8):
                if e.frontier.step(supervised=False) is None:break
            self.assertEqual(len(j.page(e.store)["rows"]),1)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_prior_provenance_tamper(self):
        e=self.engine()
        try:
            self.fill(e,2)
            rows=j.page(e.store)["rows"];seq,plan=j._one(e.store,j.PLAN,rows[1]["node"])
            forged=copy.deepcopy(plan);forged["prior_refs"][0]["seq"]=seq
            with self.assertRaises(ValueError):j._priors(e.store,forged,seq)
            forged=copy.deepcopy(plan);forged["prior_refs"][0]["certificate_sha256"]="0"*64
            with self.assertRaises(ValueError):j._priors(e.store,forged,seq)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()


class InheritedReadiness(unittest.TestCase):
    def test_version_probe_budget_distinct_from_runtime(self):
        from autogenesis import hardware_backend as hb,synthesis_backend as nb
        from autogenesis import synthesis_search as ns,synthesis_verify as nv
        image="sha256:"+"a"*64
        isolated=hb.Isolated(image)
        with patch.object(isolated,"_invoke",return_value=b"g++ (GCC) 14.3.0") as invoke:
            self.assertIn("GCC",isolated.compiler("cpp"))
            self.assertEqual(invoke.call_args.kwargs["timeout"],20)
        worker=nb.Backend(image)
        program=ns.build("sort",ns.genome("sort",0))
        inputs=nv.cases("sort",0,"discovery")
        with patch.object(worker,"pin"),patch.object(worker,"_invoke",side_effect=[b"Python 3.11.18",b"[]"]) as invoke:
            with self.assertRaises((ValueError,RuntimeError)):
                worker.run(program,inputs,"python")
            self.assertEqual(invoke.call_args_list[0].kwargs["timeout"],20)
            self.assertNotIn("timeout",invoke.call_args_list[1].kwargs)
        self.assertEqual(worker.timeout,30)


if __name__=="__main__":unittest.main()
