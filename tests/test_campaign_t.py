"""Adversarial T contracts; no synthetic success claims about CI or hardware."""
import copy
from pathlib import Path
import tempfile
import unittest
from autogenesis import transfer as t, unified as u, synthesis_search as ss
from autogenesis import lab_evolution_dsl as d, math_search as ms, math_proof as mp
from autogenesis import distributed_protocol as p
from autogenesis.cli import parse
from autogenesis.config import Config
from autogenesis.engine import Autogenesis

class UnifiedTests(unittest.TestCase):
    def test_profiles_default_and_authority(self):
        default=parse(["run"])
        self.assertFalse(default.open_ended)
        cpu=parse(["run","--research-profile","cpu-offline"])
        self.assertTrue(cpu.integrated_research and cpu.program_synthesis and cpu.no_coding)
        self.assertFalse(cpu.allow_cuda)
        self.assertEqual(cpu.backend_policy,"cpu")
        self.assertEqual(parse(["run","--research-profile","distributed"]).distributed_workers,2)
        for flags in (["--research-profile","cuda-qualified"],["--research-profile","cpu-offline","--allow-cuda"],
                      ["--research-profile","fixed-v2","--open-ended"],
                      ["--research-profile","proof","--research-network"]):
            with self.assertRaises(SystemExit):parse(["run",*flags])

    def test_reserved_fair_lanes(self):
        self.assertEqual([u.lane("hybrid_v1",i) for i in range(4)],["fair","fair","fair","heuristic"])
        self.assertEqual(sum(u.lane("heuristic_v1",i)=="fair" for i in range(100)),25)
        self.assertEqual(sum(u.lane("evolutionary_v1",i)=="fair" for i in range(100)),50)
        self.assertEqual(sum(u.lane("fair_v1",i)=="fair" for i in range(100)),100)
        with self.assertRaises(ValueError):u.lane("unknown",0)

    def test_disk_reserve(self):
        with tempfile.TemporaryDirectory() as root:
            e=Autogenesis(Config(home=Path(root),open_ended=True,enable_coding=False,min_free_bytes=2**50))
            try:self.assertIsNone(e.frontier.claim())
            finally:e.close()

    def test_mixed_version_worker(self):
        req=p.request("test-worker");req["release"]="2.7.0"
        with self.assertRaises(ValueError):p.validate_request(req,"test-worker")

class TransferTests(unittest.TestCase):
    def test_finite_certificate_and_counterexample(self):
        for domain,scores,state in (("range",[0,0,0],"finite_verified"),("range",[0,1,0],"refuted"),
                                  ("knapsack",[0,1,2],"finite_verified"),("knapsack",[0,-1,0],"refuted")):
            s=t.statement(domain,scores);r=ms.research(s,limit=3)
            self.assertEqual(r["state"],state)
            self.assertTrue(ms.verify_record(r,expected_statement=s,expected_limit=3))
            if r["certificate"]:self.assertTrue(mp.check(s,r["certificate"]))

    def test_source_freeze_and_oracle_tampering(self):
        pr=ss.project("sort",0);row=ss.selected_row(pr)
        self.assertEqual(pr["state"],"verified")
        source={"seq":1,"node":1,"sha256":"a"*64,"domain":"sort","rank":0,
                "selected":row["id"],"freeze":pr["freeze"]}
        plan=t.proposal(source,row["program"],3)
        case=t.fixtures(plan,0,"hidden")[0]
        observation=t.execute(plan,case)
        self.assertTrue(t.check(plan,case,observation))
        mutated=copy.deepcopy(observation);mutated["output"]["scores"][0]+=1
        mutated["trace"][-1]["sha256"]=d.digest(mutated["output"])
        self.assertFalse(t.check(plan,case,mutated))
        mutated=copy.deepcopy(plan);mutated["data"]["source"]["selected"]="0"*64
        with self.assertRaises(ValueError):t.normalize(mutated)
        self.assertNotEqual(t.fixtures(plan,0,"discovery"),t.fixtures(plan,0,"hidden"))
        self.assertNotEqual(t.fixtures(plan,0,"hidden"),t.fixtures(plan,1,"hidden"))
        with tempfile.TemporaryDirectory() as root:
            e=Autogenesis(Config(home=Path(root),enable_coding=False))
            try:
                from autogenesis import lab_evolution as q
                with self.assertRaises(ValueError):q.submit(e.store,plan)
            finally:e.close()

if __name__=="__main__":unittest.main()
