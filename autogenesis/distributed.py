"""Campaign S: coordinator-owned finite leases, local processes and pinned workers.

M owns admissions, fences and receipts. S records routing and observed outcomes,
never writes a second authoritative frontier or provider ledger.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
import time
from . import distributed_protocol as p
from .frontier_spaces import SPACES, O_SPACES, VERSION, Checkpoint
from .frontier_worker import execute_bounded
from .hardware_profile import inspect
from .hardware_evidence import decode_profile, failure_for
from .hardware_backend import Policy

DISPATCH = "distributed_dispatch_v1"
RETURN = "distributed_return_v1"


def eligible(profile, reserve):
    return (profile.memory_available is not None and profile.memory_available >= p.CPU_BYTES
            and profile.disk_free is not None and profile.disk_free >= reserve)


def local_slots(profile, limit, reserve):
    if profile.disk_free is None or profile.disk_free < reserve:
        return 0
    memory = profile.memory_available
    return min(limit, profile.effective_cpus, max(0,memory-p.CPU_BYTES) // p.CPU_BYTES if memory is not None else 0)


def remote_hello(context, node, reserve):
    try:
        start = time.monotonic_ns()
        info = p.rpc(context, node, p.request(node.worker), 12)
        elapsed = time.monotonic_ns() - start
        if type(info) is not dict or set(info) != {"profile", "policy"}:
            raise ValueError("invalid remote inventory")
        profile = decode_profile(info["profile"])
        if not eligible(profile, reserve):
            return None
        policy = Policy(**info["policy"]) if info["policy"] is not None else None
        return node, profile, policy, elapsed
    except (OSError, EOFError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        return None


def run_local(work):
    pids = []
    result = execute_bounded(work, observer=pids.append)
    return result, pids[0] if pids else None


def result_hash(result):
    if isinstance(result, str):
        obj = {"failure": result}
    elif isinstance(result, dict):
        obj = {"hardware": result}
    else:
        cp, done = result
        obj = {"checkpoint": asdict(cp), "done": done}
    return p.digest(obj)


def run_remote(context, node, work, policy):
    try:
        req = p.request(node.worker, work, policy)
        result = p.rpc(context, node, req, 205 if policy is not None else 15)
        result = p.result_from(work, result)
        if isinstance(result, dict) and p.encode(result["policy"]) != p.encode(policy):
            raise ValueError("worker changed hardware authority")
        return result
    except TimeoutError:
        return "timeout"
    except (OSError, EOFError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        return "unknown"


class Coordinator:
    def __init__(self, frontier):
        self.frontier = frontier
        self.store = frontier.store
        self.cfg = frontier.cfg
        self.cursor = 0
        self._last_used = {}
        self._cost_ns = {}
        self._inventory_report = {'state':'not-yet-probed','workers':[]}
        self._profile = None
        self._profile_at = 0
        self._remote = []
        self._remote_at = 0
        self._config = None
        self._config_stamp = None
        self._blocked = {}

    def inventory(self):
        now = time.monotonic()
        if self._profile is None or now - self._profile_at >= 10:
            self._profile = inspect(self.cfg.home)
            self._profile_at = now
        profile = self._profile
        count = local_slots(profile, self.cfg.distributed_workers, self.cfg.min_free_bytes)
        self._inventory_report = {'state':'local-only','observed_epoch':time.time(),'workers':[
            {'id':'local-'+str(i),'state':'ready','backend':'reviewed-cpu'} for i in range(count)]}
        local = [("local-" + str(i), None, profile, None, 0) for i in range(count)]
        path = self.cfg.distributed_config
        if path is None:
            return local
        # Read operator authority on every batch; removal/revocation applies
        # before the next dispatch. Bad config fails closed for remote work.
        try:
            config = p.RemoteConfig.load(path,forbidden_home=self.cfg.home)
            stamp = tuple((n.worker, n.host, n.port, n.pin, n.hardware) for n in config.nodes)
            # Every work connection authenticates again. Readiness is an advisory
            # observation, never authority, and is refreshed at most 10s later.
            self._config = config
            if stamp != self._config_stamp or now - self._remote_at >= 10:
                with ThreadPoolExecutor(max_workers=p.MAX_NODES) as pool:
                    futures = [pool.submit(remote_hello, config.context, n, self.cfg.min_free_bytes)
                               for n in config.nodes]
                    self._remote = [r for f in futures if (r := f.result()) is not None]
                self._remote_at = time.monotonic()
                self._config_stamp = stamp
            valid = {n.worker: n for n in config.nodes}
            remote = [(n.worker, n, prof, policy, delay) for n, prof, policy, delay in self._remote
                      if valid.get(n.worker) == n and self._blocked.get(n.worker, 0) <= now]
            ready = {s[0] for s in remote}
            self._inventory_report['state']='configured'
            self._inventory_report['workers'] += [
                {'id':n.worker,'state':'ready' if n.worker in ready else 'unavailable-or-cooling-down',
                 'backend':'operator-authorized-hardware' if n.hardware else 'reviewed-cpu'}
                for n in config.nodes]
            known = {s[0] for s in local}|set(valid)
            self._blocked = {k:v for k,v in self._blocked.items() if k in known}
            self._last_used = {k:v for k,v in self._last_used.items() if k in known}
            self._cost_ns = {k:v for k,v in self._cost_ns.items() if k in known}
            return local + remote
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self._config = None
            self._remote = []
            self._config_stamp = None
            self._inventory_report['state']='invalid-or-unavailable-remote-config'
            self._blocked.clear()
            self._last_used = {k:v for k,v in self._last_used.items() if k.startswith('local-')}
            return local

    def choose(self, work, slots, used):
        candidates = [s for s in slots if s[0] not in used]
        if work.candidate.space.name in O_SPACES:
            policy = self.frontier.hardware_controller.policy
            def fits(s):
                _, node, prof, remote_policy, _ = s
                if node is None:
                    return True
                if not node.hardware or remote_policy != policy:
                    return False
                # Presence never authorizes a device. O still requires real
                # smoke, image, permission and oracle checks on that worker.
                if policy.mode == "cuda":
                    return any(d.uuid == policy.cuda_device for d in prof.nvidia_devices)
                return True
            candidates = [s for s in candidates if fits(s)]
            # Prefer a matching visible accelerator for an authorized policy;
            # otherwise fair rotation, with latency as a deterministic tie.
            if policy.allow_cuda:
                gpu = [s for s in candidates if any(d.uuid == policy.cuda_device for d in s[2].nvidia_devices)]
                if gpu:
                    candidates = gpu
        elif work.candidate.space.name not in (*SPACES, "loop"):
            return None
        if not candidates:
            return None
        if work.lane=='heuristic':
            slot=min(candidates,key=lambda s:(self._cost_ns.get(s[0],0)+s[4],self._last_used.get(s[0],-1),s[0]))
        else:
            slot = min(candidates,key=lambda s: (self._last_used.get(s[0],-1),s[4],s[0]))
        self.cursor += 1
        self._last_used[slot[0]] = self.cursor
        return slot

    def dispatch(self, work, slot):
        identity, endpoint, profile, _, latency = slot
        self.store.event(self.store.latest_tick()+1, DISPATCH, {
            "version": p.VERSION, "fence": work.fence, "node": work.node_id,
            "worker": identity, "transport": "mtls" if endpoint else "local-process",
            "peer": endpoint.pin if endpoint else None, "work": p.digest(asdict(work)),
            "profile": asdict(profile), "observed_rtt_ns": latency,
        })

    def commit(self, work, slot, result, elapsed, pid=None):
        identity, endpoint, _, _, _ = slot
        proposed = result_hash(result)
        if endpoint and isinstance(result, str):
            self._blocked[identity] = time.monotonic() + 10
        with self.store.atomic():
            dispatch=self.store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.fence')=? LIMIT 2",(DISPATCH,work.fence)).fetchall()
            if len(dispatch)!=1:raise RuntimeError('missing or ambiguous distributed dispatch')
            bound=json.loads(dispatch[0][0])
            if (bound['worker']!=identity or bound['node']!=work.node_id or bound['work']!=p.digest(asdict(work))
                    or bound['peer']!=(endpoint.pin if endpoint else None)):
                raise RuntimeError('completion does not match assigned worker and fenced work')
            previous = self.store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.fence')=?",
                                             (RETURN,work.fence)).fetchone()
            if previous:
                old=json.loads(previous[0])
                if old["result"]==proposed and old["node"]==work.node_id and old["worker"]==identity:
                    return "duplicate"
                raise RuntimeError("conflicting duplicate distributed completion")
            row=self.frontier._row(work.node_id)
            current=row["state"]=="leased" and row["fence"]==work.fence
            reason="receipt"
            if not current or row["expires"]<=self.frontier.now():
                if current:self.frontier.abandon(work)
                state="interrupted"
                reason="stale-or-expired"
            elif work.candidate.space.name in O_SPACES:
                if isinstance(result, str):
                    # A missing hardware record cannot be fabricated to close
                    # the lease. Fenced interruption retains the dispatch.
                    self.frontier.abandon(work)
                    state = "interrupted"
                    reason="hardware-disconnected"
                else:
                    failure = failure_for(result)
                    state = (self.frontier.complete(work, failure=failure, hardware_result=result)
                             if failure else self.frontier.complete(work, Checkpoint(VERSION, 1, 1), True,
                                                                    hardware_result=result))
            elif isinstance(result, str):
                state = self.frontier.complete(work, failure=result)
            else:
                cp, done = result
                state = self.frontier.complete(work, cp, done)
            receipt = self.store.db.execute("SELECT payload FROM m_receipts WHERE fence=?", (work.fence,)).fetchone()
            if state=="duplicate" or (reason=="receipt")!=(receipt is not None):
                raise RuntimeError("distributed receipt conflict")
            self.store.event(self.store.latest_tick()+1, RETURN, {
                "version": p.VERSION, "fence": work.fence, "node": work.node_id,
                "worker": identity, "state": state, "elapsed_ns": elapsed,
                "receipt": p.digest(json.loads(receipt[0])) if receipt else None,
                "result": proposed, "reason":reason, "local_pid":pid,
            })
        self._cost_ns[identity]=(3*self._cost_ns.get(identity,elapsed)+elapsed)//4
        return state

    def summary(self):
        return {**self._inventory_report,"workers":[{**w,"observed_service_ns":self._cost_ns.get(w["id"])} for w in self._inventory_report["workers"]]}

    def batch(self, max_slices=None):
        """One bounded batch, one authoritative writer; O runs alone.

        No task loses an admission or an earlier checkpoint on disconnect.
        Existing N/P synthesis/proof computation stays on the coordinator.
        """
        if max_slices is not None and (type(max_slices) is not int or not 1<=max_slices<=8):
            raise ValueError('invalid per-batch slice budget')
        slots = self.inventory()
        if not slots:
            # Preserve offline fallback for the original single-worker path
            # only if its existing controller approves the resource checks.
            state = self.frontier.step()
            return [] if state is None else [state]
        limit = min(self.cfg.distributed_workers, len(slots), max_slices or 8)
        jobs = []
        states = []
        deferred = None
        used = set()
        with ThreadPoolExecutor(max_workers=limit) as pool:
            for _ in range(limit):
                with self.store.atomic():
                    work = self.frontier.claim()
                    if work is None:
                        break
                    slot = self.choose(work, slots, used)
                    # Hardware has its own potentially long lease and internal
                    # process budget. Drain short work before entering it.
                    if work.candidate.space.name in O_SPACES or slot is None:
                        deferred = work, slot
                        if slot is not None:
                            self.dispatch(work, slot)
                        break
                    self.dispatch(work, slot)
                used.add(slot[0])
                start = time.monotonic_ns()
                if slot[1] is None:
                    f = pool.submit(run_local, work)
                else:
                    f = pool.submit(run_remote, self._config.context, slot[1], work, None)
                jobs.append((work, slot, start, f))
            # Commit in dispatch order. Workers have no database handles.
            for work, slot, start, future in jobs:
                outcome = future.result()
                pid=None
                if slot[1] is None:outcome,pid=outcome
                states.append(self.commit(work, slot, outcome, max(1, time.monotonic_ns()-start),pid))
        if deferred is not None:
            work, slot = deferred
            if slot is None:
                states.append(self.frontier.execute(work))
            else:
                start = time.monotonic_ns()
                if slot[1] is None:
                    from .hardware_kernels import task_for
                    result = self.frontier.hardware_controller.run(task_for(work.candidate.rank))
                else:
                    result = run_remote(self._config.context, slot[1], work,
                                        asdict(self.frontier.hardware_controller.policy))
                states.append(self.commit(work, slot, result, max(1, time.monotonic_ns()-start)))
        return states


def audit(store):
    """Replay routing linkage against M's immutable dispatch/receipt records."""
    try:
        count = 0
        for row in store.db.execute("SELECT data_json FROM events WHERE type=? ORDER BY seq", (DISPATCH,)):
            d = json.loads(row[0]); count += 1
            if (set(d) != {"version", "fence", "node", "worker", "transport", "peer", "work",
                          "profile", "observed_rtt_ns"} or type(d["version"]) is not int or d["version"] != p.VERSION
                    or type(d["fence"]) is not int or type(d["node"]) is not int
                    or type(d["observed_rtt_ns"]) is not int or d["observed_rtt_ns"] < 0):
                raise ValueError("invalid distributed dispatch")
            p.identifier(d["worker"]); p.hash_id(d["work"]); decode_profile(d["profile"])
            if d["transport"] == "mtls":
                p.hash_id(d["peer"])
                if d["worker"].startswith("local-"):
                    raise ValueError("invalid remote identity")
            elif d["transport"] != "local-process" or d["peer"] is not None or not d["worker"].startswith("local-"):
                raise ValueError("invalid local identity")
            prior = store.db.execute("SELECT COUNT(*) FROM events WHERE type=? AND json_extract(data_json,'$.fence')=?",
                                     (DISPATCH,d["fence"])).fetchone()[0]
            m = store.db.execute("""SELECT e.data_json,n.encoding FROM events e JOIN m_nodes n
                ON n.id=json_extract(e.data_json,'$.node')
                WHERE e.type='frontier_dispatch_v1' AND json_extract(e.data_json,'$.fence')=? LIMIT 2""",
                                 (d["fence"],)).fetchall()
            if prior != 1 or len(m) != 1:
                raise ValueError("detached distributed dispatch")
            md = json.loads(m[0][0])
            work = {"node_id": md["node"], "candidate": json.loads(m[0][1]),
                    "checkpoint": md["checkpoint"], "fence": md["fence"], "lane": md["lane"], "fuel": md["fuel"]}
            if d["node"] != md["node"] or p.digest(work) != d["work"]:
                raise ValueError("distributed work mismatch")
            p.work_from(work)
            returns = store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.fence')=? LIMIT 2",
                                       (RETURN,d["fence"])).fetchall()
            receipt = store.db.execute("SELECT payload FROM m_receipts WHERE fence=?", (d["fence"],)).fetchone()
            if len(returns) > 1 or (receipt is not None and not returns):
                raise ValueError("missing or duplicate distributed return")
            if returns:
                r = json.loads(returns[0][0])
                if (set(r) != {"version","fence","node","worker","state","elapsed_ns","receipt","result","reason","local_pid"}
                        or any(r[k] != d[k] for k in ("version","fence","node","worker"))
                        or type(r["elapsed_ns"]) is not int or r["elapsed_ns"] < 1
                        or r["receipt"] != (p.digest(json.loads(receipt[0])) if receipt else None)
                        or (r["local_pid"] is not None and (d["transport"]!="local-process" or type(r["local_pid"]) is not int or r["local_pid"]<=0))):
                    raise ValueError("distributed return mismatch")
                p.hash_id(r["result"])
                if receipt:
                    payload=json.loads(receipt[0])
                    if p.work_from(work).candidate.space.name in O_SPACES:
                        from .hardware_evidence import existing
                        data=existing(store,d["fence"])
                        expected=result_hash(data["record"])
                    elif payload["failure"] is not None:
                        expected=result_hash(payload["failure"])
                    else:
                        expected=result_hash((Checkpoint(**payload["checkpoint"]),payload["done"]))
                    if r["reason"]!="receipt" or r["result"]!=expected:
                        raise ValueError("distributed result digest mismatch")
                    evidence = store.db.execute("SELECT data_json FROM events WHERE type='frontier_evidence_v1' AND json_extract(data_json,'$.fence')=?",
                                                (d["fence"],)).fetchone()
                    if evidence is None or json.loads(evidence[0])["evidence"]["result"] != r["state"]:
                        raise ValueError("distributed state mismatch")
                elif r["state"] != "interrupted" or r["reason"] not in ("stale-or-expired","hardware-disconnected"):
                    raise ValueError("unreceipted result")
        detached = store.db.execute("""SELECT 1 FROM events r WHERE r.type=? AND NOT EXISTS
            (SELECT 1 FROM events d WHERE d.type=? AND json_extract(d.data_json,'$.fence')=json_extract(r.data_json,'$.fence')) LIMIT 1""",
                                    (RETURN,DISPATCH)).fetchone()
        if detached:
            raise ValueError("detached distributed return")
        return True, "distributed unused" if not count else f"{count} sealed distributed dispatches"
    except (ValueError, KeyError, TypeError, ArithmeticError, RuntimeError, RecursionError):
        return False, "distributed audit failed"


def status(store, *, after=0, limit=50):
    if type(after) is not int or not 0 <= after < 2**63 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("bounded status page required")
    records = [{"seq": r[0], "type": r[1], **json.loads(r[2])} for r in store.db.execute(
        "SELECT seq,type,data_json FROM events WHERE type IN (?,?) AND seq>? ORDER BY seq LIMIT ?",
        (DISPATCH,RETURN,after,limit))]
    counts = dict(store.db.execute("SELECT type,COUNT(*) FROM events WHERE type IN (?,?) GROUP BY type",(DISPATCH,RETURN)))
    from .frontier import exists
    queue=dict(store.db.execute("SELECT state,COUNT(*) FROM m_nodes GROUP BY state")) if exists(store) else {}
    results=dict(store.db.execute("SELECT json_extract(data_json,'$.state'),COUNT(*) FROM events WHERE type=? GROUP BY 1",(RETURN,)))
    workers=[{"worker":r[0],"returns":r[1],"observed_wall_ns":r[2],"incomplete_or_refuted":r[3]} for r in store.db.execute("""
        SELECT json_extract(data_json,'$.worker'),COUNT(*),SUM(CAST(json_extract(data_json,'$.elapsed_ns') AS REAL)),
        SUM(CASE WHEN json_extract(data_json,'$.state') NOT IN ('ready','verified') THEN 1 ELSE 0 END)
        FROM events WHERE type=? GROUP BY 1 ORDER BY 2 DESC,1 LIMIT 16""",(RETURN,))]
    return {"version": p.VERSION, "dispatches": counts.get(DISPATCH,0), "returns": counts.get(RETURN,0),
            "worker_summary":workers,
            "queue_states":queue,"inflight":queue.get("leased",0),"result_states":results,
            "records": records, "next_after": records[-1]["seq"] if records else after}
