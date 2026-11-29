import json
import tempfile
import unittest
from pathlib import Path
from autogenesis.brains import OllamaBrain, CandidateGenerator
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.store import Store
import random

class AutonomyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)

    def test_autonomous_cycle_no_assignment(self):
        engine=Autogenesis(Config(home=self.home, interval_seconds=0))
        try:
            outcomes=engine.run(14)
            self.assertEqual(len(outcomes),14)
            self.assertEqual(engine.store.count(),14)
            self.assertGreaterEqual(engine.store.count('verified'),6)
            self.assertTrue(engine.store.has_role('skeptic'))
            self.assertTrue(engine.store.has_role('archivist'))
            self.assertTrue((self.home/'reports/latest.md').exists())
            self.assertTrue(engine.store.audit()[0])
            self.assertEqual(len(set(g['fingerprint'] for g in engine.store.latest(20))),14)
        finally:
            engine.close()

    def test_resume_and_budget(self):
        cfg=Config(home=self.home,max_experiments=3,interval_seconds=0)
        a=Autogenesis(cfg)
        try:
            a.run(2)
        finally:
            a.close()
        b=Autogenesis(cfg)
        try:
            b.run(5)
            self.assertEqual(b.store.count(),3)
            self.assertEqual(b.store.count('needs_verification'),0)
            self.assertTrue(b.store.audit()[0])
        finally:
            b.close()

    def test_daily_budget(self):
        a=Autogenesis(Config(home=self.home,daily_experiment_limit=2,interval_seconds=0))
        try:
            events=a.run(6)
            self.assertEqual(a.store.count(),2)
            self.assertIn('halt:',events[-1].activity)
        finally:
            a.close()

    def test_event_chain_detects_tampering(self):
        a=Autogenesis(Config(home=self.home,interval_seconds=0))
        try:
            a.run(2)
            self.assertTrue(a.store.audit()[0])
            a.store.db.execute("UPDATE events SET type='forged' WHERE seq=1")
            a.store.db.commit()
            self.assertFalse(a.store.audit()[0])
        finally:
            a.close()

    def test_forever_mode_sleeps_on_utc_daily_cap(self):
        from unittest.mock import patch
        cfg=Config(home=self.home,daily_experiment_limit=1,interval_seconds=0)
        runner=Autogenesis(cfg)
        try:
            runner.run(1)
            with patch('autogenesis.engine.time.sleep', side_effect=KeyboardInterrupt) as sleeper:
                with self.assertRaises(KeyboardInterrupt):
                    runner.run(None)
                self.assertGreater(sleeper.call_args.args[0],0)
        finally:
            runner.close()

    def test_llm_host_restriction(self):
        for url in ('http://evil.example:11434','https://127.0.0.1:11434',
                    'http://127.0.0.1:11434/path','http://user:pw@localhost:11434'):
            with self.subTest(url=url),self.assertRaises(ValueError):
                OllamaBrain('unused',url)
        OllamaBrain('unused','http://localhost:11434')

    def test_deterministic_proposals_in_same_initial_state(self):
        a=Store(self.home/'a.sqlite3')
        b=Store(self.home/'b.sqlite3')
        try:
            x=CandidateGenerator(random.Random(19)).choose(a)
            y=CandidateGenerator(random.Random(19)).choose(b)
            self.assertEqual(x,y)
        finally:
            a.close();b.close()

if __name__=='__main__': unittest.main()
