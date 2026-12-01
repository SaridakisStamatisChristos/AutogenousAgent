"""Campaign M persistent frontier: coordinator-owned SQLite, finite trusted slices.

All durable mutations and journal seals share the existing Store transaction.
Only one habitat owner may perform forced recovery. Workers receive immutable
WorkSlice values, never Store, paths, credentials or executable candidates.
"""
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import shutil
import time

from .frontier_spaces import (
    SPACES, N_SPACES, O_SPACES, P_SPACES, PROFILE_FAMILIES, VERSION, MAX_INT, FUEL, SearchSpace,
    CandidateIdentity, SearchNode, Checkpoint, WorkSlice, EvidenceRef,
    canonical, digest, natural, advance, check, reference,
)

NODE_EVENT = "frontier_node_v1"
META_EVENT = "frontier_meta_v1"
RECEIPT_EVENT = "frontier_receipt_v1"
ACTIVE = ("ready", "interrupted", "timeout", "unknown", "deferred", "capability-unavailable", "resource-limited")
TABLES = ("m_meta", "m_nodes", "m_receipts")
LEASE_SECONDS = 30
MAX_ROW_BYTES = 4096
MIN_SLICE_FREE = 1024*1024


def exists(store):
    return store.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='m_meta'").fetchone() is not None


def day():
    return datetime.now(timezone.utc).date().isoformat()


def rowdict(row):
    return dict(row) if row is not None else None


def bounded_json(text):
    if type(text) is not str or len(text)>MAX_ROW_BYTES:
        raise ValueError("invalid frontier JSON size")
    obj = json.loads(text)
    if canonical(obj) != text:
        raise ValueError("noncanonical frontier JSON")
    return obj


def counts(store, today=False):
    if not exists(store):
        return 0
    return store.db.execute(
        "SELECT COUNT(*) FROM m_nodes WHERE day=?" if today else
        "SELECT admissions FROM m_meta WHERE id=1",
        (day(),) if today else (),
    ).fetchone()[0]


def family_counts(store):
    result = store.counts_by_family()
    if exists(store):
        for space, n in store.db.execute("SELECT space,COUNT(*) FROM m_nodes GROUP BY space"):
            family = PROFILE_FAMILIES.get(space)
            if family is not None:
                result[family] = result.get(family, 0)+n
    return result


def _seal(store, table, key, kind):
    row = rowdict(store.db.execute(
        f"SELECT * FROM {table} WHERE {'fence' if table=='m_receipts' else 'id'}=?", (key,)
    ).fetchone())
    if row is None:
        raise RuntimeError("missing frontier state")
    store.event(store.latest_tick()+1, kind, {"key":key, "sha256":digest(row)})


def _valid_seal(store, table, key, kind, row):
    seal = store.db.execute(
        "SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.key')=? ORDER BY seq DESC LIMIT 1",
        (kind, key),
    ).fetchone()
    return seal is not None and json.loads(seal[0]) == {"key":key, "sha256":digest(dict(row))}


def _decode(row):
    c = CandidateIdentity.decode(row["encoding"])
    cp = Checkpoint(**bounded_json(row["checkpoint"])).validate(c)
    if (c.key != row["candidate_key"] or c.space.name != row["space"]
        or c.rank != row["rank"] or c.parent != row["parent"]
        or c.complexity != row["complexity"] or cp.value != reference(c, cp.position)):
        raise ValueError("frontier identity/checkpoint mismatch")
    if row["state"] == "verified" and (c.space.name=="loop" or cp.position!=c.length):
        raise ValueError("invalid terminal checkpoint")
    return c, cp


def audit(store):
    try:
        present = {r[0] for r in store.db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('m_meta','m_nodes','m_receipts')")}
        if not present:
            if store.db.execute("SELECT 1 FROM events WHERE type IN (?,?,?) LIMIT 1",
                                (META_EVENT,NODE_EVENT,RECEIPT_EVENT)).fetchone():
                raise ValueError("unanchored frontier history")
            return True, "frontier unused"
        if present != set(TABLES):
            raise ValueError("incomplete frontier schema")
        for table, kind, key in (("m_meta", META_EVENT, "id"),
                                 ("m_nodes", NODE_EVENT, "id"),
                                 ("m_receipts", RECEIPT_EVENT, "fence")):
            for row in store.db.execute(f"SELECT * FROM {table} ORDER BY {key}"):
                if not _valid_seal(store,table,row[key],kind,row):
                    raise ValueError(f"{table} state seal mismatch")
                if table=="m_nodes":
                    _decode(row)
                if table=="m_receipts":
                    bounded_json(row["payload"])
            if store.db.execute(
                f"SELECT 1 FROM events e WHERE type=? AND NOT EXISTS "
                f"(SELECT 1 FROM {table} t WHERE t.{key}=json_extract(e.data_json,'$.key')) LIMIT 1",
                (kind,)
            ).fetchone():
                raise ValueError(f"missing {table} state row")
        meta = store.db.execute("SELECT * FROM m_meta WHERE id=1").fetchone()
        if meta is None or meta["version"] != VERSION or meta["admissions"] != store.db.execute(
            "SELECT COUNT(*) FROM m_nodes").fetchone()[0]:
            raise ValueError("frontier metadata mismatch")
        if store.db.execute("""SELECT 1 FROM m_nodes n WHERE
            (rank>0 AND NOT EXISTS(SELECT 1 FROM m_nodes p WHERE p.space=n.space AND p.rank=n.rank-1
              AND p.candidate_key=n.parent))
            OR (source_goal IS NOT NULL AND NOT EXISTS(SELECT 1 FROM goals g WHERE g.id=n.source_goal))
            OR (state='leased' AND (fence<=0 OR expires<=0))
            OR (state!='leased' AND expires!=0)
            OR fence>? OR last_service>? LIMIT 1""",(meta["dispatches"],meta["dispatches"])).fetchone():
            raise ValueError("invalid frontier lineage or lease")
        if meta["dispatches"]!=store.db.execute(
            "SELECT COUNT(*) FROM events WHERE type='frontier_dispatch_v1'").fetchone()[0]:
            raise ValueError("frontier dispatch counter mismatch")
        if store.db.execute("""SELECT 1 FROM m_nodes n WHERE n.cost !=
            32*(SELECT COUNT(*) FROM m_receipts r WHERE r.node_id=n.id) LIMIT 1""").fetchone():
            raise ValueError("frontier cost mismatch")
        for receipt in store.db.execute("SELECT * FROM m_receipts ORDER BY fence"):
            obj=bounded_json(receipt["payload"])
            raw=obj["work"]
            identity=CandidateIdentity.decode(canonical(raw["candidate"]))
            work=WorkSlice(raw["node_id"],identity,Checkpoint(**raw["checkpoint"]),raw["fence"],raw["lane"],raw["fuel"])
            if work.node_id!=receipt["node_id"] or work.fence!=receipt["fence"] or work.fuel!=FUEL:
                raise ValueError("receipt work identity mismatch")
            event=store.db.execute(
                "SELECT data_json FROM events WHERE type='frontier_evidence_v1' AND json_extract(data_json,'$.fence')=?",
                (work.fence,)).fetchone()
            if event is None:
                raise ValueError("missing frontier evidence")
            evidence=json.loads(event[0])
            if obj["failure"] is None:
                try:
                    valid=check(work,Checkpoint(**obj["checkpoint"]),obj["done"])
                except (ValueError,TypeError,OverflowError):
                    valid=False
                state=("verified" if obj["done"] else "ready") if valid else "refuted"
            else:
                state=obj["failure"]
            if evidence["node"]!=work.node_id or evidence["evidence"]!=asdict(
                EvidenceRef(identity.key,identity.space.oracle,state,digest(obj))):
                raise ValueError("frontier evidence mismatch")
        return True, f'{meta["admissions"]} sealed frontier candidates'
    except Exception as exc:
        # Keep audit failures fail-closed, and do not expose candidate text.
        return False, "frontier audit failed: "+type(exc).__name__+": "+str(exc)[:160]


class Frontier:
    def __init__(self, store, cfg, *, loop_control=False, clock=time.time):
        self.store, self.cfg, self.clock = store, cfg, clock
        self.db = store.db
        self.loop_control = loop_control
        self.hardware_controller = None
        if cfg.hardware_adaptive:
            from .hardware_backend import Controller,Policy
            self.hardware_controller=Controller(cfg.home,Policy(cfg.backend_policy,cfg.allow_cuda,cfg.cuda_device,
                cfg.cuda_image,cfg.cpp_image,cfg.cpu_fallback,cfg.hardware_workers,cfg.min_free_bytes))
        with store.atomic():
            if not exists(store):
                ok,reason = audit(store)
                if not ok:
                    raise RuntimeError(reason)
                # Avoid executescript: it implicitly commits the surrounding transaction.
                for sql in (
                    """CREATE TABLE m_meta (id INTEGER PRIMARY KEY CHECK(id=1),
                    version INTEGER NOT NULL, admissions INTEGER NOT NULL, dispatches INTEGER NOT NULL)""",
                    """CREATE TABLE m_nodes (
                    id INTEGER PRIMARY KEY, space TEXT NOT NULL, rank INTEGER NOT NULL,
                    candidate_key TEXT NOT NULL, encoding TEXT NOT NULL UNIQUE,
                    parent TEXT, complexity INTEGER NOT NULL, day TEXT NOT NULL,
                    state TEXT NOT NULL, checkpoint TEXT NOT NULL,
                    cost INTEGER NOT NULL, attempts INTEGER NOT NULL, fence INTEGER NOT NULL,
                    expires INTEGER NOT NULL, last_service INTEGER NOT NULL,
                    priority INTEGER NOT NULL, source_goal INTEGER, reason TEXT NOT NULL,
                    updated INTEGER NOT NULL, UNIQUE(space,rank))""",
                    """CREATE TABLE m_receipts (fence INTEGER PRIMARY KEY, node_id INTEGER NOT NULL,
                    payload TEXT NOT NULL, FOREIGN KEY(node_id) REFERENCES m_nodes(id))""",
                    "CREATE INDEX m_node_key ON m_nodes(candidate_key)",
                    "CREATE INDEX m_day ON m_nodes(day)",
                    "CREATE INDEX m_fair ON m_nodes(state,last_service,id)",
                    "CREATE INDEX m_heuristic ON m_nodes(state,priority DESC,last_service,id)",
                    "CREATE INDEX m_lease ON m_nodes(state,expires)",
                    "CREATE INDEX m_receipt_node ON m_receipts(node_id)",
                    "CREATE INDEX m_dispatch_event ON events(type,json_extract(data_json,'$.fence'),seq)",
                    """CREATE INDEX m_event_seals ON events(type,json_extract(data_json,'$.key'),seq)
                    """,
                    "INSERT INTO m_meta VALUES(1,1,0,0)",
                ):
                    self.db.execute(sql)
                _seal(store,"m_meta",1,META_EVENT)
        ok, reason = audit(store)
        if not ok:
            raise RuntimeError(reason)

    def now(self):
        value = self.clock()
        if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<MAX_INT/1000-(240 if self.cfg.hardware_adaptive else 60):
            raise ValueError("invalid lease clock")
        return int(value*1000)

    def _meta(self):
        row = self.db.execute("SELECT * FROM m_meta WHERE id=1").fetchone()
        if not _valid_seal(self.store,"m_meta",1,META_EVENT,row):
            raise RuntimeError("frontier meta tamper")
        return row

    def _row(self, node):
        natural(node)
        row = self.db.execute("SELECT * FROM m_nodes WHERE id=?",(node,)).fetchone()
        if row is None or not _valid_seal(self.store,"m_nodes",node,NODE_EVENT,row):
            raise RuntimeError("missing or tampered frontier node")
        _decode(row)
        return row

    def _memory_ok(self):
        from .hardware import available_memory
        memory=available_memory()
        return memory is None or memory>=32*1024*1024

    def _disk_ok(self):
        return shutil.disk_usage(self.cfg.home).free >= self.cfg.min_free_bytes+MIN_SLICE_FREE

    def blocked_reason(self):
        from .portfolio import control
        if control(self.cfg.home)['paused']:
            return 'pause: operator admission paused'
        if not self._disk_ok():
            return 'halt: minimum free storage reserve reached'
        if not self._memory_ok():
            return 'idle: insufficient observed memory for frontier worker'
        if self.store.scheduler.active_count() >= self.cfg.max_pending_tasks:
            return 'idle: shared pending capacity reached'
        if not self.db.execute("SELECT 1 FROM m_nodes WHERE state IN ('ready','interrupted','timeout','unknown','deferred','leased','capability-unavailable','resource-limited') AND reason!='physical counter capacity' LIMIT 1").fetchone():
            if self.cfg.max_experiments is not None and self.store.budget_count()>=self.cfg.max_experiments:
                return 'halt: lifetime experiment budget exhausted'
            if self.store.budget_today_count()>=self.cfg.daily_experiment_limit:
                return 'halt: UTC daily experiment budget exhausted'
            if not self._spaces():
                return 'idle: profile has no eligible frontier space'
        return 'idle: frontier awaits eligible work or resource capacity'

    def _spaces(self):
        profile = self.cfg.portfolio
        all_counts = family_counts(self.store) if profile is not None else {}
        enabled=(*SPACES,*N_SPACES) if self.cfg.program_synthesis else SPACES
        if self.cfg.hardware_adaptive and not self.db.execute(
                "SELECT 1 FROM m_nodes WHERE space='o_modular' AND state NOT IN ('verified','refuted') LIMIT 1").fetchone():
            enabled=(*enabled,*O_SPACES)
        if self.cfg.mathematical_discovery:enabled=(*enabled,*P_SPACES)
        names = [name for name in enabled if profile is None or
                 profile.remaining(all_counts,PROFILE_FAMILIES[name])>0]
        if self.loop_control and profile is None and not self.db.execute(
            "SELECT 1 FROM m_nodes WHERE space='loop'").fetchone():
            names.insert(0,"loop")
        return names

    def _admit(self, meta):
        if not self._disk_ok():
            return False
        if self.store.budget_today_count() >= self.cfg.daily_experiment_limit:
            return False
        if self.cfg.max_experiments is not None and self.store.budget_count()>=self.cfg.max_experiments:
            return False
        spaces = self._spaces()
        if not spaces:
            return False
        next_ranks = {}
        for name in spaces:
            row = self.db.execute("SELECT MAX(rank) FROM m_nodes WHERE space=?",(name,)).fetchone()
            next_ranks[name] = 0 if row[0] is None else row[0]+1
        name = min(spaces,key=lambda n:(next_ranks[n],spaces.index(n)))
        rank = next_ranks[name]
        if rank>MAX_INT-2 or meta["admissions"]>=MAX_INT-1:
            return False  # physical encoding exhausted, never wrap
        c = SearchSpace(name).candidate(rank)
        # Compare full canonical content; a digest collision does not alias candidates.
        if self.db.execute("SELECT 1 FROM m_nodes WHERE encoding=?",(c.encoded,)).fetchone():
            raise RuntimeError("enumeration repeated a canonical candidate")
        family = PROFILE_FAMILIES.get(name)
        source = self.db.execute(
            "SELECT id,status FROM goals WHERE family=? AND status IN ('verified','rejected') ORDER BY id DESC LIMIT 1",
            (family,)
        ).fetchone()
        priority = (1 if source and source["status"]=="rejected" else 0)
        node = meta["admissions"]+1
        self.db.execute("""INSERT INTO m_nodes VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (node,name,rank,c.key,c.encoded,c.parent,c.complexity,day(),"ready",
             canonical(asdict(Checkpoint.initial(c))),0,0,0,0,0,priority,
             source["id"] if source else None,"",self.now()))
        self.db.execute("UPDATE m_meta SET admissions=? WHERE id=1",(node,))
        _seal(self.store,"m_nodes",node,NODE_EVENT)
        _seal(self.store,"m_meta",1,META_EVENT)
        if name in N_SPACES:
            from .synthesis_store import plan
            plan(self.store,node,c,self.cfg.synthesis_policy)
        if name in P_SPACES:
            from .math_store import plan
            plan(self.store,node,c,self.cfg.proof_policy)
        return True

    def recover(self, *, exclusive_owner=False):
        """Expired leases, or explicit recovery by the exclusive habitat owner."""
        now = self.now()
        n = 0
        # Page recovery rather than loading an arbitrary historical frontier.
        while True:
            with self.store.atomic():
                rows = self.db.execute("SELECT id FROM m_nodes WHERE state='leased' AND (? OR expires<=?) ORDER BY id LIMIT 64",
                                       (int(exclusive_owner),now)).fetchall()
                if not rows:
                    return n
                for item in rows:
                    row = self._row(item[0])
                    self.db.execute("UPDATE m_nodes SET state='interrupted',expires=0,reason='lease recovered',updated=? WHERE id=?",
                                    (now,row["id"]))
                    _seal(self.store,"m_nodes",row["id"],NODE_EVENT)
                    n += 1

    def claim(self):
        from .portfolio import control
        if control(self.cfg.home)["paused"] or not self._disk_ok() or not self._memory_ok():
            return None
        self.recover()
        with self.store.atomic():
            meta = self._meta()
            if meta["dispatches"] >= MAX_INT-1:
                return None
            if (self.db.execute("SELECT COUNT(*) FROM m_nodes WHERE state='leased'").fetchone()[0]
                + self.store.scheduler.active_count() >= self.cfg.max_pending_tasks):
                return None
            # One admission opportunity every four slices, or when no eligible
            # task exists. All waiting candidates reside in the cold SQLite set.
            # Deferred hardware attempts are revisited after a bounded cooldown;
            # other spaces continue. A disabled O policy grants no old authority.
            o_filter=(" AND (space!='o_modular' OR state IN ('ready','interrupted') OR updated<="+str(self.now()-60000)+")"
                      if self.cfg.hardware_adaptive else " AND space!='o_modular'")
            if not self.cfg.mathematical_discovery:o_filter+=" AND space!='p_conjecture'"
            has_ready = self.db.execute(
                "SELECT 1 FROM m_nodes WHERE state IN ('ready','interrupted','timeout','unknown','deferred','capability-unavailable','resource-limited') AND reason!='physical counter capacity'"+o_filter+" LIMIT 1").fetchone()
            if meta["dispatches"]%4==0 or not has_ready:
                self._admit(meta)
                meta = self._meta()
            from .unified import lane as select_lane
            lane = select_lane(self.cfg.frontier_policy, meta["dispatches"])
            # Indexed per-state candidates, then deterministic constant-size merge.
            order = "priority DESC,last_service,id" if lane=="heuristic" else "last_service,id"
            rows = []
            for state in ACTIVE:
                row = self.db.execute(f"SELECT * FROM m_nodes WHERE state=? AND reason!='physical counter capacity'{o_filter} ORDER BY {order} LIMIT 1",(state,)).fetchone()
                if row is not None:
                    rows.append(row)
            if not rows:
                return None
            row = min(rows,key=lambda r:((-r["priority"],r["last_service"],r["id"]) if lane=="heuristic"
                                        else (r["last_service"],r["id"])))
            row = self._row(row["id"])
            c,cp = _decode(row)
            if row["cost"] > MAX_INT-FUEL or (c.space.name=="loop" and cp.position==MAX_INT):
                self.db.execute("UPDATE m_nodes SET state='resource-limited',reason='physical counter capacity',updated=? WHERE id=?",
                                (self.now(),row["id"]))
                _seal(self.store,"m_nodes",row["id"],NODE_EVENT)
                return None
            fence = meta["dispatches"]+1
            now = self.now()
            self.db.execute("UPDATE m_meta SET dispatches=? WHERE id=1",(fence,))
            self.db.execute("""UPDATE m_nodes SET state='leased',attempts=attempts+1,fence=?,
                expires=?,last_service=?,updated=?,reason='' WHERE id=?""",
                (fence,now+(240 if c.space.name in O_SPACES else LEASE_SECONDS)*1000,fence,now,row["id"]))
            _seal(self.store,"m_meta",1,META_EVENT)
            _seal(self.store,"m_nodes",row["id"],NODE_EVENT)
            self.store.event(self.store.latest_tick()+1,"frontier_dispatch_v1",
                {"node":row["id"],"candidate":c.key,"fence":fence,"lane":lane,"fuel":FUEL,
                 "checkpoint":asdict(cp),"version":VERSION})
            work=WorkSlice(row["id"],c,cp,fence,lane)
            if c.space.name in O_SPACES:
                from .hardware_evidence import dispatch
                dispatch(self.store,work,self.hardware_controller.policy)
            return work

    def complete(self, work, checkpoint=None, done=False, *, failure=None, hardware_result=None):
        """Only coordinator calls this. Idempotency includes exact result bytes."""
        if (type(work) is not WorkSlice or type(work.fuel) is not int or work.fuel!=FUEL
            or type(work.fence) is not int or type(work.node_id) is not int
            or work.lane not in ("fair","heuristic") or type(done) is not bool):
            raise ValueError("invalid work completion")
        if failure not in (None,"timeout","interrupted","unknown","capability-unavailable","resource-limited"):
            raise ValueError("invalid failure classification")
        if failure is None and type(checkpoint) is not Checkpoint:
            raise ValueError("checkpoint required")
        if failure is not None and (checkpoint is not None or done):
            raise ValueError("failure cannot supply verified progress")
        hardware=work.candidate.space.name in O_SPACES
        if hardware!=(hardware_result is not None):raise ValueError("hardware completion requires exact dispatch evidence")
        if hardware:
            from . import hardware_evidence as he
            he.data_for(work,hardware_result)
            if he.failure_for(hardware_result)!=failure or (failure is None and (not done or checkpoint!=Checkpoint(VERSION,1,1))):
                raise ValueError("hardware result/checkpoint mismatch")
        payload = canonical({"work":asdict(work),"checkpoint":asdict(checkpoint) if checkpoint else None,
                             "done":done,"failure":failure})
        bounded_json(payload)
        with self.store.atomic():
            prior = self.db.execute("SELECT * FROM m_receipts WHERE fence=?",(work.fence,)).fetchone()
            if prior is not None:
                if not _valid_seal(self.store,"m_receipts",work.fence,RECEIPT_EVENT,prior):
                    raise RuntimeError("receipt tamper")
                if prior["payload"]==payload and prior["node_id"]==work.node_id:
                    if hardware and not he.same(he.existing(self.store,work.fence),he.data_for(work,hardware_result)):
                        raise RuntimeError("conflicting duplicate hardware evidence")
                    return "duplicate"
                raise RuntimeError("conflicting duplicate completion")
            row = self._row(work.node_id)
            c,cp = _decode(row)
            if (row["state"]!="leased" or row["fence"]!=work.fence or row["expires"]<=self.now()
                or c!=work.candidate or cp!=work.checkpoint):
                raise RuntimeError("stale or invalid frontier lease")
            dispatch = self.db.execute(
                "SELECT data_json FROM events WHERE type='frontier_dispatch_v1' AND json_extract(data_json,'$.fence')=?",
                (work.fence,)).fetchone()
            expected_dispatch = {"node":work.node_id,"candidate":c.key,"fence":work.fence,
                "lane":work.lane,"fuel":FUEL,"checkpoint":asdict(cp),"version":VERSION}
            if dispatch is None or json.loads(dispatch[0])!=expected_dispatch:
                raise RuntimeError("work does not match the sealed dispatch")
            # Verify every proposed checkpoint independently, not only terminal results.
            if failure is None:
                try:
                    valid = check(work,checkpoint,done)
                except (ValueError,TypeError,OverflowError):
                    valid = False
                state = ("verified" if done else "ready") if valid else "refuted"
                reason = "" if valid else "independent checkpoint oracle mismatch"
                committed = checkpoint if valid else cp
            else:
                state, reason, committed = failure, failure, cp
            if c.space.name in N_SPACES and state=="verified":
                # M verification describes completed work, not correctness of
                # a synthesized program. N owns the distinct outcome label.
                from .synthesis_store import record
                record(self.store,work)
            if c.space.name in P_SPACES and state=="verified":
                # A completed mathematical research token is not a theorem.
                from .math_store import record
                record(self.store,work)
            if hardware:
                he.seal(self.store,work,hardware_result,failure)
            priority = row["priority"]
            if state=="ready" and c.space.name!="loop" and c.length-committed.position<=FUEL:
                priority=max(priority,2)
            self.db.execute("""UPDATE m_nodes SET state=?,checkpoint=?,cost=cost+?,expires=0,
                reason=?,updated=?,priority=? WHERE id=?""",
                (state,canonical(asdict(committed)),FUEL,reason,self.now(),priority,work.node_id))
            self.db.execute("INSERT INTO m_receipts VALUES(?,?,?)",(work.fence,work.node_id,payload))
            _seal(self.store,"m_receipts",work.fence,RECEIPT_EVENT)
            _seal(self.store,"m_nodes",work.node_id,NODE_EVENT)
            evidence = EvidenceRef(c.key,c.space.oracle,state,digest(bounded_json(payload)))
            self.store.event(self.store.latest_tick()+1,"frontier_evidence_v1",
                {"node":work.node_id,"fence":work.fence,"evidence":asdict(evidence),
                 "source_goal":row["source_goal"],"reason":reason})
            return state

    def step(self, *, supervised=True):
        work = self.claim()
        if work is None:
            return None
        return self.execute(work, supervised=supervised)

    def abandon(self, work):
        """Interrupt exactly one current lease without inventing a receipt."""
        with self.store.atomic():
            row = self._row(work.node_id)
            c, cp = _decode(row)
            if row['state'] != 'leased' or row['fence'] != work.fence or c != work.candidate or cp != work.checkpoint:
                raise RuntimeError('stale frontier abandonment')
            self.db.execute("UPDATE m_nodes SET state='interrupted',expires=0,reason='worker disconnected',updated=? WHERE id=?", (self.now(),work.node_id))
            _seal(self.store,'m_nodes',work.node_id,NODE_EVENT)

    def execute(self, work, *, supervised=True):
        if work.candidate.space.name in O_SPACES:
            from . import hardware_kernels as hk,hardware_evidence as he
            if self.hardware_controller is None:raise RuntimeError("hardware policy disabled")
            result=self.hardware_controller.run(hk.task_for(work.candidate.rank))
            failure=he.failure_for(result)
            if failure:return self.complete(work,failure=failure,hardware_result=result)
            return self.complete(work,Checkpoint(VERSION,1,1),True,hardware_result=result)
        try:
            if supervised:
                from .frontier_worker import execute_bounded
                result=execute_bounded(work)
                if isinstance(result,str):
                    return self.complete(work,failure=result)
                cp,done=result
            else:
                cp,done=advance(work)
        except (ValueError,ArithmeticError):
            return self.complete(work,failure="unknown")
        try:
            return self.complete(work,cp,done)
        except ArithmeticError:
            if work.candidate.space.name not in (*N_SPACES,*P_SPACES):raise
            # The entire synthesis transaction rolls back before retry; no
            # completed scheduling token can survive missing research evidence.
            return self.complete(work,failure="resource-limited")

    def status(self, *, after=0, limit=50):
        return inspect_frontier(self.store,after=after,limit=limit)


def inspect_frontier(store, *, after=0, limit=50):
    with store.atomic(write=False):
        return _inspect_frontier(store,after=after,limit=limit)


def _inspect_frontier(store, *, after=0, limit=50):
        natural(after)
        if type(limit) is not int or not 1<=limit<=200:
            raise ValueError("frontier page limit must be 1..200")
        if not exists(store):
            return {'version':VERSION,'initialized':False,'rows':[],'next_after':after}
        rows = [dict(r) for r in store.db.execute(
            "SELECT * FROM m_nodes WHERE id>? ORDER BY id LIMIT ?",(after,limit))]
        coverage = [dict(r) for r in store.db.execute(
            """SELECT space,state,COUNT(*) AS candidates,MAX(complexity) AS max_complexity,
            MAX(rank) AS max_rank,SUM(attempts) AS attempts,SUM(cost) AS fuel,MIN(updated) AS oldest_checkpoint_epoch_ms FROM m_nodes GROUP BY space,state""")]
        lanes = [dict(r) for r in store.db.execute(
            """SELECT json_extract(data_json,'$.lane') AS lane,COUNT(*) AS slices
            FROM events WHERE type='frontier_dispatch_v1' GROUP BY lane""")]
        return {"version":VERSION,"initialized":True,"meta":dict(store.db.execute("SELECT * FROM m_meta WHERE id=1").fetchone()),"coverage":coverage,"lanes":lanes,
                "rows":rows,"next_after":rows[-1]["id"] if rows else after}

def inspect_evidence(store, *, after=0, limit=50):
    """Bounded, typed evidence view shared by the frontier and director.

    Source goal links are provenance, not transfer of a proof or novelty claim.
    """
    natural(after)
    if type(limit) is not int or not 1<=limit<=200:
        raise ValueError("frontier page limit must be 1..200")
    with store.atomic(write=False):
        if not exists(store):
            return {"version":VERSION,"rows":[],"next_after":after}
        rows=[]
        for r in store.db.execute(
            "SELECT seq,data_json FROM events WHERE type='frontier_evidence_v1' AND seq>? ORDER BY seq LIMIT ?",
            (after,limit)):
            obj=json.loads(r["data_json"])
            rows.append({"seq":r["seq"],**obj})
        return {"version":VERSION,"rows":rows,"next_after":rows[-1]["seq"] if rows else after}
