"""Campaign F: operation, quota/telemetry, signal and restore gates."""
from __future__ import annotations
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from autogenesis.config import Config
from autogenesis.engine import Autogenesis, CycleResult
from autogenesis.habitat import archive_habitat, verify_snapshot
from autogenesis.operations import (HEARTBEAT, MAX_STATUS_BYTES, atomic_json, dashboard,
    pause_for, quota_summary, read_status, restore_snapshot, status_record, supervise, utc_reset)
from autogenesis.store import Store


class Clock:
    def __init__(self, now):self.now=now;self.mono=0.;self.waits=[]
    def wall(self):return self.now
    def monotonic(self):return self.mono
    def wait(self,delay):
        self.waits.append(delay);self.now+=delay;self.mono+=delay;return False


class OperationTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.home=self.root/'habitat'
    def engine(self,**kwargs):
        return Autogenesis(Config(home=self.home,enable_coding=False,interval_seconds=0,**kwargs))
    def record(self,e,phase='running',now=100):
        return status_record(e,phase=phase,now=now,start=90,cycles=0,elapsed=0)
    def run_managed(self,e,cycles=30,**kwargs):
        with contextlib.redirect_stdout(io.StringIO()):return supervise(e,cycles,**kwargs)

    def test_utc_day_reset_leap_boundary(self):
        now=datetime(2028,2,29,23,59,59,tzinfo=timezone.utc).timestamp()
        self.assertEqual(utc_reset(now)-now,1)
        self.assertEqual(pause_for('halt: UTC daily experiment budget exhausted',0,now),('daily_pause',1))

    def test_daily_pause_rechecks_without_running_extra_cycles(self):
        now=datetime(2026,1,1,23,59,25,tzinfo=timezone.utc).timestamp();clock=Clock(now)
        with contextlib.closing(self.engine()) as e:
            with patch.object(e,'cycle',side_effect=[CycleResult(1,None,'halt: UTC daily experiment budget exhausted'),CycleResult(2,None,'halt: lifetime experiment budget exhausted')]) as run:
                self.assertEqual(self.run_managed(e,None,clock=clock.wall,monotonic=clock.monotonic,wait=clock.wait),0)
            self.assertEqual(run.call_count,2);self.assertEqual(sum(clock.waits),35);self.assertLessEqual(max(clock.waits),15)
            self.assertEqual(read_status(self.home,now=clock.now)['health'],'completed')

    def test_stop_during_daily_pause(self):
        clock=Clock(100);stop=threading.Event()
        def wait(delay):clock.wait(delay);stop.set();return True
        with contextlib.closing(self.engine()) as e:
            with patch.object(e,'cycle',return_value=CycleResult(1,None,'halt: UTC daily experiment budget exhausted')) as run:
                self.run_managed(e,None,clock=clock.wall,monotonic=clock.monotonic,wait=wait,stop=stop)
            run.assert_called_once();self.assertEqual(read_status(self.home,now=clock.now)['health'],'stopped')

    def test_storage_and_capability_pauses_bounded(self):
        for activity,expected in [('halt: minimum free storage reserve reached','storage_pause'),('halt: coding sandbox unavailable for verification','capability_pause'),('idle: pending coding verification awaits sandbox','idle')]:
            with self.subTest(activity=activity):
                phase,delay=pause_for(activity,0,100);self.assertEqual(phase,expected);self.assertGreaterEqual(delay,30)

    def test_storage_pressure_no_new_goals_then_resume(self):
        clock=Clock(100)
        with contextlib.closing(self.engine(max_experiments=1)) as e:
            real=e.cycle;seen=[]
            def cycle():
                if not seen:
                    seen.append(1)
                    from types import SimpleNamespace
                    with patch('autogenesis.engine.shutil.disk_usage',return_value=SimpleNamespace(free=1)):
                        result=real();self.assertEqual(e.store.count(),0);return result
                return real()
            with patch.object(e,'cycle',side_effect=cycle):
                self.run_managed(e,None,clock=clock.wall,monotonic=clock.monotonic,wait=clock.wait)
            self.assertEqual(e.store.count(),1);self.assertGreaterEqual(sum(clock.waits),30);self.assertTrue(e.store.audit()[0])

    def test_finite_managed_zero_interval_does_not_sleep(self):
        clock=Clock(100)
        with contextlib.closing(self.engine()) as e:
            with patch.object(e,'cycle',side_effect=[CycleResult(i,None,'ok') for i in range(10)]):
                self.run_managed(e,10,clock=clock.wall,monotonic=clock.monotonic,wait=clock.wait)
            self.assertEqual(clock.waits,[]);self.assertEqual(read_status(self.home,now=100)['status']['cycles'],10)

    def test_exception_reports_failed_without_secret(self):
        with contextlib.closing(self.engine()) as e:
            with patch.object(e,'cycle',side_effect=RuntimeError('PRIVATE_SECRET')):
                with self.assertRaises(RuntimeError):self.run_managed(e)
            self.assertEqual(read_status(self.home)['health'],'failed')
            self.assertNotIn('PRIVATE_SECRET',(self.home/HEARTBEAT).read_text())

    def test_read_only_health_missing_and_malformed(self):
        self.assertEqual(read_status(self.home)['health'],'unknown');self.assertFalse(self.home.exists())
        self.home.mkdir()
        for raw in [b'{}',b'{"schema":true}',b'{"schema":2,"schema":1}',b'{"schema":1,"heartbeat_epoch":NaN}',b'x'*(MAX_STATUS_BYTES+1),b'\xff']:
            (self.home/HEARTBEAT).write_bytes(raw);self.assertEqual(read_status(self.home)['health'],'unknown')

    def test_freshness_and_readiness_distinct(self):
        with contextlib.closing(self.engine()) as e:
            for phase in ('running','daily_pause','storage_pause','idle','stopped','failed','completed'):
                atomic_json(self.home/HEARTBEAT,self.record(e,phase))
                result=read_status(self.home,now=110)
                self.assertEqual(result['ready_for_research'],phase=='running')
                self.assertEqual(read_status(self.home,now=1000)['health'],'stale')
                self.assertEqual(read_status(self.home,now=80)['health'],'unknown')

    def test_symlink_and_fifo_heartbeat_never_read(self):
        self.home.mkdir();other=self.root/'private';other.write_text('secret')
        p=self.home/HEARTBEAT;p.symlink_to(other)
        self.assertEqual(read_status(self.home)['health'],'unknown')
        atomic_json(p,{'x':1});self.assertEqual(other.read_text(),'secret');self.assertFalse(p.is_symlink())
        if hasattr(os,'mkfifo'):
            p.unlink();os.mkfifo(p);self.assertEqual(read_status(self.home)['health'],'unknown')

    def test_atomic_status_failure_preserves_previous(self):
        self.home.mkdir();p=self.home/HEARTBEAT;atomic_json(p,{'x':1})
        with patch('autogenesis.operations.os.replace',side_effect=OSError('failure')):
            with self.assertRaises(OSError):atomic_json(p,{'x':2})
        self.assertEqual(json.loads(p.read_text()),{'x':1});self.assertEqual(list(self.home.glob('.operation-*')),[])

    def test_fleet_quota_telemetry_exact_reservations_no_calls(self):
        cfg=json.loads(Path('config/models.example.json').read_text());cfg['enabled']=False
        file=self.root/'fleet.json';file.write_text(json.dumps(cfg))
        with contextlib.closing(self.engine(fleet_config_path=file)) as e:
            settings=e.router.settings;m=settings.models[0];now=time.time()
            # The actual persistent quota API is the independent count source.
            claim,why=e.store.fleet_reserve(settings,m,now=now,input_tokens=20,output_tokens=30)
            self.assertIsNotNone(claim,why)
            q=quota_summary(e,now);self.assertEqual(q['day_requests'],1)
            self.assertEqual(q['models'][m.id]['day_requests'],1)
            self.assertEqual(q['minute_input_tokens'],20);self.assertEqual(q['minute_output_tokens'],30)
            self.assertGreater(q['pacific_reset_epoch'],now);self.assertNotIn('api_key',json.dumps(q))
            self.assertEqual(e.store.db.execute('SELECT COUNT(*) FROM fleet_requests').fetchone()[0],1)

    def test_dashboard_escapes_markup(self):
        with contextlib.closing(self.engine()) as e:
            data=self.record(e,now=time.time());data['version']='<script>alert(1)</script>';atomic_json(self.home/HEARTBEAT,data)
            page=dashboard(self.home);self.assertIn('&lt;script&gt;',page);self.assertNotIn('<script>',page)

    def test_restore_verified_and_non_destructive(self):
        with contextlib.closing(self.engine(max_experiments=10)) as e:self.run_managed(e,50)
        archive=self.root/'archive';dest=self.root/'restored';archive_habitat(self.home,archive)
        original={p.relative_to(archive):hashlib.sha256(p.read_bytes()).digest() for p in archive.rglob('*') if p.is_file()}
        restore_snapshot(archive,dest)
        self.assertTrue(verify_snapshot(archive)[0]);self.assertEqual(original,{p.relative_to(archive):hashlib.sha256(p.read_bytes()).digest() for p in archive.rglob('*') if p.is_file()})
        with contextlib.closing(Store(dest/'state.sqlite3')) as s:self.assertTrue(s.audit()[0]);self.assertEqual(s.count(),10)
        with self.assertRaises(FileExistsError):restore_snapshot(archive,dest)
        (archive/'state.sqlite3').write_bytes(b'tamper')
        with self.assertRaises(ValueError):restore_snapshot(archive,self.root/'bad')
        self.assertFalse((self.root/'bad').exists())

    def test_restore_rejects_unexpected_files_and_nested_destination(self):
        with contextlib.closing(self.engine()) as e:self.run_managed(e,5)
        archive=self.root/'archive';archive_habitat(self.home,archive)
        with self.assertRaises(ValueError):restore_snapshot(archive,archive/'nested')
        (archive/'credentials.env').write_text('KEY=secret')
        with self.assertRaises(ValueError):restore_snapshot(archive,self.root/'new')
        self.assertFalse((self.root/'new').exists())

    @unittest.skipUnless(os.name=='posix','Linux signal test')
    def test_actual_process_sigterm_during_wait_and_restart(self):
        cmd=[sys.executable,'-m','autogenesis','--home',str(self.home),'run','--managed','--forever','--no-coding','--interval','30','--daily-limit','1']
        child=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            end=time.monotonic()+15
            while time.monotonic()<end:
                s=read_status(self.home)
                if s['health']=='active':break
                if child.poll() is not None:self.fail(child.stderr.read().decode())
                time.sleep(.05)
            else:self.fail('heartbeat not created')
            child.send_signal(signal.SIGTERM);self.assertEqual(child.wait(timeout=10),0)
            self.assertEqual(read_status(self.home)['health'],'stopped')
            with contextlib.closing(self.engine(max_experiments=3)) as e:
                self.run_managed(e,30);self.assertTrue(e.store.audit()[0]);self.assertEqual(e.store.count(),3)
        finally:
            if child.poll() is None:child.kill();child.wait()
            child.stderr.close()

    def test_finite_pause_does_not_leave_false_active_heartbeat(self):
        with contextlib.closing(self.engine()) as e:
            with patch.object(e,'cycle',return_value=CycleResult(1,None,'halt: UTC daily experiment budget exhausted')):
                self.run_managed(e,2)
            self.assertEqual(read_status(self.home)['health'],'completed')

    def test_legacy_quota_reports_reserved_attempts(self):
        from autogenesis.inference import pacific_day
        from types import SimpleNamespace
        with contextlib.closing(self.engine()) as e:
            now=time.time()
            claim,why=e.store.reserve_inference(provider='gemini',model='test',now=now,day_bucket=pacific_day(now),reserved_tokens=30,day_limit=5,minute_limit=5,day_token_limit=100,minute_token_limit=100)
            self.assertIsNotNone(claim,why)
            from dataclasses import replace
            e.cfg=replace(e.cfg,gemini_model='test')
            q=quota_summary(e,now);self.assertEqual(q['day_requests'],1);self.assertEqual(q['day_reserved_tokens'],30)

    @unittest.skipUnless(os.name=='posix','Linux signal test')
    def test_sigkill_pause_and_restart_preserves_ledger_prefix(self):
        cmd=[sys.executable,'-m','autogenesis','--home',str(self.home),'run','--managed','--forever','--no-coding','--interval','0','--daily-limit','2']
        child=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        try:
            end=time.monotonic()+15
            while time.monotonic()<end:
                if (read_status(self.home)['status'] or {}).get('phase')=='daily_pause':break
                if child.poll() is not None:self.fail(child.stderr.read().decode())
                time.sleep(.05)
            else:self.fail('daily pause not reached')
            child.kill();child.wait(timeout=10)
            with contextlib.closing(Store(self.home/'state.sqlite3')) as s:
                before=[tuple(r) for r in s.db.execute('SELECT * FROM events ORDER BY seq')];self.assertTrue(s.audit()[0]);self.assertEqual(s.count(),2)
            with contextlib.closing(self.engine(max_experiments=5)) as e:
                self.run_managed(e,30);self.assertEqual(e.store.count(),5);self.assertTrue(e.store.audit()[0]);self.assertEqual(before,[tuple(r) for r in e.store.db.execute('SELECT * FROM events ORDER BY seq LIMIT ?',(len(before),))])
        finally:
            if child.poll() is None:child.kill();child.wait()
            child.stderr.close()

    def test_managed_docker_fixture_with_mocked_transport(self):
        from scripts.docker_smoke import managed_operations_smoke
        from autogenesis.coding import DockerSandbox,reference
        with patch.object(DockerSandbox,'available',return_value=True), patch.object(DockerSandbox,'execute',side_effect=lambda source,inputs:[reference(0,x) for x in inputs]) as execute,contextlib.redirect_stdout(io.StringIO()):
            managed_operations_smoke()
        self.assertEqual(execute.call_count,2)

    def test_loopback_dashboard_get_head_and_host_guard(self):
        with socket.socket() as sock:
            try:sock.bind(('127.0.0.1',0))
            except OSError:self.skipTest('loopback sockets unavailable')
            port=sock.getsockname()[1]
        cmd=[sys.executable,'-m','autogenesis','--home',str(self.home),'dashboard','--serve','--port',str(port)]
        child=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            base=f'http://127.0.0.1:{port}';end=time.monotonic()+10
            while time.monotonic()<end:
                try:
                    with urlopen(base+'/status.json',timeout=1) as r:self.assertEqual(json.load(r)['health'],'unknown')
                    break
                except OSError:time.sleep(.05)
            else:self.fail('dashboard did not start')
            with urlopen(base+'/',timeout=2) as r:self.assertIn(b'AUTOGENESIS operations',r.read());self.assertEqual(r.headers['Cache-Control'],'no-store')
            with urlopen(Request(base+'/',method='HEAD'),timeout=2) as r:self.assertEqual(r.read(),b'')
            for request,expected in [(Request(base+'/state.sqlite3'),404),(Request(base+'/',headers={'Host':'evil.example'}),403),(Request(base+'/',method='POST',data=b'x'),501)]:
                with self.assertRaises(HTTPError) as ctx:urlopen(request,timeout=2)
                self.assertEqual(ctx.exception.code,expected)
            self.assertFalse(self.home.exists())
        finally:child.terminate();child.wait(timeout=10)


if __name__=='__main__':unittest.main()
