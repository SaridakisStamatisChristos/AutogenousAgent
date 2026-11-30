"""Campaign M independent finite reference, recovery and authority tests."""
import itertools
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.frontier import Frontier, inspect_frontier, inspect_evidence
from autogenesis.frontier_spaces import (
    SPACES, SearchSpace, CandidateIdentity, WorkSlice, Checkpoint, FUEL, advance, check,
)
from autogenesis.frontier_worker import execute_bounded
from autogenesis.hardware import inspect
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.operations import restore_snapshot
from autogenesis.portfolio import Portfolio, Rule, set_pause


def noncooperative(connection, work):
    while True:
        pass


def run_steps(engine, n):
    for _ in range(n):
        if engine.frontier.step(supervised=False) is None:
            raise AssertionError("unexpected work starvation")


def trace(store):
    return [json.loads(row[0]) for row in store.db.execute(
        "SELECT data_json FROM events WHERE type IN ('frontier_dispatch_v1','frontier_evidence_v1') ORDER BY seq")]


class FrontierSpacesTests(unittest.TestCase):
    def test_independent_small_expression_enumeration(self):
        expected=[]
        for n in range(5):
            for ops in itertools.product((0,1),repeat=n):
                value=3
                for op in ops:
                    value=value*2 if op else value+1
                expected.append((n,value))
        for rank,(n,value) in enumerate(expected):
            c=SearchSpace("expression").candidate(rank)
            w=WorkSlice(1,c,Checkpoint.initial(c),1,"fair")
            cp,done=advance(w)
            self.assertEqual((c.length,cp.value,done),(n,value,True))
            self.assertTrue(check(w,cp,done))
            self.assertEqual(CandidateIdentity.decode(c.encoded),c)

    def test_independent_small_exhaustive_reference(self):
        for rank in range(100):
            n=rank+2
            for name in ("graph","recurrence","algorithm"):
                c=SearchSpace(name).candidate(rank)
                cp=Checkpoint.initial(c)
                done=False
                while not done:
                    w=WorkSlice(1,c,cp,1,"fair")
                    cp,done=advance(w)
                    self.assertTrue(check(w,cp,done))
                if name=="graph":
                    expected=sum(len([v for v in range(n) if abs(v-u)==1]) for u in range(n))
                elif name=="recurrence":
                    expected=sum(3*7**i for i in range(n))%97
                else:
                    expected=len([x for x in range(1,2*n,2) if x<n])
                self.assertEqual(cp.value,expected)

    def test_larger_candidates_no_old_validator_relaxation(self):
        for name,rank in (("graph",60),("recurrence",600),("algorithm",700),("expression",65535)):
            c=SearchSpace(name).candidate(rank)
            cp=Checkpoint.initial(c)
            done=False
            while not done:
                w=WorkSlice(1,c,cp,1,"fair")
                cp,done=advance(w)
                self.assertTrue(check(w,cp,done))

    def test_bad_encoding_and_fuel(self):
        c=SearchSpace("graph").candidate(0)
        for raw in (c.encoded+" ","{}",c.encoded.replace('"rank":0','"rank":true'),"[]" ):
            with self.assertRaises((ValueError,TypeError)):
                CandidateIdentity.decode(raw)
        with self.assertRaises(ValueError):
            SearchSpace("graph",version=True)
        with self.assertRaises(ValueError):
            advance(WorkSlice(1,c,Checkpoint.initial(c),1,"fair",0))

    def test_worker_supervision(self):
        c=SearchSpace("loop").candidate(0)
        w=WorkSlice(1,c,Checkpoint.initial(c),1,"fair")
        self.assertEqual(execute_bounded(w,timeout=.2,worker=noncooperative),"timeout")
        cp,done=execute_bounded(w)
        self.assertEqual(cp.position,FUEL)
        self.assertFalse(done)

    def test_cpu_only_observation(self):
        with patch("autogenesis.hardware.shutil.which",return_value=None):
            data=inspect(Path("."))
        self.assertEqual(data["backend"],"cpu")
        self.assertEqual(data["cuda_execution"],"unauthorized")
        self.assertEqual(data["docker_readiness"],"unavailable")


class FrontierPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def engine(self,name="home",**kw):
        cfg=Config(home=self.root/name,open_ended=True,enable_coding=False,
                   max_experiments=kw.pop("max_experiments",None),
                   daily_experiment_limit=kw.pop("daily_experiment_limit",5000),**kw)
        return Autogenesis(cfg)

    def test_opt_in_and_shared_limits(self):
        with self.assertRaises(ValueError):
            Config(home=self.root,open_ended=1)
        e=self.engine(max_experiments=3)
        try:
            for _ in range(20):
                if e.frontier.step(supervised=False) is None:
                    break
            self.assertEqual(e.store.budget_count(),3)
            self.assertEqual(e.store.count(),0)
            self.assertEqual(e.store.budget_today_count(),3)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()
        old=Autogenesis(Config(home=self.root/"home",enable_coding=False,max_experiments=3))
        try:
            self.assertIsNone(old.frontier)
            self.assertIn("lifetime",old.cycle().activity)
            self.assertEqual(old.store.count(),0)
        finally:old.close()

    def test_old_default_does_not_initialize_frontier(self):
        e=Autogenesis(Config(home=self.root/"legacy",enable_coding=False))
        try:
            self.assertFalse(inspect_frontier(e.store)["initialized"])
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_profile_and_pause(self):
        p=Portfolio("only_graph",(Rule("graph_invariants",1,2),),False,"fair_v1")
        e=self.engine(portfolio=p)
        try:
            run_steps(e,2)
            self.assertEqual(e.store.budget_family_counts(),{"graph_invariants":2})
            self.assertIsNone(e.frontier.step(supervised=False))
            set_pause(e.cfg.home,True)
            self.assertIn("pause:",e.cycle().activity)
            set_pause(e.cfg.home,False)
            self.assertIsNone(e.frontier.claim())
        finally:e.close()

    def test_daily_budget(self):
        e=self.engine(daily_experiment_limit=1)
        try:
            run_steps(e,1)
            self.assertIsNone(e.frontier.claim())
            self.assertIn("UTC daily",e.frontier.blocked_reason())
        finally:e.close()

    def test_fair_service_despite_continuous_admissions_and_loop(self):
        e=self.engine()
        try:
            e.frontier.loop_control=True
            run_steps(e,500)
            loop=e.store.db.execute("SELECT * FROM m_nodes WHERE space='loop'").fetchone()
            self.assertGreater(loop["cost"],FUEL)
            self.assertNotEqual(loop["state"],"verified")
            self.assertTrue(e.store.audit()[0],e.store.audit())
            rows=e.frontier.status(limit=10)
            self.assertEqual(len(rows["rows"]),10)
            self.assertEqual({r["lane"] for r in rows["lanes"]},{"fair","heuristic"})
            self.assertEqual({r["space"] for r in rows["coverage"]},set(SPACES)|{"loop"})
            self.assertGreater(max(r["max_rank"] for r in rows["coverage"]),16)
        finally:e.close()

    def test_restart_equivalence(self):
        a=self.engine("a")
        try:
            a.frontier.loop_control=True
            run_steps(a,100)
            expected=trace(a.store)
        finally:a.close()
        for n in (17,23,60):
            b=self.engine("b")
            try:
                b.frontier.loop_control=True
                run_steps(b,n)
            finally:b.close()
        b=self.engine("b")
        try:
            self.assertEqual(trace(b.store),expected)
            self.assertTrue(b.store.audit()[0],b.store.audit())
        finally:b.close()

    def test_leases_stale_and_duplicate(self):
        e=self.engine()
        try:
            now=[1000.]
            f=Frontier(e.store,e.cfg,clock=lambda:now[0])
            first=f.claim()
            cp,done=advance(first)
            now[0]+=31
            self.assertEqual(f.recover(),1)
            second=f.claim()
            self.assertGreater(second.fence,first.fence)
            with self.assertRaises(RuntimeError):
                f.complete(first,cp,done)
            cp,done=advance(second)
            self.assertEqual(f.complete(second,cp,done),"verified")
            self.assertEqual(f.complete(second,cp,done),"duplicate")
            with self.assertRaises(RuntimeError):
                f.complete(second,replace(cp,value=cp.value+1),done)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_wrong_checkpoint_refuted_not_timeout(self):
        e=self.engine()
        try:
            w=e.frontier.claim()
            cp,done=advance(w)
            self.assertEqual(e.frontier.complete(w,replace(cp,value=cp.value+1),done),"refuted")
            w=e.frontier.claim()
            self.assertEqual(e.frontier.complete(w,failure="timeout"),"timeout")
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_capability_and_resource_retry_without_new_admission(self):
        e=self.engine(max_experiments=1)
        try:
            w=e.frontier.claim()
            for reason in ("capability-unavailable","resource-limited"):
                self.assertEqual(e.frontier.complete(w,failure=reason),reason)
                again=e.frontier.claim()
                self.assertEqual(again.node_id,w.node_id)
                self.assertGreater(again.fence,w.fence)
                self.assertEqual(again.checkpoint,w.checkpoint)
                w=again
            cp,done=advance(w)
            self.assertEqual(e.frontier.complete(w,cp,done),"verified")
            self.assertEqual(e.store.budget_count(),1)
            evidence=inspect_evidence(e.store,limit=2)
            self.assertEqual(len(evidence["rows"]),2)
            self.assertEqual(len(inspect_evidence(e.store,after=evidence["next_after"])["rows"]),1)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_worker_secret_environment_not_forwarded(self):
        c=SearchSpace("graph").candidate(0)
        w=WorkSlice(1,c,Checkpoint.initial(c),1,"fair")
        from autogenesis import frontier_worker as fw
        from subprocess import CompletedProcess
        import os
        with patch.dict(os.environ,{"GEMINI_API_KEY":"test-secret"}):
            with patch.object(fw.subprocess,"run",return_value=CompletedProcess([],0,b'{"failure":"unknown"}')) as run:
                self.assertEqual(execute_bounded(w),"unknown")
                self.assertNotIn("GEMINI_API_KEY",run.call_args.kwargs["env"])
                self.assertIn("-I",run.call_args.args[0])

    def test_low_disk_memory_and_hot_cap(self):
        e=self.engine(max_pending_tasks=2)
        try:
            with patch.object(e.frontier,"_disk_ok",return_value=False):
                self.assertIsNone(e.frontier.claim())
            with patch.object(e.frontier,"_memory_ok",return_value=False):
                self.assertIsNone(e.frontier.claim())
            a=e.frontier.claim()
            b=e.frontier.claim()
            self.assertIsNotNone(b)
            self.assertIsNone(e.frontier.claim())
            for w in (a,b):
                cp,done=advance(w);e.frontier.complete(w,cp,done)
            self.assertTrue(e.store.audit()[0])
        finally:e.close()

    def test_seal_tampering(self):
        e=self.engine()
        try:
            run_steps(e,3)
            e.store.db.execute("UPDATE m_nodes SET checkpoint='{}' WHERE id=1")
            e.store.db.commit()
            self.assertFalse(e.store.audit()[0])
        finally:e.close()

    def test_archive_restore_and_evidence(self):
        e=self.engine()
        try:
            run_steps(e,20)
            before=trace(e.store)
        finally:e.close()
        snapshot=archive_habitat(self.root/"home",self.root/"snapshot")
        self.assertTrue(verify_snapshot(snapshot)[0])
        restore_snapshot(snapshot,self.root/"restored")
        e=self.engine("restored")
        try:
            self.assertEqual(trace(e.store),before)
            run_steps(e,10)
            self.assertTrue(e.store.audit()[0],e.store.audit())
        finally:e.close()

    def test_actual_controller(self):
        e=self.engine()
        try:
            self.assertEqual(e.cycle().activity,"frontier slice: verified")
            self.assertEqual(e.store.budget_count(),1)
        finally:e.close()


if __name__=="__main__":
    unittest.main()
