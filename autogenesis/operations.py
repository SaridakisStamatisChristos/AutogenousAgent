"""Single-owner service supervision. Telemetry is advisory, never execution authority."""
from __future__ import annotations

import html
import json
import math
import os
import shutil
import signal
import stat
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__
from .registry import REGISTRY
from .fleet import effective
from .inference import pacific_day

HEARTBEAT = 'operation-status.json'
HEARTBEAT_SECONDS = 15.0
MAX_STATUS_BYTES = 65536


def utc_reset(now: float) -> float:
    dt = datetime.fromtimestamp(now, timezone.utc)
    return datetime.combine(dt.date() + timedelta(days=1), datetime.min.time(), timezone.utc).timestamp()


def pause_for(activity: str, interval: float, now: float) -> tuple[str, float]:
    """Return phase and delay; no extra inference or quota reservation occurs here."""
    if activity == 'pause: operator admission paused':
        return 'operator_pause',2.0
    if activity == 'halt: UTC daily experiment budget exhausted':
        return 'daily_pause', max(1.0, utc_reset(now) - now)
    if activity == 'halt: minimum free storage reserve reached':
        return 'storage_pause', max(30.0, interval)
    if activity == 'halt: coding sandbox unavailable for verification':
        return 'capability_pause', max(30.0, interval)
    if activity.startswith('halt:'):
        return 'completed', 0.0
    if activity.startswith('idle:') or activity.startswith('invention source check deferred:'):
        return 'idle', max(30.0 if 'sandbox' in activity else 1.0, interval)
    return 'running', max(0.1, interval)


def atomic_json(path: Path, data: dict) -> None:
    # Never follow a heartbeat symlink; replace the directory entry atomically.
    raw = json.dumps(data, sort_keys=True, allow_nan=False).encode() + b'\n'
    if len(raw) > MAX_STATUS_BYTES:
        raise ValueError('operation status exceeds bound')
    fd, name = tempfile.mkstemp(prefix='.operation-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def quota_summary(engine, now: float) -> dict:
    """Counts only; no key, prompt, model response or config path leaves the engine."""
    settings = getattr(engine.router, 'settings', None)
    if settings is not None:
        usage = engine.store.fleet_usage(settings.project, None, now, pacific_day(now))
        model_rows = {}
        for model in settings.models:
            own = engine.store.fleet_usage(settings.project, model.id, now, pacific_day(now))
            model_rows[model.id] = {'enabled': settings.enabled and model.enabled,
                'day_requests': own['day_requests'], 'day_limit': effective(model.rpd, settings.safety_fraction),
                'minute_requests': own['minute_requests'], 'minute_limit': effective(model.rpm, settings.safety_fraction),
                'minute_input_tokens': own['minute_input_tokens'], 'minute_input_limit': effective(model.tpm, settings.safety_fraction),
                'cooldown_seconds': max(0.0, engine.store.fleet_cooldown(settings.project,model.id)-now)}
        local = datetime.fromtimestamp(now, ZoneInfo('America/Los_Angeles'))
        reset = datetime.combine(local.date()+timedelta(days=1), datetime.min.time(), tzinfo=local.tzinfo).timestamp()
        return {'mode': 'fleet' if settings.enabled else 'disabled', 'pacific_reset_epoch': reset, 'models': model_rows,
                'day_requests': usage['day_requests'],
                'day_request_limit': effective(settings.project_rpd, settings.safety_fraction),
                'minute_requests': usage['minute_requests'],
                'minute_request_limit': effective(settings.project_rpm, settings.safety_fraction),
                'minute_input_tokens': usage['minute_input_tokens'],
                'minute_input_limit': effective(settings.project_tpm, settings.safety_fraction),
                'minute_output_tokens': usage['minute_output_tokens'],
                'minute_output_limit': effective(settings.project_output_tpm, settings.safety_fraction)}
    if engine.cfg.gemini_model:
        usage = engine.store.inference_usage('gemini', pacific_day(now))
        return {'mode': 'legacy', 'day_requests': usage['attempts'],
                'day_request_limit': engine.cfg.gemini_day_limit,
                'day_reserved_tokens': usage['reserved_tokens'],
                'day_token_limit': engine.cfg.gemini_day_token_limit}
    return {'mode': 'offline_or_local'}


def status_record(engine, *, phase: str, now: float, start: float, cycles: int,
                  elapsed: float, next_at: float | None = None) -> dict:
    cfg = engine.cfg
    # Counts are observed within the owner process, not a second migrating Store.
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        rss_bytes = int(rss if os.uname().sysname == 'Darwin' else rss*1024)
    except (ImportError, AttributeError):
        rss_bytes = None
    methods={}
    for row in engine.store.db.execute("SELECT family,status,COUNT(*) n FROM goals WHERE status IN ('verified','evidence_checked') GROUP BY family,status"):
        lab=REGISTRY.get(row['family'])
        if lab is not None:
            method=lab.method_class
            methods[method]=methods.get(method,0)+row['n']
    director_status={}
    if getattr(engine.store,'director_active',False):
        from .director import available
        if available(engine.store):
            director_status=dict(engine.store.db.execute('SELECT kind,COUNT(*) FROM director_records GROUP BY kind'))
    from .lab_synthesis import catalog as synthesis_catalog
    synthesis={}
    for item in synthesis_catalog(engine.store):
        phase_key=item['phase'];synthesis[phase_key]=synthesis.get(phase_key,0)+1
    from .portfolio import control
    profile=cfg.portfolio
    resources=engine.resources.report(cfg.home) if getattr(engine,'resources',None) is not None else None
    profile_status=None if profile is None else {'sha256':profile.digest,'profile':profile.as_dict(),
        'remaining':{r.family:(None if r.max_goals is None else profile.remaining(engine.store.budget_family_counts(),r.family)) for r in profile.rules}}
    return {'schema': 1, 'version': __version__, 'pid': os.getpid(), 'phase': phase,
            'portfolio':profile_status,'admission_control':control(cfg.home),'resource_observations':resources,
            'heartbeat_epoch': now, 'started_epoch': start, 'cycles': cycles,
            'cycle_seconds': elapsed, 'next_cycle_epoch': next_at,
            'utc_goal_reset_epoch': utc_reset(now),
            'process_cpu_seconds': time.process_time(), 'peak_rss_bytes': rss_bytes,
            'goals': engine.store.budget_count(), 'goals_today': engine.store.budget_today_count(),
            'daily_limit': cfg.daily_experiment_limit, 'lifetime_limit': cfg.max_experiments,
            'goal_states': {s: engine.store.count(s) for s in ('verified','evidence_checked','rejected','blocked','needs_verification')},
            'tasks': engine.scheduler.counts(), 'pending_limit': cfg.max_pending_tasks,
            'enabled_labs': list(cfg.enabled_labs), 'family_counts': engine.store.counts_by_family(), 'checked_method_counts':methods, 'director_records':director_status, 'lab_synthesis_states':synthesis, 'lab_synthesis_enabled':cfg.lab_synthesis,
            'coding_enabled': cfg.enable_coding, 'sandbox_ready': engine.sandbox_ready,
            'disk_free_bytes': shutil.disk_usage(cfg.home).free, 'disk_reserve_bytes': cfg.min_free_bytes,
            'quota': quota_summary(engine, now),
            **({'frontier':engine.frontier.status(limit=1)['coverage']} if getattr(engine,'frontier',None) is not None else {}),
            **({'distributed':engine.distributed.summary()} if getattr(engine,'distributed',None) is not None else {}),
            **({'unified_research':engine.unified_startup} if getattr(engine,'unified_startup',None) is not None else {})}


@contextmanager
def stop_signals(stop: threading.Event):
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            previous[sig] = signal.signal(sig, lambda *_: stop.set())
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)


def supervise(engine, cycles: int | None, *, stop: threading.Event | None = None,
              clock=time.time, monotonic=time.monotonic, wait=None) -> int:
    """Stop between bounded cycles; do not interrupt a database transaction.

    Long pauses emit periodic heartbeat without running the engine. A killed
    process is recovered by the existing durable scheduler, not by telemetry.
    """
    if cycles is not None and (type(cycles) is not int or cycles < 1):
        raise ValueError('cycles must be positive or None')
    stop = stop if stop is not None else threading.Event()
    wait = wait if wait is not None else stop.wait
    started = clock(); count = 0; elapsed = 0.0; path = engine.cfg.home / HEARTBEAT
    last_publish = -math.inf
    def publish(phase, next_at=None, *, force=True):
        nonlocal last_publish
        if not force and monotonic()-last_publish < HEARTBEAT_SECONDS:
            return
        atomic_json(path, status_record(engine, phase=phase, now=clock(), start=started,
                                      cycles=count, elapsed=elapsed, next_at=next_at))
        last_publish = monotonic()
    try:
        while not stop.is_set() and (cycles is None or count < cycles):
            publish('executing', force=False)
            t0 = monotonic()
            outcome = engine.cycle()
            elapsed = max(0.0, monotonic()-t0); count += 1
            print(f'[cycle {outcome.tick}] {outcome.activity}', flush=True)
            phase, delay = pause_for(outcome.activity, engine.cfg.interval_seconds, clock())
            if stop.is_set():
                break
            if phase == 'completed' or (cycles is not None and (count >= cycles or phase.endswith('_pause'))):
                publish('completed')
                return 0
            if phase == 'idle' and 'retry deadline' in outcome.activity:
                retry = engine.store.db.execute("SELECT MIN(ready_at) FROM tasks WHERE state='retry' AND ready_at>?",(clock(),)).fetchone()[0]
                if retry is not None:
                    delay = max(delay,min(30.0,max(1.0,retry-clock())))
            if cycles is not None and phase == 'running' and engine.cfg.interval_seconds == 0:
                continue
            deadline = monotonic() + delay
            next_at = clock() + delay
            publish(phase, next_at, force=phase != 'running')
            while not stop.is_set():
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                if wait(min(remaining, HEARTBEAT_SECONDS)) or stop.is_set():
                    break
                # UTC budgets follow wall time, even after clock correction.
                if phase == 'daily_pause' and clock() >= next_at:
                    break
                if deadline > monotonic():
                    publish(phase, next_at)
        publish('stopped' if stop.is_set() else 'completed')
        return 0
    except BaseException:
        # Do not publish exception strings (they can contain provider secrets).
        try:
            publish('failed')
        except Exception:
            pass
        raise


def read_status(home: Path, *, now: float | None = None, stale_seconds: float = 120.0) -> dict:
    """Read only, without creating or migrating a habitat; heartbeat != proof of health."""
    if type(stale_seconds) not in (int,float) or not math.isfinite(stale_seconds) or stale_seconds < 1:
        raise ValueError('stale threshold must be finite and positive')
    now = time.time() if now is None else now
    path = home / HEARTBEAT
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_NONBLOCK',0))
        with os.fdopen(fd,'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('heartbeat is not a regular file')
            raw = stream.read(MAX_STATUS_BYTES + 1)
        if len(raw) > MAX_STATUS_BYTES:
            raise ValueError('oversized heartbeat')
        def reject_constant(value):
            raise ValueError('nonfinite JSON value')
        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError('duplicate heartbeat key')
                result[key] = value
            return result
        status = json.loads(raw,parse_constant=reject_constant,object_pairs_hook=unique_object)
        if not isinstance(status, dict) or type(status.get('schema')) is not int or status.get('schema') != 1:
            raise ValueError('invalid heartbeat schema')
        stamp = status['heartbeat_epoch']; phase = status['phase']
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp > now + 5:
            raise ValueError('invalid heartbeat timestamp')
        if phase not in ('executing','running','idle','daily_pause','storage_pause','capability_pause','operator_pause','completed','stopped','failed'):
            raise ValueError('invalid heartbeat phase')
        # Reject nonfinite overflow from JSON exponents as well as NaN literals.
        json.dumps(status,allow_nan=False)
        for key in ('disk_free_bytes','disk_reserve_bytes','goals','goals_today','daily_limit','cycles'):
            if type(status.get(key)) is not int or status[key]<0:
                raise ValueError('invalid heartbeat counter')
        lifetime = status.get('lifetime_limit')
        if lifetime is not None and (type(lifetime) is not int or lifetime < 1):
            raise ValueError('invalid lifetime limit')
        admission=status.get('admission_control',{'paused':False,'valid':True})
        if (type(admission) is not dict or set(admission)!={'paused','valid'} or
            any(type(v) is not bool for v in admission.values()) or (not admission['valid'] and not admission['paused'])):
            raise ValueError('invalid admission control state')
        age = max(0.0, now - stamp)
        fresh = age <= stale_seconds
        alive = fresh and phase not in ('completed','stopped','failed')
        ready = (alive and phase in ('executing','running') and status['disk_free_bytes'] >= status['disk_reserve_bytes']
                 and not admission['paused']
                 and status['goals_today'] < status['daily_limit']
                 and (status.get('lifetime_limit') is None or status['goals'] < status['lifetime_limit']))
        return {'health': 'active' if alive else ('stale' if not fresh else phase),
                'ready_for_research': ready, 'heartbeat_age_seconds': age, 'status': status}
    except (OSError, ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return {'health': 'unknown', 'ready_for_research': False, 'status': None}


def dashboard(home: Path) -> str:
    """Standalone local HTML snapshot, no network, scripts, or user-controlled markup."""
    report = read_status(home)
    status = report['status'] or {}
    rows = [('Health', report['health']), ('Ready for research', report['ready_for_research']),
            ('Version', status.get('version','unknown')), ('Phase', status.get('phase','unknown')),
            ('Cycles in process', status.get('cycles',0)), ('Total goals', status.get('goals',0)),
            ('Daily goals', status.get('goals_today',0)), ('Daily goal limit', status.get('daily_limit',0)),
            ('Cycle seconds', status.get('cycle_seconds',0)), ('Peak RSS bytes', status.get('peak_rss_bytes')), ('Process CPU seconds',status.get('process_cpu_seconds',0)), ('Disk free bytes', status.get('disk_free_bytes',0)),
            ('Sandbox ready', status.get('sandbox_ready',False)),
            ('Admission control',status.get('admission_control',{})),('Research portfolio',status.get('portfolio')),
            ('Resource observations',status.get('resource_observations'))]
    rows.append(('Enabled expansion labs',', '.join(status.get('enabled_labs',[])) if isinstance(status.get('enabled_labs'),list) and all(isinstance(x,str) for x in status['enabled_labs']) else 'unknown'))
    for key in ('goal_states','tasks','quota','family_counts','checked_method_counts','director_records'):
        values = status.get(key,{})
        if isinstance(values,dict):
            rows.extend((key+' / '+str(k),v) for k,v in sorted(values.items()) if k != 'models')
    models = status.get('quota',{}).get('models',{}) if isinstance(status.get('quota'),dict) else {}
    if isinstance(models,dict):
        for model, values in sorted(models.items()):
            if isinstance(values,dict):
                rows.extend((str(model)+' / '+str(k),v) for k,v in sorted(values.items()))
    body = ''.join(f'<tr><th>{html.escape(str(k))}</th><td>{html.escape(str(v))}</td></tr>' for k,v in rows)
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>AUTOGENESIS operations</title><style>body{font:16px system-ui;max-width:760px;margin:2rem auto;padding:1rem;background:#111827;color:#e5e7eb}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:.6rem;border-bottom:1px solid #374151}td{font-variant-numeric:tabular-nums}p{color:#9ca3af}</style>'
            '<h1>AUTOGENESIS operations</h1><p>Local snapshot. Heartbeat is advisory; use audit for evidence integrity. Regenerate to refresh.</p><table>'+body+'</table></html>\n')


def restore_snapshot(source: Path, destination: Path) -> Path:
    """Restore only a verified archive to a new directory, without modifying the source."""
    from .habitat import verify_snapshot, snapshot_files
    source, destination = source.resolve(), destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('restore destination must not exist')
    if source == destination.resolve() or source in destination.resolve().parents:
        raise ValueError('restore destination must be outside source')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.restore-', dir=destination.parent) as temp:
        stage = Path(temp)/'snapshot'; stage.mkdir()
        for file in snapshot_files(source):
            relative = file.relative_to(source)
            if relative.as_posix() not in ('state.sqlite3','manifest.json','research-control.json') and (len(relative.parts)<2 or relative.parts[0] not in ('artifacts','reports')):
                raise ValueError('unexpected archive file')
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
        ok, reason = verify_snapshot(stage)
        if not ok:
            raise ValueError('snapshot verification failed: '+reason)
        # Keep the archive unchanged; publish a complete working copy in one
        # same-filesystem directory rename (Linux deployment target).
        (stage/'manifest.json').unlink()
        destination.mkdir()
        try:
            os.replace(stage,destination)
        except BaseException:
            try:destination.rmdir()
            except OSError:pass
            raise
    return destination


def serve_dashboard(home: Path, port: int = 8765) -> None:
    """Loopback-only monitor; never serves files, mutates state, or accepts commands."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('dashboard port must be 1..65535')
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(3)
        def log_message(self, *_):
            pass
        def do_GET(self):
            self.respond(True)
        def do_HEAD(self):
            self.respond(False)
        def respond(self, send_body):
            host = self.headers.get('Host','')
            if host not in (f'127.0.0.1:{port}',f'localhost:{port}'):
                self.send_error(403); return
            if self.path == '/':
                content = dashboard(home).replace('<title>', '<meta http-equiv="refresh" content="15"><title>',1).encode()
                mime = 'text/html; charset=utf-8'
            elif self.path == '/status.json':
                content = json.dumps(read_status(home),allow_nan=False).encode()
                mime = 'application/json'
            else:
                self.send_error(404); return
            self.send_response(200)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(content)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.end_headers()
            if send_body:
                self.wfile.write(content)
    with HTTPServer(('127.0.0.1',port),Handler) as server:
        print(f'Dashboard: http://127.0.0.1:{port}',flush=True)
        server.serve_forever()
