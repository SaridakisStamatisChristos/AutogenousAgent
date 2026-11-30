"""Q falsification: closed typed DAGs, independent observations and authority."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from autogenesis import lab_evolution_dsl as d,lab_evolution_ops as ops
from autogenesis import lab_evolution_verify as v,lab_evolution as q,lab_evolution_worker as w
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.habitat import archive_habitat,verify_snapshot,exclusive_habitat
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio,Rule,set_pause

def config(home,**kw):
    return Config(home=home,open_ended=True,laboratory_evolution=kw.pop("laboratory_evolution",True),
        enable_coding=False,max_experiments=kw.pop("max_experiments",None),
        interval_seconds=0,daily_experiment_limit=100,**kw)

def approved(store,domain="graph_optimization",runs=2,**kw):
    key=q.submit(store,d.proposal(domain,**kw))
    if q.review(store,key)["state"]!="reviewed":raise AssertionError("review failed")
    q.approve(store,key,runs)
    return key

class TypedDAG(unittest.TestCase):
    def test_closed_types_and_canonical_topology(self):
        for domain in d.DOMAINS:
            p=d.proposal(domain);normalized=d.normalize(p)
            other=copy.deepcopy(p);other["nodes"].reverse()
            self.assertEqual(normalized,d.normalize(other))
            self.assertEqual(d.compile_plan(p,[d.CAPABILITY])[1],[])
            self.assertTrue(d.discover(domain))
            for found in d.discover(domain):self.assertEqual(d.compile_plan(found,[d.CAPABILITY])[1],[])
        self.assertEqual(len(d.discover("graph_optimization")),2)

    def test_invalid_graph_contracts(self):
        p=d.proposal("graph_optimization")
        for bad in ({**p,"shell":"echo"}, {**p,"version":True},{**p,"oracle":"graph_adjacency_v1"},
                    {**p,"data":{**p["data"],"external":True}},
                    {**p,"budget":{**p["budget"],"per_partition":0}},
                    {**p,"termination":{"cases":100000,"timeout_seconds":30}},
                    {**p,"capabilities":["gpu_all"]}):
            with self.assertRaises((ValueError,TypeError)):d.normalize(bad)
        mutations=(
            lambda x:x["nodes"][0].update(inputs=["result"]),
            lambda x:x["nodes"][0].update(inputs=["missing"]),
            lambda x:x["nodes"][0].update(op="../../bin/sh"),
            lambda x:x["nodes"][0].update(version=2),
            lambda x:x["nodes"][0].update(shell="bad"),
            lambda x:x["nodes"][1].update(id="adj"),
            lambda x:x["nodes"][-1]["ports"][0].__setitem__(1,"seconds"),
            lambda x:x["nodes"][-1]["inputs"].__setitem__(0,"weights"),
            lambda x:x["nodes"].append(d.node("dead","graph_weights_v1",["input"])),
        )
        for mutation in mutations:
            bad=copy.deepcopy(p);mutation(bad)
            with self.assertRaises(ValueError):d.normalize(bad)

    def test_unknown_operator_and_missing_capability_are_inert(self):
        p=d.proposal("graph_optimization");p["nodes"][-1]["op"]="unreviewed_solver_v1"
        p["budget"]["per_partition"]=d.estimate(p["domain"],p["nodes"],p["termination"]["cases"])
        with patch.object(ops,"execute",side_effect=AssertionError("inert plan executed")):
            self.assertEqual(v.review(p,[d.CAPABILITY])["state"],"missing")
            self.assertEqual(v.review(d.proposal("graph_optimization"),[])["state"],"missing")
        over=d.proposal("algorithm_benchmark",cases=4)
        self.assertEqual(v.review(over,[d.CAPABILITY])["state"],"rejected")

    def test_greedy_counterexample_minimized(self):
        p=d.proposal("graph_optimization",scale=8,variant=1)
        report=v.review(p,[d.CAPABILITY])
        self.assertEqual(report["state"],"rejected")
        witness=report["witness"];self.assertLessEqual(witness["attempts"],16)
        self.assertFalse(v.check(p,witness["case"],witness["observed"]))
        self.assertLessEqual(witness["case"]["n"],8)

    def test_mutated_oracle_is_falsified(self):
        with patch.object(v,"check",return_value=True):
            self.assertEqual(v.review(d.proposal("graph_optimization"),[d.CAPABILITY])["reason"],
                             "oracle accepted tampered output")

    def test_real_workers_and_disjoint_actual_cases(self):
        for domain in d.DOMAINS:
            p=d.proposal(domain,scale=3)
            for run in (0,1):
                a=d.fixtures(p,run,"discovery");b=d.fixtures(p,run,"hidden")
                self.assertFalse({d.digest(x) for x in a}&{d.digest(x) for x in b})
            c=a[0];r=w.execute(p,c)
            self.assertEqual(r["state"],"observed",r)
            self.assertTrue(v.check(p,c,r["observation"]),domain)
            changed=copy.deepcopy(r["observation"]);changed["trace"][0]["sha256"]="0"*64
            self.assertFalse(v.check(p,c,changed))
            changed=copy.deepcopy(r["observation"]);changed["output"]=None;changed["trace"][-1]["sha256"]=d.digest(None)
            self.assertFalse(v.check(p,c,changed))

    def test_strict_data_and_json_bounds(self):
        for bad in ({"n":True,"edges":[],"weights":[1]},{"n":2,"edges":[[0,1],[0,1]],"weights":[1,1]},
                    {"n":1,"edges":[],"weights":[True]},{"n":1,"edges":[],"weights":[1],"path":"/tmp"}):
            with self.assertRaises(ValueError):d.validate_case("graph_optimization",bad)
        with self.assertRaises(ValueError):d.validate_case("simulation_statistics",{"seed":0,"steps":133})
        for raw in ('{"x":1,"x":2}','NaN','{"a":Infinity}'):
            with self.assertRaises(ValueError):d.load(raw)

class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def engine(self,name="home",**kw):return Autogenesis(config(self.root/name,**kw))
    def test_opt_in_and_operator_control(self):
        with self.assertRaises(ValueError):Config(home=self.root,laboratory_evolution=True)
        e=self.engine(laboratory_evolution=False)
        try:
            self.assertIsNone(q.step(e));self.assertFalse(q.catalog(e.store)["rows"])
        finally:e.close()
        e=self.engine()
        try:
            self.assertTrue(e.cycle().activity.startswith("laboratory proposal:"))
            item=q.catalog(e.store)["rows"][0]
            key=item["digest"];self.assertEqual(item["origin"],"procedural")
            self.assertEqual(item["phase"],"submitted")
            self.assertEqual(e.store.budget_count(),0)
            self.assertTrue(e.cycle().activity.startswith("laboratory review:"))
            self.assertEqual(q.lookup(e.store,key)["phase"],"reviewed")
            self.assertIsNone(q.claim(e))
            with self.assertRaises(ValueError):q.operator_action(e.store,key,"activate")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_revoke_and_modified_plan_not_authorized(self):
        e=self.engine()
        try:
            key=approved(e.store)
            other=q.submit(e.store,d.proposal("graph_optimization",parent=key,scale=5))
            self.assertNotEqual(other,key)
            with self.assertRaises(ValueError):q.approve(e.store,other,2)
            self.assertEqual(q.operator_action(e.store,key,"revoke"),"revoked")
            self.assertIsNone(q.claim(e))
            self.assertEqual(e.store.budget_count(),0)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_changed_environment_blocks_dispatch_and_activation(self):
        e=self.engine()
        try:
            key=approved(e.store)
            different=copy.deepcopy(w.environment());different["python"]="different-version"
            with patch.object(w,"environment",return_value=different):
                self.assertIsNone(q.claim(e))
            self.assertEqual(q.step(e),"laboratory run: verified")
            self.assertEqual(q.lookup(e.store,key)["phase"],"canary_pending")
            with patch.object(w,"environment",return_value=different):
                with self.assertRaises(ValueError):q.operator_action(e.store,key,"activate")
            self.assertIsNone(q.claim(e))
            q.operator_action(e.store,key,"activate")
            self.assertEqual(q.step(e),"laboratory run: verified")
            self.assertEqual(q.lookup(e.store,key)["phase"],"exhausted")
            q.operator_action(e.store,key,"disable");q.operator_action(e.store,key,"retire")
            self.assertEqual(q.replay(e.store,key,1)["phase"],"retired")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_environment_change_during_dispatch_and_commit(self):
        for boundary in ("worker","commit"):
            e=self.engine(boundary)
            try:
                key=approved(e.store);it,dispatch=q.claim(e)
                different=copy.deepcopy(w.environment());different["python"]="changed-after-dispatch"
                if boundary=="worker":
                    with patch.object(w,"environment",return_value=different):
                        result=q.run_result(it,dispatch)
                    self.assertTrue(all(x["worker"]["reason"]=="environment-changed"
                                        for part in result["partitions"] for x in part["rows"]))
                    self.assertEqual(q.complete(e.store,it,dispatch,result),"unknown")
                else:
                    result=q.run_result(it,dispatch)
                    self.assertEqual(result["state"],"verified")
                    with patch.object(w,"environment",return_value=different):
                        self.assertEqual(q.complete(e.store,it,dispatch,result),"unknown")
                self.assertEqual(q.lookup(e.store,key)["phase"],"quarantined")
                with self.assertRaises(ValueError):q.operator_action(e.store,key,"activate")
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_failed_canary_quarantines_and_cancels_dependents(self):
        e=self.engine()
        try:
            key=approved(e.store)
            def corrupted(p,c,*,expected_environment):
                o=ops.execute(p,c);o["output"]={"value":-1,"mask":0};o["trace"][-1]["sha256"]=d.digest(o["output"])
                return {"state":"observed","reason":"","observation":o,"wall_ns":1,"environment_sha256":expected_environment}
            with patch.object(w,"execute",side_effect=corrupted):
                self.assertEqual(q.step(e),"laboratory run: refuted")
            item=q.lookup(e.store,key);self.assertEqual(item["phase"],"quarantined")
            self.assertEqual(len(item["runs"]),1);self.assertIsNone(q.claim(e))
            with self.assertRaises(ValueError):q.operator_action(e.store,key,"activate")
            self.assertEqual(q.count(e.store),1)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_worker_timeout_is_not_verification(self):
        e=self.engine()
        try:
            key=approved(e.store,"simulation_statistics")
            with patch.object(w,"execute",return_value={"state":"unknown","reason":"worker-timeout","observation":None,"wall_ns":1,"environment_sha256":None}):
                self.assertEqual(q.step(e),"laboratory run: unknown")
            self.assertEqual(q.lookup(e.store,key)["phase"],"quarantined")
            self.assertIsNone(q.claim(e));self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_quota_and_pause_shared_with_k_and_frontier(self):
        profile=Portfolio("q_only",(Rule("composed_lab",1,1),Rule("modular_permutation",1,1)),False,"fair_v1")
        e=self.engine(portfolio=profile,max_experiments=1)
        try:
            key=approved(e.store);set_pause(e.cfg.home,True)
            self.assertIsNone(q.claim(e));set_pause(e.cfg.home,False)
            self.assertEqual(q.step(e),"laboratory run: verified")
            q.operator_action(e.store,key,"activate")
            self.assertEqual(e.store.budget_count(),1)
            self.assertEqual(e.store.budget_today_count(),1)
            self.assertEqual(e.store.budget_family_counts(),{"composed_lab":1})
            self.assertIsNone(q.claim(e));self.assertIsNone(e.frontier.claim())
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_stale_results_hidden_poison_and_atomic_activation(self):
        e=self.engine()
        try:
            key=approved(e.store);it,dispatch=q.claim(e)
            result=q.run_result(it,dispatch)
            bad=copy.deepcopy(result);bad["partitions"][1]["rows"][0]=bad["partitions"][0]["rows"][0]
            with self.assertRaises(ValueError):q.complete(e.store,it,dispatch,bad)
            bad=copy.deepcopy(result);bad["partitions"][1]["rows"][0]["worker"]["observation"]["trace"][0]["sha256"]="f"*64
            with self.assertRaises(ValueError):q.complete(e.store,it,dispatch,bad)
            self.assertEqual(q.complete(e.store,it,dispatch,result),"verified")
            with self.assertRaises(ValueError):q.complete(e.store,it,dispatch,result)
            with self.assertRaises(RuntimeError):
                with e.store.atomic():
                    q.operator_action(e.store,key,"activate");raise RuntimeError("abort")
            self.assertEqual(q.lookup(e.store,key)["phase"],"canary_pending")
            q.operator_action(e.store,key,"activate")
            self.assertEqual(q.lookup(e.store,key)["phase"],"active")
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_pending_recovery_and_exclusive_owner(self):
        e=self.engine()
        try:
            key=approved(e.store);_,dispatch=q.claim(e)
            with self.assertRaises(RuntimeError):
                with exclusive_habitat(e.cfg.home):pass
        finally:e.close()
        e=self.engine()
        try:
            self.assertEqual(q.lookup(e.store,key)["phase"],"quarantined")
            self.assertEqual(q.count(e.store),1);self.assertIsNone(q.claim(e))
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_restore_retired_proofs_and_registry_immutability(self):
        e=self.engine()
        try:
            key=approved(e.store,"symbolic_proof",scale=2)
            self.assertEqual(q.step(e),"laboratory run: verified")
            q.operator_action(e.store,key,"activate")
            self.assertEqual(q.step(e),"laboratory run: verified")
            q.operator_action(e.store,key,"disable");q.operator_action(e.store,key,"retire")
            expected=q.replay(e.store,key,1)
            self.assertTrue(e.store.audit()[0],e.store.audit())
            self.assertEqual(q.catalog(e.store)["active_registry"],[])
        finally:e.close()
        snap=archive_habitat(self.root/"home",self.root/"snapshot")
        self.assertTrue(verify_snapshot(snap)[0])
        restore_snapshot(snap,self.root/"restored")
        e=self.engine("restored")
        try:
            self.assertEqual(q.replay(e.store,key,1),expected)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

if __name__=="__main__":unittest.main()
