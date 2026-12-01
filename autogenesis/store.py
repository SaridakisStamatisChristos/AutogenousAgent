"""SQLite persistent state and append-only, hash-linked event ledger."""
from __future__ import annotations
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def fingerprint(family: str, parameters: dict) -> str:
    return hashlib.sha256(canon({'family': family, 'parameters': parameters}).encode()).hexdigest()


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), timeout=10)
        self.db.row_factory = sqlite3.Row
        self._savepoint_counter = 0
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA foreign_keys=ON')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL, role TEXT NOT NULL,
                parent_id INTEGER REFERENCES agents(id),
                born_tick INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active'
            );
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fingerprint TEXT NOT NULL UNIQUE,
                family TEXT NOT NULL, domain TEXT NOT NULL,
                title TEXT NOT NULL, hypothesis TEXT NOT NULL,
                parameters_json TEXT NOT NULL,
                status TEXT NOT NULL, created_tick INTEGER NOT NULL,
                agent_id INTEGER NOT NULL REFERENCES agents(id),
                result_json TEXT, verification_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                time TEXT NOT NULL, tick INTEGER NOT NULL,
                type TEXT NOT NULL, agent_id INTEGER, goal_id INTEGER,
                data_json TEXT NOT NULL, prev_hash TEXT NOT NULL,
                hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS inference_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                created_epoch REAL NOT NULL,
                day_bucket TEXT NOT NULL,
                reserved_tokens INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'reserved',
                error_class TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_inference_day ON inference_attempts(provider,day_bucket);
            CREATE INDEX IF NOT EXISTS ix_inference_minute ON inference_attempts(provider,created_epoch);
            CREATE INDEX IF NOT EXISTS ix_goals_status ON goals(status, id);
            CREATE INDEX IF NOT EXISTS ix_goals_family ON goals(family);
        ''')
        self.db.commit()
        try:
            self._initialize_integrity()
            from .scheduler import Scheduler
            self.scheduler = Scheduler(self)
            if self.scheduler is not None:
                from .knowledge import Knowledge
                self.knowledge = Knowledge(self)
                from .director import available
                self.director_active = available(self)
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def atomic(self, *, write=True):
        owner = not self.db.in_transaction
        self._savepoint_counter += 1
        savepoint = f'ag_atomic_{self._savepoint_counter}'
        if owner:
            self.db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        else:
            self.db.execute('SAVEPOINT '+savepoint)
        try:
            yield
            if owner:
                self.db.commit()
            else:
                self.db.execute('RELEASE '+savepoint)
        except BaseException:
            if owner:
                self.db.rollback()
            else:
                self.db.execute('ROLLBACK TO '+savepoint)
                self.db.execute('RELEASE '+savepoint)
            raise

    def _initialize_integrity(self):
        # Legacy ledgers have no externally authenticated head or state snapshots.
        # Check their chain, then seal the existing state exactly once.
        with self.atomic():
            self.db.execute('CREATE TABLE IF NOT EXISTS integrity_head (id INTEGER PRIMARY KEY CHECK(id=1), seq INTEGER NOT NULL, hash TEXT NOT NULL)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_events_goal_seal ON events(goal_id,type,seq)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_events_agent_seal ON events(agent_id,type,seq)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_events_tick ON events(tick)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_events_type_seq ON events(type,seq)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_goals_created ON goals(created_at)')
            self.db.execute('CREATE INDEX IF NOT EXISTS ix_goals_created_tick ON goals(created_tick,id)')
            self.db.execute("CREATE INDEX IF NOT EXISTS ix_pending_noncoding ON goals(id) WHERE status='needs_verification' AND family!='code_challenge'")
            if self.db.execute('SELECT 1 FROM integrity_head WHERE id=1').fetchone():
                return
            if self.db.execute('PRAGMA user_version').fetchone()[0] != 0:
                raise RuntimeError('integrity anchor missing from initialized habitat')
            if self.db.execute("SELECT 1 FROM events WHERE type='state_snapshot' LIMIT 1").fetchone():
                raise RuntimeError('integrity anchor missing from sealed habitat')
            ok, reason = self._audit_chain()
            if not ok:
                raise RuntimeError(reason)
            last = self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
            self.db.execute('INSERT INTO integrity_head VALUES(1,?,?)',tuple(last) if last else (0,'GENESIS'))
            tick = self.latest_tick()
            self.event(tick,'integrity_baseline',{'schema':1,'legacy_chain_checked':True})
            self.db.execute('PRAGMA user_version=1')
            self._initialize_counters()
            for table in ('agents','goals'):
                for row in self.db.execute(f'SELECT id FROM {table} ORDER BY id'):
                    self._seal(table,row['id'],tick)

    def _initialize_counters(self):
        # One-time migration; each counter update shares the goal transaction.
        self.db.execute('CREATE TABLE goal_counters (kind TEXT NOT NULL, label TEXT NOT NULL, n INTEGER NOT NULL CHECK(n>=0), PRIMARY KEY(kind,label))')
        self.db.execute("INSERT INTO goal_counters VALUES('total','all',(SELECT COUNT(*) FROM goals))")
        for kind in ('status','family'):
            self.db.execute(f"INSERT INTO goal_counters SELECT '{kind}',{kind},COUNT(*) FROM goals GROUP BY {kind}")
        self.db.execute("""CREATE TRIGGER count_goal_insert AFTER INSERT ON goals BEGIN
            UPDATE goal_counters SET n=n+1 WHERE kind='total' AND label='all';
            INSERT INTO goal_counters VALUES('status',NEW.status,1) ON CONFLICT(kind,label) DO UPDATE SET n=n+1;
            INSERT INTO goal_counters VALUES('family',NEW.family,1) ON CONFLICT(kind,label) DO UPDATE SET n=n+1;
            END""")
        self.db.execute("""CREATE TRIGGER count_goal_delete AFTER DELETE ON goals BEGIN
            UPDATE goal_counters SET n=n-1 WHERE kind='total' AND label='all';
            UPDATE goal_counters SET n=n-1 WHERE kind='status' AND label=OLD.status;
            UPDATE goal_counters SET n=n-1 WHERE kind='family' AND label=OLD.family;
            END""")
        self.db.execute("""CREATE TRIGGER count_goal_update AFTER UPDATE OF status,family ON goals BEGIN
            UPDATE goal_counters SET n=n-1 WHERE kind='status' AND label=OLD.status;
            UPDATE goal_counters SET n=n-1 WHERE kind='family' AND label=OLD.family;
            INSERT INTO goal_counters VALUES('status',NEW.status,1) ON CONFLICT(kind,label) DO UPDATE SET n=n+1;
            INSERT INTO goal_counters VALUES('family',NEW.family,1) ON CONFLICT(kind,label) DO UPDATE SET n=n+1;
            END""")

    def _seal(self, table, row_id, tick):
        row = self.db.execute(f'SELECT * FROM {table} WHERE id=?',(row_id,)).fetchone()
        if row is None:
            raise ValueError('unknown state row')
        digest = hashlib.sha256(canon(dict(row)).encode()).hexdigest()
        self.event(tick,'state_snapshot',{'table':table,'sha256':digest},
                   **({'goal_id':row_id} if table=='goals' else {'agent_id':row_id}))

    def close(self) -> None:
        self.db.close()

    def event(self, tick: int, kind: str, data: dict, *, agent_id: int | None = None,
              goal_id: int | None = None) -> None:
        with self.atomic():
            now = datetime.now(timezone.utc).isoformat()
            head = self.db.execute('SELECT seq,hash FROM integrity_head WHERE id=1').fetchone()
            last = self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
            if head is None or tuple(head) != (tuple(last) if last else (0,'GENESIS')):
                raise RuntimeError('ledger head mismatch; refusing append')
            payload = dict(time=now,tick=tick,type=kind,agent_id=agent_id,
                           goal_id=goal_id,data_json=canon(data),prev_hash=head['hash'])
            digest = hashlib.sha256(canon(payload).encode()).hexdigest()
            cur = self.db.execute('INSERT INTO events(time,tick,type,agent_id,goal_id,data_json,prev_hash,hash) VALUES(:time,:tick,:type,:agent_id,:goal_id,:data_json,:prev_hash,:hash)',{**payload,'hash':digest})
            self.db.execute('UPDATE integrity_head SET seq=?,hash=? WHERE id=1',(cur.lastrowid,digest))

    def _audit_chain(self) -> tuple[bool, str]:
        prev = 'GENESIS'
        count = 0
        for row in self.db.execute('SELECT * FROM events ORDER BY seq'):
            count += 1
            payload = {key: row[key] for key in ('time','tick','type','agent_id','goal_id','data_json','prev_hash')}
            digest = hashlib.sha256(canon(payload).encode('utf-8')).hexdigest()
            if count != row['seq'] or prev != row['prev_hash'] or digest != row['hash']:
                return False, f'ledger corruption detected at sequence {row["seq"]}'
            prev = row['hash']
        return True, f'{count} event records linked and valid'

    def _valid_seal(self, table, row):
        key = 'goal_id' if table=='goals' else 'agent_id'
        seal = self.db.execute(f"SELECT data_json FROM events WHERE {key}=? AND type='state_snapshot' ORDER BY seq DESC LIMIT 1",(row['id'],)).fetchone()
        expected = {'table':table,'sha256':hashlib.sha256(canon(dict(row)).encode()).hexdigest()}
        return seal is not None and json.loads(seal[0])==expected

    def _checked_row(self, table, row):
        if row is not None and not self._valid_seal(table,row):
            raise RuntimeError(f'{table} state mismatch at {row["id"]}')
        return row

    def audit(self) -> tuple[bool, str]:
        with self.atomic(write=False):
            ok, message = self._audit_chain()
            if not ok:
                return ok, message
            head = self.db.execute('SELECT seq,hash FROM integrity_head WHERE id=1').fetchone()
            last = self.db.execute('SELECT seq,hash FROM events ORDER BY seq DESC LIMIT 1').fetchone()
            if head is None or tuple(head) != (tuple(last) if last else (0,'GENESIS')):
                return False,'ledger head mismatch'
            for table,key in (('goals','goal_id'),('agents','agent_id')):
                for row in self.db.execute(f'SELECT * FROM {table}'):
                    if not self._valid_seal(table,row):
                        return False,f'{table} state mismatch at {row["id"]}'
                missing = self.db.execute(f"SELECT 1 FROM events e WHERE e.type='state_snapshot' AND e.{key} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM {table} s WHERE s.id=e.{key}) LIMIT 1").fetchone()
                if missing:
                    return False,f'{table} state row missing'
            expected = {('total','all'):self.db.execute('SELECT COUNT(*) FROM goals').fetchone()[0]}
            for kind in ('status','family'):
                expected.update({(kind,r[0]):r[1] for r in self.db.execute(f'SELECT {kind},COUNT(*) FROM goals GROUP BY {kind}')})
            actual = {(r[0],r[1]):r[2] for r in self.db.execute('SELECT kind,label,n FROM goal_counters') if r[2] or r[0]=='total'}
            if actual != expected:
                return False,'goal counter mismatch'
            if hasattr(self,'scheduler'):
                ok,reason=self.scheduler.audit()
                if not ok:
                    return False,reason
                message += '; '+reason
                from .cognition import audit_journal
                ok,reason=audit_journal(self)
                if not ok:
                    return False,reason
                message += '; '+reason
            if hasattr(self,'knowledge'):
                ok,reason=self.knowledge.audit()
                if not ok:
                    return False,reason
                message += '; '+reason
            if hasattr(self,'scheduler'):
                from .invention import audit as audit_invention
                ok,reason=audit_invention(self)
                if not ok:return False,reason
                message += '; '+reason
            if hasattr(self,'knowledge'):
                from .director import audit as audit_director
                ok,reason=audit_director(self)
                if not ok:return False,reason
                if reason!='director unused':message+='; '+reason
            if hasattr(self,'scheduler'):
                from .invention_artifacts import audit_exports
                ok,reason=audit_exports(self)
                if not ok:return False,reason
                if not reason.startswith('0 '):message+='; '+reason
            if hasattr(self,'scheduler'):
                from .lab_synthesis import audit as audit_synthesis
                ok,reason=audit_synthesis(self)
                if not ok:return False,reason
                if not reason.startswith('0 '):message+='; '+reason
            from .frontier import audit as audit_frontier
            ok,reason=audit_frontier(self)
            if not ok:return False,reason
            if reason!='frontier unused':message+='; '+reason
            from .synthesis_store import audit as audit_synthesis_n
            ok,reason=audit_synthesis_n(self)
            if not ok:return False,reason
            if reason!='synthesis unused':message+='; '+reason
            from .hardware_evidence import audit as audit_hardware
            ok,reason=audit_hardware(self)
            if not ok:return False,reason
            if reason!='hardware unused':message+='; '+reason
            from .math_store import audit as audit_math
            ok,reason=audit_math(self)
            if not ok:return False,reason
            if reason!='math unused':message+='; '+reason
            from .lab_evolution import audit as audit_evolution
            ok,reason=audit_evolution(self)
            if not ok:return False,reason
            if reason!='lab evolution unused':message+='; '+reason
            from .literature import audit as audit_literature
            ok,reason=audit_literature(self)
            if not ok:return False,reason
            if reason!='literature unused':message+='; '+reason
            from .distributed import audit as audit_distributed
            ok,reason=audit_distributed(self)
            if not ok:return False,reason
            if reason!='distributed unused':message+='; '+reason
            from .transfer import audit as audit_transfer
            ok,reason=audit_transfer(self)
            if not ok:return False,reason
            if reason!='transfer unused':message+='; '+reason
            return True,message+'; state seals and counters valid'

    def agent(self, name: str, role: str, tick: int, parent_id: int | None = None) -> int:
        with self.atomic():
            cur = self.db.execute('INSERT INTO agents(name,role,parent_id,born_tick) VALUES(?,?,?,?)',(name,role,parent_id,tick))
            result = int(cur.lastrowid)
            self.event(tick,'agent_born',{'name':name,'role':role,'parent':parent_id},agent_id=result)
            self._seal('agents',result,tick)
            return result

    def agents(self) -> list[sqlite3.Row]:
        with self.atomic(write=False):
            return [self._checked_row('agents',row) for row in self.db.execute("SELECT * FROM agents WHERE status='active' ORDER BY id")]

    def has_role(self, role: str) -> bool:
        return any(a['role'] == role for a in self.agents())

    def role_id(self, role: str) -> int | None:
        for agent in self.agents():
            if agent['role'] == role:
                return int(agent['id'])
        return None

    def add_goal(self, tick: int, agent_id: int, candidate: dict) -> int:
        now = datetime.now(timezone.utc).isoformat()
        fp = fingerprint(candidate['family'], candidate['parameters'])
        with self.atomic():
            cur = self.db.execute("INSERT INTO goals(fingerprint,family,domain,title,hypothesis,parameters_json,status,created_tick,agent_id,created_at) VALUES(?,?,?,?,?,?,'proposed',?,?,?)",(fp,candidate['family'],candidate['domain'],candidate['title'],candidate['hypothesis'],canon(candidate['parameters']),tick,agent_id,now))
            goal_id = int(cur.lastrowid)
            self.event(tick,'goal_self_generated',candidate,agent_id=agent_id,goal_id=goal_id)
            self._seal('goals',goal_id,tick)
            return goal_id

    def exists(self, family: str, parameters: dict) -> bool:
        return self.db.execute('SELECT 1 FROM goals WHERE fingerprint=?',
                               (fingerprint(family, parameters),)).fetchone() is not None

    def count(self, status: str | None = None) -> int:
        kind,label = ('total','all') if status is None else ('status',status)
        row = self.db.execute('SELECT n FROM goal_counters WHERE kind=? AND label=?',(kind,label)).fetchone()
        return int(row[0]) if row else 0

    def budget_count(self) -> int:
        from .frontier import counts
        from .lab_evolution import count
        return self.count()+counts(self)+count(self)

    def budget_today_count(self) -> int:
        from .frontier import counts
        from .lab_evolution import count
        return self.today_count()+counts(self,today=True)+count(self,today=True)

    def budget_family_counts(self) -> dict[str,int]:
        from .frontier import family_counts
        from .lab_evolution import count
        result=family_counts(self);n=count(self)
        if n:result['composed_lab']=result.get('composed_lab',0)+n
        return result

    def counts_by_family(self) -> dict[str, int]:
        return {r['label']:int(r['n']) for r in self.db.execute("SELECT label,n FROM goal_counters WHERE kind='family' AND n>0")}

    def pending(self, *, skip_coding=False) -> sqlite3.Row | None:
        with self.atomic(write=False):
            sql = "SELECT * FROM goals WHERE status='needs_verification'"
            if skip_coding:
                sql += " AND family!='code_challenge'"
            return self._checked_row('goals',self.db.execute(sql+' ORDER BY id LIMIT 1').fetchone())

    def latest(self, limit: int = 10) -> list[sqlite3.Row]:
        with self.atomic(write=False):
            return [self._checked_row('goals',r) for r in self.db.execute('SELECT * FROM goals ORDER BY id DESC LIMIT ?',(limit,))]

    def verified(self, limit: int = 100) -> list[sqlite3.Row]:
        with self.atomic(write=False):
            return [self._checked_row('goals',r) for r in self.db.execute("SELECT * FROM goals WHERE status='verified' ORDER BY id DESC LIMIT ?",(limit,))]

    def update_goal(self, goal_id: int, status: str, *, result: dict | None = None,
                    verification: dict | None = None) -> None:
        with self.atomic():
            row = self.db.execute('SELECT * FROM goals WHERE id=?',(goal_id,)).fetchone()
            if row is None:
                raise ValueError('unknown goal')
            self._checked_row('goals',row)
            if hasattr(self,'knowledge'):
                self.knowledge.check_goal(row)
            if status not in ('proposed','running','needs_verification','verified','evidence_checked','rejected','blocked'):
                raise ValueError('unknown goal status')
            self.db.execute('UPDATE goals SET status=?,result_json=COALESCE(?,result_json),verification_json=COALESCE(?,verification_json) WHERE id=?',
                            (status,canon(result) if result is not None else None,canon(verification) if verification is not None else None,goal_id))
            self._seal('goals',goal_id,self.latest_tick())
            if hasattr(self,'knowledge'):
                self.knowledge.refresh(self.db.execute('SELECT * FROM goals WHERE id=?',(goal_id,)).fetchone())
                if getattr(self,'director_active',False) and status in ('verified','evidence_checked','rejected','blocked'):
                    from .director import observe
                    observe(self,goal_id)

    def today_count(self) -> int:
        day = datetime.now(timezone.utc).date().isoformat()
        return int(self.db.execute('SELECT COUNT(*) FROM goals WHERE created_at>=? AND created_at<?',(day,day+'T~')).fetchone()[0])

    def latest_tick(self) -> int:
        r = self.db.execute('SELECT MAX(tick) FROM events').fetchone()[0]
        return int(r) if r is not None else 0

    def reserve_inference(self, *, provider: str, model: str, now: float, day_bucket: str,
                          reserved_tokens: int, day_limit: int, minute_limit: int,
                          day_token_limit: int, minute_token_limit: int) -> tuple[int | None,str]:
        """Persist attempts BEFORE I/O; unknown/failed calls remain charged to local caps."""
        if reserved_tokens <= 0 or now <= 0:
            raise ValueError('invalid reservation')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            d = self.db.execute('''SELECT COUNT(*) n, COALESCE(SUM(reserved_tokens),0) t
                  FROM inference_attempts WHERE provider=? AND day_bucket=?''',
                  (provider,day_bucket)).fetchone()
            m = self.db.execute('''SELECT COUNT(*) n, COALESCE(SUM(reserved_tokens),0) t
                  FROM inference_attempts WHERE provider=? AND created_epoch>?''',
                  (provider,now-60)).fetchone()
            if d['n'] >= day_limit: why = 'daily_requests'
            elif m['n'] >= minute_limit: why = 'minute_requests'
            elif d['t']+reserved_tokens > day_token_limit: why = 'daily_tokens'
            elif m['t']+reserved_tokens > minute_token_limit: why = 'minute_tokens'
            else: why = ''
            if why:
                self.db.rollback()
                return None,why
            row = self.db.execute('''INSERT INTO inference_attempts
                (provider,model,created_epoch,day_bucket,reserved_tokens)
                VALUES(?,?,?,?,?)''', (provider,model,now,day_bucket,reserved_tokens))
            self.db.commit()
            return int(row.lastrowid),''
        except BaseException:
            self.db.rollback()
            raise

    def finish_inference(self, attempt_id: int, state: str, error_class: str = '') -> None:
        if state not in ('success','failed'):
            raise ValueError('unsupported terminal inference state')
        self.db.execute('''UPDATE inference_attempts SET state=?,error_class=?
                        WHERE id=? AND state='reserved' ''',
                        (state,error_class[:80],attempt_id))
        self.db.commit()

    def inference_usage(self, provider: str, day: str) -> dict:
        row = self.db.execute('''SELECT COUNT(*) n,COALESCE(SUM(reserved_tokens),0) t
                FROM inference_attempts WHERE provider=? AND day_bucket=?''',
                (provider,day)).fetchone()
        return {'attempts':int(row['n']), 'reserved_tokens':int(row['t'])}

    def reserve_external_lookup(self,provider:str,now:float,*,day_limit:int=20,
                                minute_limit:int=2,with_id:bool=False) -> tuple[bool|int|None,str]:
        """Durably reserve optional bibliography lookups BEFORE network I/O.

        The default legacy result is unchanged; with_id returns the exact
        committed reservation identity or None, for R's sealed journal.
        """
        if type(with_id) is not bool:raise ValueError('invalid reservation identity option')
        if provider!='openalex' or now<=0 or day_limit<1 or minute_limit<1:
            raise ValueError('invalid external lookup reservation')
        day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
        self.db.execute('''CREATE TABLE IF NOT EXISTS external_lookups (
             id INTEGER PRIMARY KEY AUTOINCREMENT,provider TEXT NOT NULL,
             created_epoch REAL NOT NULL,utc_day TEXT NOT NULL)''')
        self.db.execute('CREATE INDEX IF NOT EXISTS external_lookup_day ON external_lookups(provider,utc_day)')
        self.db.execute('CREATE INDEX IF NOT EXISTS external_lookup_minute ON external_lookups(provider,created_epoch)')
        self.db.commit()
        self.db.execute('BEGIN IMMEDIATE')
        try:
            n=self.db.execute('SELECT COUNT(*) FROM external_lookups WHERE provider=? AND utc_day=?',
                              (provider,day)).fetchone()[0]
            m=self.db.execute('SELECT COUNT(*) FROM external_lookups WHERE provider=? AND created_epoch>?',
                              (provider,now-60)).fetchone()[0]
            if n>=day_limit or m>=minute_limit:
                self.db.rollback()
                return (None if with_id else False),'daily_quota' if n>=day_limit else 'minute_quota'
            cur=self.db.execute('INSERT INTO external_lookups(provider,created_epoch,utc_day) VALUES(?,?,?)',
                            (provider,now,day))
            reservation_id=int(cur.lastrowid)
            self.db.commit()
            return (reservation_id if with_id else True),'reserved'
        except BaseException:
            self.db.rollback()
            raise

    # v0.3 Gemini fleet ledger, isolated from legacy v0.2 single-model caps.
    # Configure one shared SQLite habitat for all processes using the SAME Google project.
    def fleet_initialize(self) -> None:
        # Additive, transactional migration; existing reservations are never refunded.
        with self.atomic():
            self.db.execute('''CREATE TABLE IF NOT EXISTS fleet_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project TEXT NOT NULL, model TEXT NOT NULL,
                created_epoch REAL NOT NULL, pacific_day TEXT NOT NULL,
                reserved_tokens INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'reserved',
                error_class TEXT NOT NULL DEFAULT '', http_status INTEGER NOT NULL DEFAULT 0
            )''')
            self.db.execute('CREATE INDEX IF NOT EXISTS fleet_day ON fleet_requests(project,pacific_day,model)')
            self.db.execute('CREATE INDEX IF NOT EXISTS fleet_time ON fleet_requests(project,created_epoch,model)')
            self.db.execute('''CREATE TABLE IF NOT EXISTS fleet_cooldowns (
                project TEXT NOT NULL, model TEXT NOT NULL,
                until_epoch REAL NOT NULL, reason TEXT NOT NULL,
                PRIMARY KEY (project,model)
            )''')
            columns={r['name'] for r in self.db.execute('PRAGMA table_info(fleet_requests)')}
            if 'input_reserved_tokens' not in columns:
                self.db.execute('ALTER TABLE fleet_requests ADD COLUMN input_reserved_tokens INTEGER')
            if 'output_reserved_tokens' not in columns:
                self.db.execute('ALTER TABLE fleet_requests ADD COLUMN output_reserved_tokens INTEGER')
            if 'task_label' not in columns:
                self.db.execute("ALTER TABLE fleet_requests ADD COLUMN task_label TEXT NOT NULL DEFAULT 'legacy'")
            self.db.execute('CREATE INDEX IF NOT EXISTS fleet_task_history ON fleet_requests(project,model,task_label,id DESC)')
            # Historical combined reservations remain conservatively charged as input.
            self.db.execute("UPDATE fleet_requests SET input_reserved_tokens=reserved_tokens, output_reserved_tokens=0 WHERE input_reserved_tokens IS NULL")

    def fleet_usage(self, project: str, model: str | None, now: float, day: str) -> dict:
        clause = 'AND model=?' if model is not None else ''
        params = (project,model) if model is not None else (project,)
        d = self.db.execute(f"""SELECT COUNT(*) n,
                   COALESCE(SUM(COALESCE(input_reserved_tokens,reserved_tokens)),0) inp,
                   COALESCE(SUM(COALESCE(output_reserved_tokens,0)),0) out
              FROM fleet_requests WHERE project=? {clause} AND pacific_day=?""",
              (*params,day)).fetchone()
        m = self.db.execute(f"""SELECT COUNT(*) n,
                   COALESCE(SUM(COALESCE(input_reserved_tokens,reserved_tokens)),0) inp,
                   COALESCE(SUM(COALESCE(output_reserved_tokens,0)),0) out
              FROM fleet_requests WHERE project=? {clause} AND created_epoch>? AND created_epoch<=?""",
              (*params,now-60,now)).fetchone()
        return {'day_requests':int(d['n']), 'day_tokens':int(d['inp'])+int(d['out']),
                'minute_requests':int(m['n']), 'minute_tokens':int(m['inp'])+int(m['out']),
                'day_input_tokens':int(d['inp']), 'day_output_tokens':int(d['out']),
                'minute_input_tokens':int(m['inp']), 'minute_output_tokens':int(m['out'])}

    def fleet_reserve(self, settings, model, *, now:float,
                      reserved_tokens:int|None=None,input_tokens:int|None=None,
                      output_tokens:int|None=None,task_label:str='legacy') -> tuple[int | None,str]:
        from .fleet import effective
        from .inference import pacific_day
        if input_tokens is None and output_tokens is None:
            # Legacy compatibility: old caller combined all tokens; reserve
            # those as input to avoid a falsely permissive quota migration.
            input_tokens=reserved_tokens
            output_tokens=0
        if (type(input_tokens) is not int or type(output_tokens) is not int or
            input_tokens < 1 or output_tokens < 0 or now <= 0):
            raise ValueError('invalid quota reservation')
        if task_label not in ('legacy','cognitive_plan','cognitive_review','invention_seed','lab_proposal'):
            raise ValueError('invalid fleet task label')
        total=input_tokens+output_tokens
        self.db.execute('BEGIN IMMEDIATE')
        try:
            day=pacific_day(now)
            own=self.fleet_usage(settings.project,model.id,now,day)
            aggregate=self.fleet_usage(settings.project,None,now,day)
            checks = (
                ('model_rpd',own['day_requests']+1,effective(model.rpd,settings.safety_fraction)),
                ('model_rpm',own['minute_requests']+1,effective(model.rpm,settings.safety_fraction)),
                ('model_tpm',own['minute_input_tokens']+input_tokens,effective(model.tpm,settings.safety_fraction)),
                ('project_rpd',aggregate['day_requests']+1,effective(settings.project_rpd,settings.safety_fraction)),
                ('project_rpm',aggregate['minute_requests']+1,effective(settings.project_rpm,settings.safety_fraction)),
                ('project_tpm',aggregate['minute_input_tokens']+input_tokens,effective(settings.project_tpm,settings.safety_fraction)),
                ('local_output_tpm',aggregate['minute_output_tokens']+output_tokens,
                    effective(settings.project_output_tpm,settings.safety_fraction)),
            )
            for name,used,cap in checks:
                if used>cap:
                    self.db.rollback()
                    return None,name
            cooldown=self.fleet_cooldown(settings.project,model.id)
            if cooldown>now:
                self.db.rollback()
                return None,'cooldown'
            cursor=self.db.execute("""INSERT INTO fleet_requests(project,model,created_epoch,
                      pacific_day,reserved_tokens,input_reserved_tokens,output_reserved_tokens,task_label)
                      VALUES (?,?,?,?,?,?,?,?)""",
                      (settings.project,model.id,now,day,total,input_tokens,output_tokens,task_label))
            self.db.commit()
            return int(cursor.lastrowid),''
        except BaseException:
            self.db.rollback()
            raise

    def fleet_task_reliability(self, project: str, model: str, task_label: str) -> float:
        """Bounded per-role response reliability, not a model intelligence score.

        Unknown reservations are deliberately neither successes nor refunded.
        A symmetric four-sample prior prevents cold-start extremes.
        """
        rows = self.db.execute("""SELECT state FROM fleet_requests
            WHERE project=? AND model=? AND task_label=?
            ORDER BY id DESC LIMIT 32""", (project,model,task_label)).fetchall()
        successes = sum(r[0]=='success' for r in rows)
        failures = sum(r[0]=='failed' for r in rows)
        return (successes+2)/(successes+failures+4)

    def fleet_finish(self,request_id:int,state:str,error_class:str='',http_status:int=0) -> None:
        if state not in ('success','failed'): raise ValueError('invalid fleet request state')
        self.db.execute('''UPDATE fleet_requests SET state=?,error_class=?,http_status=?
               WHERE id=? AND state='reserved' ''',
               (state,error_class[:70],int(http_status),request_id))
        self.db.commit()

    def fleet_cooldown(self,project:str,model:str) -> float:
        row=self.db.execute('SELECT until_epoch FROM fleet_cooldowns WHERE project=? AND model=?',
                            (project,model)).fetchone()
        return float(row[0]) if row else 0.0

    def fleet_set_cooldown(self,project:str,model:str,until_epoch:float,reason:str) -> None:
        self.db.execute('''INSERT INTO fleet_cooldowns(project,model,until_epoch,reason)
                VALUES(?,?,?,?) ON CONFLICT(project,model) DO UPDATE SET
                until_epoch=MAX(until_epoch,excluded.until_epoch),reason=excluded.reason''',
                (project,model,until_epoch,reason[:70]))
        self.db.commit()
