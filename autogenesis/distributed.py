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
    return min(limit, profile.effective_cpus, memory // p.CPU_BYTES if memory is not None else 0)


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
        local = [("local-" + str(i), None, profile, None, 0) for i in range(count)]
        path = self.cfg.distributed_config
        if path is None:
            return local
        # Read operator authority on every batch; removal/revocation applies
        # before the next dispatch. Bad config fails closed for remote work.
        try:
            config = p.RemoteConfig.load(path)
            stamp = tuple((n.worker, n.host, n.port, n.pin, n.hardware) for n in config.nodes)
            # Do not reuse readiness across a changed TLS configuration.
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
            return local + remote
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self._config = None
            self._remote = []
            self._config_stamp = None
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
        candidates.sort(key=lambda s: (s[4], s[0]))
        slot = candidates[self.cursor % len(candidates)]
        self.cursor += 1
        return slot

    def dispatch(self, work, slot):
        identity, endpoint, profile, _, latency = slot
        self.store.event(self.store.latest_tick()+1, DISPATCH, {
            "version": p.VERSION, "fence": work.fence, "node": work.node_id,
            "worker": identity, "transport": "mtls" if endpoint else "local-process",
            "peer": endpoint.pin if endpoint else None, "work": p.digest(asdict(work)),
            "profile": asdict(profile), "observed_rtt_ns": latency,
        })

    def commit(self, work, slot, result, elapsed):
        identity, endpoint, _, _, _ = slot
        if endpoint and isinstance(result, str):
            self._blocked[identity] = time.monotonic() + 10
        with self.store.atomic():
            if work.candidate.space.name in O_SPACES:
                if isinstance(result, str):
                    # A missing hardware record cannot be fabricated to close
                    # the lease. Fenced interruption retains the dispatch.
                    self.frontier.abandon(work)
                    state = "interrupted"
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
            self.store.event(self.store.latest_tick()+1, RETURN, {
                "version": p.VERSION, "fence": work.fence, "node": work.node_id,
                "worker": identity, "state": state, "elapsed_ns": elapsed,
                "receipt": p.digest(json.loads(receipt[0])) if receipt else None,
            })
        return state

    def batch(self):
        """One bounded batch, one authoritative writer; O runs alone.

        No task loses an admission or an earlier checkpoint on disconnect.
        Existing N/P synthesis/proof computation stays on the coordinator.
        """
        slots = self.inventory()
        if not slots:
            # Preserve offline fallback for the original single-worker path
            # only if its existing controller approves the resource checks.
            state = self.frontier.step()
            return [] if state is None else [state]
        limit = min(self.cfg.distributed_workers, len(slots))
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
                    f = pool.submit(execute_bounded, work)
                else:
                    f = pool.submit(run_remote, self._config.context, slot[1], work, None)
                jobs.append((work, slot, start, f))
            # Commit in dispatch order. Workers have no database handles.
            for work, slot, start, future in jobs:
                outcome = future.result()
                states.append(self.commit(work, slot, outcome, max(1, time.monotonic_ns()-start)))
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
                if (set(r) != {"version","fence","node","worker","state","elapsed_ns","receipt"}
                        or any(r[k] != d[k] for k in ("version","fence","node","worker"))
                        or type(r["elapsed_ns"]) is not int or r["elapsed_ns"] < 1
                        or r["receipt"] != (p.digest(json.loads(receipt[0])) if receipt else None)):
                    raise ValueError("distributed return mismatch")
                if receipt:
                    evidence = store.db.execute("SELECT data_json FROM events WHERE type='frontier_evidence_v1' AND json_extract(data_json,'$.fence')=?",
                                                (d["fence"],)).fetchone()
                    if evidence is None or json.loads(evidence[0])["evidence"]["result"] != r["state"]:
                        raise ValueError("distributed state mismatch")
                elif r["state"] != "interrupted":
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
    return {"version": p.VERSION, "dispatches": counts.get(DISPATCH,0), "returns": counts.get(RETURN,0),
            "records": records, "next_after": records[-1]["seq"] if records else after}
