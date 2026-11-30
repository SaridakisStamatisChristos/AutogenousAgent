"""Independent Campaign N contract, falsification and persistence tests.

Only the explicitly named real Docker CI gate qualifies a physical backend.
Test doubles below exercise failure handling and journal semantics only.
"""
import copy
import itertools
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autogenesis import synthesis_ir as ir, synthesis_search as search
from autogenesis import synthesis_verify as verify, synthesis_lower as lower
from autogenesis import synthesis_backend as backend, synthesis_store as journal
from autogenesis import synthesis_artifacts as artifacts
from autogenesis.coding import CodeRejected, SandboxUnavailable
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier_spaces import N_SPACES, advance
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio, Rule

P="sha256:"+"a"*64
C="sha256:"+"b"*64


def valid_program(domain):
    # Independent explicit predicates used as test controls, not injected
    # into the synthesis candidate selection.
    p={"sort":["gt",["v",0],["v",1]],
       "range":["and",["ge",["v",0],["v",1]],["le",["v",0],["v",2]]],
       "graph":["lt",["v",0],["v",1]],
       "knapsack":["le",["v",0],["v",1]]}[domain]
    return search.build(domain,{"variant":0,"predicate":p})


def replay_program(domain,p):
    return {"version":1,"domain":domain,"body":p}


class IRTests(unittest.TestCase):
    def test_exact_rational_and_map(self):
        node=["qadd",["rat",["i",1],["i",3]],["q",[1,6]]]
        self.assertEqual(ir.interpret(node,(),[])[0],[1,2])
        node=["lookup",["put",["map"],["i",4],["i",9]],["i",4],["i",0]]
        self.assertEqual(ir.interpret(node,(),[])[0],9)
        node=["pair",["fst",["pair",["i",2],["i",4]]],["snd",["pair",["i",3],["i",5]]]]
        self.assertEqual(ir.interpret(node,(),[])[0],[2,5])

    def test_generic_versioned_function(self):
        f={"version":1,"inputs":["q","q"],"output":"q","body":["qmul",["v",0],["v",1]]}
        self.assertEqual(ir.evaluate_function(f,[[2,3],[9,4]])[0],[3,2])
        with self.assertRaises(ValueError):
            ir.validate_function({**f,"version":True})

    def test_structural_fold_and_recursion(self):
        # Independent arithmetic sum, including zero and negative count.
        for mode in ("fold","recur"):
            node=[mode,["v",0],["i",0],["add",["v",1],["v",2]]]
            for n in range(20):
                self.assertEqual(ir.interpret(node,("i",),[n])[0],n*(n-1)//2)
            with self.assertRaises(ir.ResourceLimit):
                ir.interpret(node,("i",),[-1])
            with self.assertRaises(ir.ResourceLimit):
                ir.interpret(node,("i",),[4097])
            with self.assertRaises(ir.ResourceLimit):
                ir.interpret(node,("i",),[20],ir.Limits(fuel=8))

    def test_malformed_and_unauthorized_ast(self):
        for node in (["open","/etc/passwd"],["import","os"],["eval","1"],
                     ["v",2],["v",True],["i",True],["i","4"],["if",["i",1],["i",2],["i",3]],
                     ["fold",["i",1],["i",0],["array",["i",1]]],
                     ["let",["i",1],["v",2]],["array",["b",True]],
                     ["q",[2,4]],["q",[1,0]]):
            with self.subTest(node=node):
                with self.assertRaises((ValueError,TypeError,ir.ResourceLimit)):
                    ir.typecheck(node,("a",))
        for raw in ('{"version":1,"version":2}','NaN','{"x":Infinity}'):
            with self.assertRaises(ValueError):ir.strict_load(raw)
        for g in ([[0,1],[0]],[[1]],[[False]],[[0,2],[0,0]]):
            with self.assertRaises(ValueError):ir.value("g",g,ir.DEFAULT)

    def test_checked_overflow_and_undefined(self):
        for node in (["add",["i",(1<<60)-1],["i",1]],["mul",["i",1<<59],["i",3]],
                     ["pow2",["i",60]]):
            with self.assertRaises(ir.ResourceLimit):ir.interpret(node,(),[])
        for node in (["div",["i",3],["i",0]],["get",["array"],["i",-1]],["bit",["i",-1],["i",0]]):
            with self.assertRaises(ValueError):ir.interpret(node,(),[])
        self.assertEqual(ir.interpret(["div",["i",-7],["i",3]],(),[])[0],-3)
        self.assertEqual(ir.interpret(["mod",["i",-7],["i",3]],(),[])[0],2)

    def test_independent_grammar_enumeration(self):
        # Independent recursive constructor for a small two-leaf grammar.
        leaves=[["lt",["v",0],["v",1]],["gt",["v",0],["v",1]]]
        def enumerate_trees(n):
            if n==3:return leaves
            if n<3:return []
            out=[["not",x] for x in enumerate_trees(n-1)]
            for a in range(1,n):
                for x,y in itertools.product(enumerate_trees(a),enumerate_trees(n-1-a)):
                    out.extend((["and",x,y],["or",x,y]))
            return out
        for n in range(3,12):
            expected={ir.canonical(x) for x in enumerate_trees(n)}
            observed={ir.canonical(search.unrank(n,k,leaves)) for k in range(search.cardinality(n,len(leaves)))}
            self.assertEqual(observed,expected)
            self.assertEqual(len(observed),search.cardinality(n,len(leaves)))
        self.assertGreater(max(abs(x[2][1]) for x in search.atoms(16) if x[2][0]=="i"),
                           max(abs(x[2][1]) for x in search.atoms(4) if x[2][0]=="i"))
        sizes=[ir.typecheck(search.genome("range",r)["predicate"],("i","i","i"))[1] for r in range(300)]
        self.assertEqual(sizes,sorted(sizes))

    def test_independent_domain_exhaustion(self):
        # Exhaustive small arrays and every interval on that domain.
        ps,pr=valid_program("sort"),valid_program("range")
        for n in range(4):
            for a in itertools.product((-1,0,1),repeat=n):
                self.assertEqual(ir.evaluate(ps,[list(a)])[0],sorted(a))
                for lo,hi in itertools.combinations_with_replacement((-1,0,1),2):
                    self.assertEqual(ir.evaluate(pr,[list(a),lo,hi])[0],sum(lo<=v<=hi for v in a))
        # Every undirected 3-vertex graph, all source/target pairs.
        pg=valid_program("graph")
        pairs=list(itertools.combinations(range(3),2))
        for mask in range(8):
            g=[[0]*3 for _ in range(3)]
            for k,(u,v) in enumerate(pairs):
                g[u][v]=g[v][u]=(mask>>k)&1
            for s,t in itertools.product(range(3),repeat=2):
                self.assertEqual(ir.evaluate(pg,[g,s,t])[0],verify.reference("graph",[g,s,t]))
        pk=valid_program("knapsack")
        for cap in range(7):
            c=[[1,2,3],[3,4,5],cap]
            expected=max(sum(c[1][i] for i in range(3) if mask>>i&1)
                for mask in range(8) if sum(c[0][i] for i in range(3) if mask>>i&1)<=cap)
            self.assertEqual(ir.evaluate(pk,c)[0],expected)

    def test_disjoint_partitions_and_wrong_candidates(self):
        for domain in search.DOMAINS:
            parts=verify.partitions(domain,12)
            all_cases=[ir.canonical(c) for cases in parts.values() for c in cases]
            self.assertEqual(len(all_cases),len(set(all_cases)))
            wrong=replay_program(domain,["v",0] if domain=="sort" else ["i",0])
            result=verify.evaluate(wrong,parts["discovery"],phase="discovery")
            self.assertEqual(result["state"],"refuted")
            for f in result["counterexamples"]:
                self.assertEqual(f["minimized_result"]["state"],"refuted")
        bad=replay_program("range",["fold",["i",4097],["i",0],["v",4]])
        self.assertEqual(verify.evaluate(bad,[[[],0,0]],phase="discovery")["state"],"unknown")

    def test_real_synthesis_frozen_choice_and_replay(self):
        # Range needs a composed two-bound predicate, not a one-sided atom.
        p=search.project("range",0)
        self.assertEqual(p["state"],"verified")
        self.assertTrue(any(r["operator"].startswith("crossover_") for r in p["rows"]))
        self.assertTrue(any(r["operator"].startswith("mutate_") for r in p["rows"]))
        self.assertEqual(len(p["rows"]),p["budget"])
        self.assertTrue(search.replay(p))
        self.assertTrue(all(r["state"]=="verified" for r in p["checks"].values()))
        self.assertGreater(p["diversity"],1)
        bad=copy.deepcopy(p);bad["selected"]=bad["rows"][0]["id"]
        if bad["selected"]==p["selected"]:bad["freeze"]="0"*64
        self.assertFalse(search.replay(bad))
        bad=copy.deepcopy(p);bad["rows"][0]["discovery"]["passed"]+=1
        self.assertFalse(search.replay(bad))

    def test_lowering_rejects_unsupported_and_hidden_data(self):
        p=valid_program("range")
        for lang in backend.BACKENDS:
            source=lower.lower(p,lang)
            self.assertIn("fold",source)
            self.assertEqual(source,lower.lower(p,lang))
            with self.assertRaises(ValueError):
                lower.lower(replay_program("range",["v",3]),lang)
            with self.assertRaises(ValueError):
                lower.lower(replay_program("range",["lookup",["map"],["i",0],["i",0]]),lang)
        # Syntax-check source without executing it on the host.
        import ast
        ast.parse(lower.lower(p,"python"))
        self.assertEqual(lower.encode_inputs("range",[[[-1,0],-2,1]]),"1\n2 -1 0 -2 1\n")

    def test_backend_observation_falsification(self):
        p=valid_program("range");inputs=[[[0,1],0,1]]
        exact=[2]
        raw=backend.observation(p,inputs,"python",exact)
        obs={**raw,"image_id":P,"compiler":"fixture only","flags":["-I","-B"],"wall_ns":10,
             "limits":{"cpus":1,"memory_mib":512,"pids":64,"timeout_seconds":30},
             "scope":"compile and execution in isolated local container; wall includes Docker startup"}
        self.assertTrue(backend.verify_observation(p,inputs,obs))
        for field,bad in (("outputs",[True]),("outputs",[{"result":2,"wall_ns":1}]),
                          ("source_sha256","0"*64),("all_passed",False),("wall_ns",True),
                          ("image_id","python:latest"),("limits",{**obs["limits"],"cpus":True})):
            with self.subTest(field=field,bad=bad):
                self.assertFalse(backend.verify_observation(p,inputs,{**obs,field:bad}))

    def test_absent_toolchain_and_no_native_fallback(self):
        p=valid_program("range")
        with self.assertRaises(ValueError):backend.Backend("gcc:latest")
        runner=backend.Backend(P)
        with patch.object(runner,"pin",side_effect=SandboxUnavailable("fixture")):
            with patch.object(runner,"_invoke") as invoke:
                with self.assertRaises(SandboxUnavailable):runner.run(p,[[[1],0,1]],"cpp")
                invoke.assert_not_called()
        with patch.object(runner,"pin"),patch.object(runner,"_invoke",side_effect=CodeRejected("missing")):
            with self.assertRaises(SandboxUnavailable):runner.run(p,[[[1],0,1]],"cpp")
        with patch.object(runner,"pin"),patch.object(runner,"_invoke",side_effect=[b"fixture compiler\n",CodeRejected("compile")]):
            with self.assertRaises(CodeRejected):runner.run(p,[[[1],0,1]],"cpp")


class FixtureBackend:
    """Test double for store/recovery semantics; NOT real Docker evidence."""
    def __init__(self,image):self.image=image
    def run(self,program,inputs,lang):
        raw=backend.observation(program,inputs,lang,[verify.reference(program["domain"],c) for c in inputs])
        return {**raw,"image_id":self.image,"compiler":"unit test fixture",
                "flags":["-I","-B"] if lang=="python" else list(lower.FLAGS),"wall_ns":1,
                "limits":{"cpus":1,"memory_mib":512,"pids":64,"timeout_seconds":30},
                "scope":"compile and execution in isolated local container; wall includes Docker startup"}


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def engine(self,name="home",**kw):
        cfg=Config(home=self.root/name,open_ended=True,program_synthesis=True,enable_coding=False,
                   max_experiments=kw.pop("max_experiments",None),daily_experiment_limit=5000,**kw)
        return Autogenesis(cfg)
    def first_n(self,e):
        for _ in range(20):
            w=e.frontier.claim()
            self.assertIsNotNone(w)
            if w.candidate.space.name in N_SPACES:return w
            cp,done=advance(w);e.frontier.complete(w,cp,done)
        self.fail("no N admission")
    def finish(self,e,w):
        cp,done=advance(w);self.assertEqual(e.frontier.complete(w,cp,done),"verified")
        return journal.get(e.store,w.node_id)

    def test_opt_in_profile_and_shared_quota(self):
        with self.assertRaises(ValueError):Config(home=self.root,program_synthesis=True)
        e=self.engine(max_experiments=1)
        try:
            e.frontier.step(supervised=False)
            self.assertEqual(e.store.budget_count(),1)
            self.assertIsNone(e.frontier.claim())
            self.assertEqual(journal.page(e.store)["rows"],[])
        finally:e.close()
        p=Portfolio("only_knapsack",(Rule("knapsack",1,1),),False,"fair_v1")
        e=self.engine("profile",portfolio=p)
        try:
            w=self.first_n(e);self.assertEqual(w.candidate.space.name,"n_knapsack")
            self.finish(e,w)
            self.assertEqual(e.store.budget_family_counts(),{"knapsack":1})
            self.assertIsNone(e.frontier.claim())
        finally:e.close()

    def test_plan_recovery_and_policy_sealing(self):
        e=self.engine()
        w=self.first_n(e)
        seq,plan=journal._one(e.store,journal.PLAN,w.node_id)
        self.assertEqual(plan["policy"],"adaptive_v1")
        e.close()
        e=self.engine(synthesis_policy="enumerative_v1")
        try:
            self.assertEqual(journal._one(e.store,journal.PLAN,w.node_id),(seq,plan))
            for _ in range(20):
                if e.store.db.execute("SELECT state FROM m_nodes WHERE id=?",(w.node_id,)).fetchone()[0]=="verified":break
                e.frontier.step(supervised=False)
            record=journal.get(e.store,w.node_id)
            self.assertEqual(record["project"]["policy"],"adaptive_v1")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_atomic_completion_and_no_detached_evidence(self):
        e=self.engine()
        try:
            w=self.first_n(e);cp,done=advance(w)
            original=journal.record
            def fail(store,work):
                original(store,work);raise RuntimeError("injected post-evidence crash")
            with patch.object(journal,"record",side_effect=fail):
                with self.assertRaises(RuntimeError):e.frontier.complete(w,cp,done)
            self.assertFalse(journal._events(e.store,journal.RECORD,w.node_id))
            self.assertEqual(e.store.db.execute("SELECT state FROM m_nodes WHERE id=?",(w.node_id,)).fetchone()[0],"leased")
            self.finish(e,w)
            self.assertEqual(e.frontier.complete(w,cp,done),"duplicate")
            self.assertTrue(e.store.audit()[0],e.store.audit())
            # Direct N audit must reject missing evidence even apart from the
            # inherited hash-chain checker.
            e.store.db.execute("DELETE FROM events WHERE type=?",(journal.RECORD,))
            self.assertFalse(journal.audit(e.store)[0])
            e.store.db.rollback()
        finally:e.close()

    def test_artifact_fixture_tamper_and_recovery(self):
        e=self.engine()
        try:
            w=self.first_n(e);r=self.finish(e,w)
            self.assertEqual(r["project"]["state"],"verified")
            fake={"python":FixtureBackend(P),"cpp":FixtureBackend(C)}
            root=e.cfg.artifacts_dir
            a=artifacts.export(e.store,root,w.node_id,P,C,adapters=fake,min_free_bytes=1)
            self.assertTrue(a["exported"])
            b=artifacts.export(e.store,root,w.node_id,P,C,adapters=fake,min_free_bytes=1)
            self.assertEqual(a["address"],b["address"])
            self.assertTrue(e.store.audit()[0],e.store.audit())
            path=Path(a["path"])/"candidate.cpp"
            original=path.read_bytes();path.write_bytes(original+b"// tamper")
            with self.assertRaises(ValueError):artifacts.artifact(e.store,root,a["address"])
            path.write_bytes(original)
            self.assertEqual(artifacts.artifact(e.store,root,a["address"])["node"],w.node_id)
            result=artifacts.replay_artifact(e.store,root,a["address"],999,adapters=fake)
            self.assertEqual(result["state"],"verified")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()
        snap=archive_habitat(self.root/"home",self.root/"snapshot")
        self.assertTrue(verify_snapshot(snap)[0])
        restore_snapshot(snap,self.root/"restored")
        e=self.engine("restored")
        try:
            self.assertTrue(e.store.audit()[0])
            artifacts.verify_exports(e.store,e.cfg.artifacts_dir)
        finally:e.close()


if __name__=="__main__":unittest.main()
