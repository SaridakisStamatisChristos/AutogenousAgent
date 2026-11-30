"""Durable, single-owner task graph. No arbitrary executable tasks or new trust boundary.

Each managed goal has one execute task and one verify task. Dependencies point
strictly backward in task ID order; a prerequisite must succeed, not merely finish.
The habitat owner serializes dispatch; SQLite transactions fence state changes.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .store import Store

ACTIVE = ('queued', 'running', 'retry')
TERMINAL = ('succeeded', 'failed', 'cancelled')
_STAGES = ('execute', 'verify')


@dataclass(frozen=True)
class Task:
    id: int
    goal_id: int
    stage: str
    attempt: int
    max_attempts: int


class Scheduler:
    def __init__(self, store: Store):
        self.store = store
        self.db = store.db
        self._initialize()

    def _initialize(self):
        with self.store.atomic():
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            marker = self.db.execute("SELECT 1 FROM events WHERE type='scheduler_baseline' LIMIT 1").fetchone()
            tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('tasks','task_dependencies')")}
            if version == 2:
                if not marker or tables != {'tasks', 'task_dependencies'}:
                    raise RuntimeError('scheduler schema or baseline missing')
                return
            if version != 1 or marker or tables:
                raise RuntimeError('unexpected scheduler migration state')
            # Existing v0.5 evidence is audited before introducing a new schema.
            ok, reason = self.store.audit()
            if not ok:
                raise RuntimeError(reason)
            self.db.execute('''CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                goal_id INTEGER NOT NULL REFERENCES goals(id),
                stage TEXT NOT NULL CHECK(stage IN ('execute','verify')),
                state TEXT NOT NULL CHECK(state IN ('queued','running','retry','succeeded','failed','cancelled')),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts>=0),
                max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 10),
                ready_at REAL NOT NULL DEFAULT 0 CHECK(ready_at>=0),
                checkpoint_json TEXT,
                reason TEXT NOT NULL DEFAULT '',
                UNIQUE(goal_id,stage), CHECK(attempts<=max_attempts))''')
            self.db.execute('''CREATE TABLE task_dependencies (
                task_id INTEGER NOT NULL REFERENCES tasks(id),
                prerequisite_id INTEGER NOT NULL REFERENCES tasks(id),
                PRIMARY KEY(task_id,prerequisite_id), CHECK(prerequisite_id<task_id))''')
            self.db.execute('CREATE INDEX ix_tasks_dispatch ON tasks(stage,state,ready_at,id)')
            self.db.execute('CREATE INDEX ix_tasks_active ON tasks(id) WHERE state IN (\'queued\',\'running\',\'retry\')')
            self.db.execute('CREATE INDEX ix_task_dependents ON task_dependencies(prerequisite_id,task_id)')
            self.store.event(self.store.latest_tick(),'scheduler_baseline',{'schema':2,'legacy_goals_retained':True})
            self.db.execute('PRAGMA user_version=2')

    def _deps(self, task_id):
        return [r[0] for r in self.db.execute('SELECT prerequisite_id FROM task_dependencies WHERE task_id=? ORDER BY prerequisite_id',(task_id,))]

    def _digest(self, row):
        from .store import canon
        return hashlib.sha256(canon({'task':dict(row),'dependencies':self._deps(row['id'])}).encode()).hexdigest()

    def _row(self, task_id):
        row = self.db.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
        if row is None:
            raise RuntimeError('missing task')
        seal = self.db.execute('SELECT data_json FROM events WHERE goal_id=? AND type=? ORDER BY seq DESC LIMIT 1',
                               (row['goal_id'], 'scheduler_'+row['stage']+'_snapshot')).fetchone()
        if seal is None or json.loads(seal[0]) != {'id':task_id,'sha256':self._digest(row)}:
            raise RuntimeError(f'task state mismatch at {task_id}')
        return row

    def _seal(self, task_id, tick):
        row = self.db.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone()
        self.store.event(tick,'scheduler_'+row['stage']+'_snapshot',{'id':task_id,'sha256':self._digest(row)},goal_id=row['goal_id'])

    def task_for(self, goal_id, stage):
        row = self.db.execute('SELECT id FROM tasks WHERE goal_id=? AND stage=?',(goal_id,stage)).fetchone()
        return self._row(row[0]) if row else None

    def active_count(self):
        return self.db.execute("SELECT COUNT(*) FROM tasks WHERE state IN ('queued','running','retry')").fetchone()[0]

    def active_family(self,family):
        return self.db.execute("SELECT COUNT(*) FROM tasks t JOIN goals g ON g.id=t.goal_id WHERE t.state IN ('queued','running','retry') AND g.family=?",(family,)).fetchone()[0]

    def counts(self):
        return {r[0]:r[1] for r in self.db.execute('SELECT state,COUNT(*) FROM tasks GROUP BY state')}

    def page(self, *, after=0, limit=50, include_terminal=False):
        if type(after) is not int or after<0 or type(limit) is not int or not 1<=limit<=200:
            raise ValueError('task page requires after>=0 and limit 1..200')
        with self.store.atomic(write=False):
            sql='SELECT id FROM tasks WHERE id>?'
            if not include_terminal:
                sql+=" AND state IN ('queued','running','retry')"
            return [{**dict(self._row(r[0])), 'dependencies':self._deps(r[0])}
                    for r in self.db.execute(sql+' ORDER BY id LIMIT ?',(after,limit))]

    def enqueue(self, goal_id, tick, *, max_attempts=3, dependencies=()):
        """Called in the same transaction as goal creation. Existing tasks only."""
        deps = tuple(dependencies)
        if (type(max_attempts) is not int or not 1<=max_attempts<=10 or len(deps)>32 or
                any(type(d) is not int or d<1 for d in deps) or len(set(deps))!=len(deps)):
            raise ValueError('invalid task dependency or attempt budget')
        with self.store.atomic():
            goal = self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(goal_id,)).fetchone())
            if goal is None or goal['status']!='proposed':
                raise ValueError('only proposed goals may enter scheduler')
            for dep in deps:
                if self._row(dep)['stage']!='verify':
                    raise ValueError('external dependencies must be verification tasks')
            ids=[]
            for stage in _STAGES:
                tid=self.db.execute("INSERT INTO tasks(goal_id,stage,state,max_attempts) VALUES(?,?,'queued',?)",(goal_id,stage,max_attempts)).lastrowid
                for d in (deps if stage=='execute' else (ids[0],)):
                    self.db.execute('INSERT INTO task_dependencies VALUES(?,?)',(tid,d))
                self._seal(tid,tick)
                ids.append(tid)
            return tuple(ids)

    def _change(self, row, tick, *, state, reason='', ready_at=0, increment=False):
        self.db.execute('UPDATE tasks SET state=?,reason=?,ready_at=?,attempts=attempts+? WHERE id=?',
                        (state,reason[:300],ready_at,int(increment),row['id']))
        self._seal(row['id'],tick)
        self.store.event(tick,'task_transition',{'id':row['id'],'stage':row['stage'],'from':row['state'],'to':state,'attempt':row['attempts']+int(increment),'reason':reason[:300]},goal_id=row['goal_id'])

    def _check_prerequisites(self, row):
        return [self._row(d)['state'] for d in self._deps(row['id'])]

    def cancel_failed_dependencies(self,tick,limit=64):
        """Bounded propagation, including cross-goal dependencies. Never runs a failed branch."""
        with self.store.atomic():
            rows=self.db.execute('''SELECT t.id FROM tasks t WHERE t.state IN ('queued','retry') AND EXISTS
                (SELECT 1 FROM task_dependencies d JOIN tasks p ON p.id=d.prerequisite_id
                 WHERE d.task_id=t.id AND p.state IN ('failed','cancelled')) ORDER BY t.id LIMIT ?''',(limit,)).fetchall()
            for item in rows:
                row=self._row(item[0])
                if not any(s in ('failed','cancelled') for s in self._check_prerequisites(row)):
                    raise RuntimeError('dependency failure inconsistent')
                self._change(row,tick,state='cancelled',reason='prerequisite did not succeed')
                if row['stage']=='execute':
                    self.store.update_goal(row['goal_id'],'blocked',result={'error':'dependency_failed'})
            return len(rows)

    def claim(self,stage,tick,now,*,families,goal_id=None,before_goal_id=None):
        """Oldest runnable task, not oldest blocked task. Caller owns habitat."""
        if stage not in _STAGES or not math.isfinite(now) or now<0:
            raise ValueError('invalid dispatch request')
        families=tuple(families)
        if not families:
            return None
        with self.store.atomic():
            sql='''SELECT t.id FROM tasks t JOIN goals g ON g.id=t.goal_id
                WHERE t.stage=? AND t.state IN ('queued','retry') AND t.ready_at<=?
                AND t.attempts<t.max_attempts AND g.family IN ('''+','.join('?' for _ in families)+''')
                AND NOT EXISTS (SELECT 1 FROM task_dependencies d JOIN tasks p ON p.id=d.prerequisite_id
                    WHERE d.task_id=t.id AND p.state!='succeeded')'''
            args=[stage,now,*families]
            if goal_id is not None:
                sql+=' AND t.goal_id=?';args.append(goal_id)
            if before_goal_id is not None:
                sql+=' AND t.goal_id<?';args.append(before_goal_id)
            found=self.db.execute(sql+' ORDER BY t.id LIMIT 1',args).fetchone()
            if not found:
                return None
            row=self._row(found[0])
            if any(s!='succeeded' for s in self._check_prerequisites(row)):
                raise RuntimeError('prerequisite not successful')
            goal=self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(row['goal_id'],)).fetchone())
            if goal['status'] not in (('proposed','blocked') if stage=='execute' else ('needs_verification',)):
                raise RuntimeError('goal/task dispatch mismatch')
            self._change(row,tick,state='running',increment=True)
            if stage=='execute':
                self.store.update_goal(row['goal_id'],'running')
            return Task(row['id'],row['goal_id'],stage,row['attempts']+1,row['max_attempts'])

    def _running(self,task):
        row=self._row(task.id)
        if (row['state'],row['attempts'],row['goal_id'],row['stage'],row['max_attempts'])!=('running',task.attempt,task.goal_id,task.stage,task.max_attempts):
            raise RuntimeError('stale task completion')
        return row

    def checkpoint(self,task,tick,data):
        from .store import canon
        if (type(data) is not dict or set(data)!= {'sha256','origin'} or
                type(data['sha256']) is not str or re.fullmatch(r'[0-9a-f]{64}',data['sha256']) is None or
                type(data['origin']) is not str or not 1<=len(data['origin'])<=256):
            raise ValueError('invalid source checkpoint')
        with self.store.atomic():
            row=self._running(task)
            family=self.db.execute('SELECT family FROM goals WHERE id=?',(row['goal_id'],)).fetchone()[0]
            if row['stage']!='execute' or family!='code_challenge':
                raise ValueError('source checkpoint requires coding execution task')
            if row['checkpoint_json'] is not None:
                raise RuntimeError('immutable task checkpoint already present')
            self.db.execute('UPDATE tasks SET checkpoint_json=? WHERE id=?',(canon(data),task.id))
            self._seal(task.id,tick)

    def finish(self,task,tick,*,success,reason=''):
        """Goal result and task transition MUST share the caller's transaction."""
        if not self.db.in_transaction:
            raise RuntimeError('task completion requires goal transaction')
        row=self._running(task)
        goal=self.store._checked_row('goals',self.db.execute('SELECT * FROM goals WHERE id=?',(task.goal_id,)).fetchone())
        verified_status='evidence_checked' if goal['family']=='deep_research' else 'verified'
        expected=(('needs_verification',) if success else ('blocked','rejected')) if task.stage=='execute' else ((verified_status,) if success else ('rejected',))
        if goal['status'] not in expected:
            raise RuntimeError('task completion requires matching goal state')
        self._change(row,tick,state='succeeded' if success else 'failed',reason=reason)
        self.cancel_failed_dependencies(tick)

    def retry(self,task,tick,now,*,reason):
        """Persist bounded backoff. No new goal, no reset of attempt or provider budget."""
        if not math.isfinite(now) or now<0:
            raise ValueError('invalid retry clock')
        with self.store.atomic():
            row=self._running(task)
            retry=row['attempts']<row['max_attempts']
            self._change(row,tick,state='retry' if retry else 'failed',reason=reason,
                         ready_at=now+min(300,2**row['attempts']) if retry else 0)
            if task.stage=='execute':
                self.store.update_goal(task.goal_id,'blocked',result={'error':reason,'retry_scheduled':retry})
            elif not retry:
                self.store.update_goal(task.goal_id,'rejected',verification={'valid':False,'method':reason})
            if not retry:
                self.cancel_failed_dependencies(tick)
            return retry

    def recover(self,tick,now,*,safe_to_retry):
        """Exclusive owner has died/released lock; no lease stealing or concurrent replay."""
        while True:
            rows=self.db.execute("SELECT id FROM tasks WHERE state='running' ORDER BY id LIMIT 64").fetchall()
            if not rows:
                break
            for item in rows:
                with self.store.atomic():
                    row=self._row(item[0]); task=Task(row['id'],row['goal_id'],row['stage'],row['attempts'],row['max_attempts'])
                    if safe_to_retry(row):
                        self.retry(task,tick,now,reason='interrupted attempt')
                    else:
                        self.store.update_goal(task.goal_id,'rejected',result={'error':'interrupted with uncommitted artifact'})
                        self.finish(task,tick,success=False,reason='uncommitted artifact preserved')
        self.cancel_failed_dependencies(tick)

    def audit(self):
        try:
            if self.db.execute('PRAGMA user_version').fetchone()[0]!=2 or not self.db.execute("SELECT 1 FROM events WHERE type='scheduler_baseline' LIMIT 1").fetchone():
                return False,'scheduler migration marker missing'
            if self.db.execute('PRAGMA foreign_key_check(task_dependencies)').fetchone():
                return False,'orphan task dependency'
            for row in self.db.execute('SELECT * FROM tasks ORDER BY id'):
                self._row(row['id'])
                deps=self._deps(row['id'])
                if any(d>=row['id'] for d in deps):
                    return False,'task dependency order violation'
                for d in deps:
                    if not self.db.execute('SELECT 1 FROM tasks WHERE id=?',(d,)).fetchone():
                        return False,'missing prerequisite'
                goal=self.db.execute('SELECT status,family FROM goals WHERE id=?',(row['goal_id'],)).fetchone()
                if not goal:
                    return False,'missing scheduler goal'
                other=self.db.execute('SELECT id,state FROM tasks WHERE goal_id=? AND stage!=?',(row['goal_id'],row['stage'])).fetchone()
                if not other:
                    return False,'incomplete task graph'
                if row['stage']=='verify':
                    if deps != [other['id']]:
                        return False,'verification dependency mismatch'
                    if row['state'] in ('running','retry','succeeded','failed') and other['state']!='succeeded':
                        return False,'verification executed without producer success'
                    if row['state']=='queued' and other['state']=='succeeded' and goal[0]!='needs_verification':
                        return False,'queued verification goal mismatch'
                    if row['state']=='cancelled' and other['state'] not in ('failed','cancelled'):
                        return False,'verification cancelled without failed producer'
                    expected={'running':('needs_verification',),'retry':('needs_verification',),'succeeded':('evidence_checked' if goal['family']=='deep_research' else 'verified',),'failed':('rejected',)}
                else:
                    expected={'queued':('proposed',),'running':('running',),'retry':('blocked',),'succeeded':('needs_verification','verified','evidence_checked','rejected'),'failed':('blocked','rejected'),'cancelled':('blocked',)}
                if row['state'] in expected and goal[0] not in expected[row['state']]:
                    return False,'goal/task state mismatch'
                if row['state'] in ('running','retry','succeeded','failed') and row['attempts']<1:
                    return False,'invalid task attempt count'
                if row['state'] in ('running','succeeded') and any(s!='succeeded' for s in self._check_prerequisites(row)):
                    return False,'task ran without successful prerequisites'
            missing=self.db.execute("""SELECT 1 FROM events e WHERE e.type IN ('scheduler_execute_snapshot','scheduler_verify_snapshot')
                AND NOT EXISTS(SELECT 1 FROM tasks t WHERE t.goal_id=e.goal_id AND e.type='scheduler_'||t.stage||'_snapshot') LIMIT 1""").fetchone()
            if missing:
                return False,'task state row missing'
            return True,'scheduler task seals and dependencies valid'
        except (RuntimeError,ValueError,TypeError,KeyError,sqlite3.Error) as exc:
            return False,str(exc)
