"""Portfolio, operational safety, independent resource and recovery gates."""
import json
import os
import signal
import subprocess
import sys
import time
import unittest
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from autogenesis import portfolio as p,lab_synthesis as k
from autogenesis.config import Config
from autogenesis.engine import Autogenesis
from autogenesis.brains import assemble
from autogenesis.store import Store,canon
from autogenesis.habitat import archive_habitat,verify_snapshot,digest_file
from autogenesis.operations import restore_snapshot,status_record,read_status,atomic_json,HEARTBEAT,pause_for
from autogenesis.registry import REGISTRY
from autogenesis.resources import ResourceTracker,BUCKETS


def profile(*rules,director=False):
    return p.Portfolio('test_portfolio',tuple(p.Rule(*r) for r in rules),director,'adaptive_v1')


def engine(home,prof,limit=20,**kwargs):
    return Autogenesis(p.apply(Config(home=home,enable_coding=False,max_experiments=limit,daily_experiment_limit=limit,interval_seconds=0,**kwargs),prof))


def drain(e,limit):
    for _ in range(10*limit+100):
        e.cycle()
        if e.store.count()==limit and not e.scheduler.active_count():break
    else:raise AssertionError((e.store.count(),e.scheduler.counts()))


class CampaignL(unittest.TestCase):
    def test_strict_profile_and_canonical_digest(self):
        raw=p.example().as_dict();self.assertEqual(p.parse(raw).as_dict(),raw)
        self.assertEqual(p.parse({**raw,'families':list(reversed(raw['families']))}).digest,p.parse(raw).digest)
        self.assertEqual(len(p.example().digest),64)
        for k,v in [('version',True),('director',1),('policy','other'),('name','../bad'),('families',[]),('families',None)]:
            with self.assertRaises((ValueError,TypeError)):p.parse({**raw,k:v})
        for k,v in [('family','exec'),('family',[]),('weight',True),('weight',0),('weight',101),('max_goals',1.0),('max_goals',0),('max_goals',1000001)]:
            x=deepcopy(raw);x['families'][0][k]=v
            with self.assertRaises((ValueError,TypeError)):p.parse(x)
        with self.assertRaises(ValueError):p.parse({**raw,'families':raw['families']+[raw['families'][0]]})
        with self.assertRaises(ValueError):p.parse({**raw,'shell':'exec'})
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'profile.json';path.write_text('{"version":1,"version":1}')
            with self.assertRaises(ValueError):p.read_json(path)
            path.write_bytes(b' '*16385)
            with self.assertRaises(ValueError):p.read_json(path)
            link=Path(tmp)/'link';link.symlink_to(path)
            with self.assertRaises(OSError):p.read_json(link)

    def test_weighted_preference_and_caps(self):
        prof=profile(('prime_gaps',3,6),('modular_permutation',1,4))
        counts={}
        for _ in range(10):
            f=prof.preferred(counts,('prime_gaps','modular_permutation'))[0]
            counts[f]=counts.get(f,0)+1
        self.assertEqual(counts,{'prime_gaps':6,'modular_permutation':4})
        self.assertEqual(prof.preferred(counts,tuple(counts)),())
        self.assertEqual(prof.remaining(counts,'graph_invariants'),0)
        # Compare actual allocation to exact Fraction reference with arbitrary
        # historical counts and weights, including very large integers.
        from fractions import Fraction
        for a in range(20):
            for b in range(20):
                q=profile(('prime_gaps',3,None),('modular_permutation',7,None))
                counts={'prime_gaps':10**15+a,'modular_permutation':10**15+b}
                expected={f for f,w in [('prime_gaps',3),('modular_permutation',7)]
                    if Fraction(counts[f]+1,w)==min(Fraction(counts['prime_gaps']+1,3),Fraction(counts['modular_permutation']+1,7))}
                self.assertEqual(set(q.preferred(counts,tuple(counts))),expected)

    def test_profile_enforces_family_budget_in_cognitive_graph(self):
        prof=profile(('prime_gaps',3,1),('modular_permutation',1,3))
        with TemporaryDirectory() as tmp:
            e=engine(Path(tmp),prof,limit=4,cognitive_max_steps=4)
            try:
                drain(e,4)
                self.assertEqual(e.store.counts_by_family(),{'prime_gaps':1,'modular_permutation':3})
                self.assertEqual(e.scheduler.counts(),{'succeeded':8})
                actor=e.store.agents()[0]['id']
                for f,params in [('prime_gaps',{'limit':4999}),('affine_period',{'modulus':12,'multiplier':5,'increment':1})]:
                    with self.assertRaises(ValueError):e.schedule_candidate(e.store.latest_tick()+1,actor,assemble(f,params))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_weighted_policy_in_actual_engine(self):
        prof=profile(('prime_gaps',3,None),('modular_permutation',1,None))
        with TemporaryDirectory() as tmp:
            e=engine(Path(tmp),prof,limit=24,cognitive_max_steps=1)
            try:
                drain(e,24);counts=e.store.counts_by_family()
                self.assertEqual(counts,{'prime_gaps':18,'modular_permutation':6})
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_special_caps_do_not_allow_unauthorized_compositions(self):
        prof=profile(('prime_gaps',1,None),('algorithm_invention',100,2),('general_invention',100,1),('composed_lab',100,1))
        with TemporaryDirectory() as tmp:
            e=engine(Path(tmp),prof,limit=12)
            try:
                drain(e,12);counts=e.store.counts_by_family()
                self.assertEqual(counts.get('algorithm_invention',0),0)
                self.assertEqual(counts.get('general_invention',0),1)
                self.assertEqual(counts.get('composed_lab',0),0)
                items=k.catalog(e.store);self.assertTrue(items)
                self.assertTrue(all(not x['runs'] for x in items))
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_invention_continues_after_ordinary_cap(self):
        prof=profile(('prime_gaps',1,1),('general_invention',100,4))
        with TemporaryDirectory() as tmp:
            e=engine(Path(tmp),prof,limit=5)
            try:
                drain(e,5)
                self.assertEqual(e.store.counts_by_family(),{'prime_gaps':1,'general_invention':4})
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_approved_composition_obeys_profile_cap(self):
        prof=profile(('prime_gaps',1,None),('composed_lab',1,1))
        with TemporaryDirectory() as tmp:
            home=Path(tmp);e=engine(home,prof,limit=1)
            try:
                e.cycle();item=k.catalog(e.store)[0];key=item['digest'];k.approve(e.store,key,3)
                drain(e,1);self.assertEqual(k.view(e.store,k.lookup(e.store,key))['phase'],'canary_passed')
                k.operator_action(e.store,key,'activate')
            finally:e.close()
            e=engine(home,prof,limit=5)
            try:
                drain(e,5);self.assertEqual(e.store.counts_by_family()['composed_lab'],1)
                self.assertEqual(len(k.lookup(e.store,key)['runs']),1)
                self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()

    def test_pause_resume_and_snapshot_no_new_privilege(self):
        prof=profile(('prime_gaps',1,None))
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat';e=engine(home,prof,limit=4)
            try:
                p.set_pause(home,True)
                self.assertEqual(e.cycle().activity,'pause: operator admission paused')
                self.assertEqual(e.store.count(),0)
                self.assertEqual(pause_for('pause: operator admission paused',0,1),('operator_pause',2.0))
                s=status_record(e,phase='operator_pause',now=10,start=1,cycles=1,elapsed=0)
                atomic_json(home/HEARTBEAT,s)
                report=read_status(home,now=10)
                self.assertEqual(report['health'],'active');self.assertFalse(report['ready_for_research'])
                p.set_pause(home,False);drain(e,4);p.set_pause(home,True)
                self.assertEqual(e.store.count(),4)
                self.assertTrue(e.store.audit()[0])
            finally:e.close()
            snap=archive_habitat(home,root/'snapshot')
            restored=restore_snapshot(snap,root/'restored')
            self.assertTrue(p.control(restored)['paused']);self.assertTrue(verify_snapshot(snap)[0])
            e=engine(restored,prof,limit=5)
            try:
                self.assertEqual(e.cycle().activity,'pause: operator admission paused')
                p.set_pause(restored,False);drain(e,5)
            finally:e.close()

    def test_bad_control_fails_closed_and_heartbeat_is_read_only(self):
        prof=profile(('prime_gaps',1,None))
        with TemporaryDirectory() as tmp:
            home=Path(tmp);e=engine(home,prof,limit=1)
            try:
                (home/p.CONTROL).write_text('{"version":1,"paused":0}')
                self.assertEqual(p.control(home),{'paused':True,'valid':False})
                self.assertEqual(e.cycle().activity,'pause: operator admission paused')
                self.assertEqual(e.store.count(),0)
                s=status_record(e,phase='running',now=1,start=1,cycles=0,elapsed=0)
                s['admission_control']=[];atomic_json(home/HEARTBEAT,s)
                self.assertEqual(read_status(home,now=1)['health'],'unknown')
                p.set_pause(home,False);drain(e,1)
            finally:e.close()

    def test_profile_low_disk_and_bounded_resource_measurements(self):
        prof=profile(('prime_gaps',1,None),('modular_permutation',1,None))
        with TemporaryDirectory() as tmp:
            home=Path(tmp);e=engine(home,prof,limit=6)
            try:
                with patch('autogenesis.engine.shutil.disk_usage',return_value=SimpleNamespace(free=0)):
                    self.assertIn('storage reserve',e.cycle().activity)
                self.assertEqual(e.store.count(),0)
                drain(e,6)
                r=e.resources.report(home)
                self.assertGreaterEqual(r['cycles'],6)
                self.assertLessEqual(r['pending_boundary_peak'],e.cfg.max_pending_tasks)
                self.assertGreater(r['database_bytes']['db'],0)
                for stage in ('execute','verify'):
                    self.assertEqual(sum(v[stage]['attempts'] for v in r['labs'].values()),6)
                    for v in r['labs'].values():
                        self.assertEqual(len(v[stage]['histogram']),len(BUCKETS)+1)
                        self.assertEqual(sum(v[stage]['histogram']),v[stage]['attempts'])
            finally:e.close()

    def test_profile_provider_authority_not_created(self):
        prof=p.example()
        with TemporaryDirectory() as tmp:
            cfg=p.apply(Config(home=Path(tmp),enable_coding=False,gemini_model=None),prof)
            self.assertIsNone(cfg.gemini_model);self.assertIsNone(cfg.fleet_config_path)
            self.assertFalse(cfg.research_network);self.assertFalse(cfg.enable_coding);self.assertFalse(cfg.lab_synthesis_model)
            e=Autogenesis(cfg)
            try:
                e.cycle()
                self.assertEqual(e.store.db.execute('SELECT COUNT(*) FROM inference_attempts').fetchone()[0],0)
            finally:e.close()

    def test_interrupted_archive_and_failed_restore_preserve_source(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat';e=engine(home,profile(('prime_gaps',1,None)),limit=2)
            try:drain(e,2)
            finally:e.close()
            before=digest_file(home/'state.sqlite3')
            with patch('autogenesis.habitat.verify_snapshot',side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):archive_habitat(home,root/'broken')
            self.assertFalse((root/'broken').exists());self.assertEqual(digest_file(home/'state.sqlite3'),before)
            snap=archive_habitat(home,root/'snapshot')
            (snap/'state.sqlite3').write_bytes(b'invalid')
            with self.assertRaises(ValueError):restore_snapshot(snap,root/'rejected')
            self.assertFalse((root/'rejected').exists());self.assertEqual(digest_file(home/'state.sqlite3'),before)

    @unittest.skipUnless(os.name=='posix','POSIX signal semantics')
    def test_real_paused_process_sigterm_sigkill_restart(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);home=root/'habitat';prof=profile(('prime_gaps',1,None))
            f=root/'profile.json';f.write_text(canon(prof.as_dict()))
            e=engine(home,prof,limit=1)
            try:drain(e,1);p.set_pause(home,True)
            finally:e.close()
            with closing(Store(home/'state.sqlite3')) as s:
                before=[tuple(r) for r in s.db.execute('SELECT * FROM events ORDER BY seq')]
            cmd=[sys.executable,'-m','autogenesis','--home',str(home),'run','--managed','--forever','--profile',str(f),'--no-coding','--max-experiments','3','--daily-limit','3','--interval','0']
            for sig in (signal.SIGTERM,signal.SIGKILL):
                # Ignore a stale previous heartbeat; match the actual process ID.
                child=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        s=read_status(home)['status']
                        if s and s['pid']==child.pid and s['phase']=='operator_pause':break
                        if child.poll() is not None:raise AssertionError('managed process exited')
                        time.sleep(.025)
                    else:raise AssertionError('pause heartbeat not observed')
                    child.send_signal(sig);child.wait(timeout=10)
                    self.assertEqual(child.returncode,0 if sig==signal.SIGTERM else -signal.SIGKILL)
                finally:
                    if child.poll() is None:child.kill();child.wait()
                with closing(Store(home/'state.sqlite3')) as s:
                    self.assertEqual(s.count(),1)
                    self.assertEqual([tuple(r) for r in s.db.execute('SELECT * FROM events ORDER BY seq')][:len(before)],before)
                    self.assertTrue(s.audit()[0],s.audit())
            p.set_pause(home,False);e=engine(home,prof,limit=3)
            try:drain(e,3);self.assertTrue(e.store.audit()[0],e.store.audit())
            finally:e.close()
