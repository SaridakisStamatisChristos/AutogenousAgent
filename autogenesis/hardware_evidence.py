"""O5: coordinator-owned evidence validation and durable fenced linkage.

Audit rechecks exact mathematical outputs, selection and authority. Historical
physical telemetry is recorded by the trusted worker; replay does not claim
to re-observe the old device. No candidate controls timing or evidence.
"""
from dataclasses import asdict
import json
from . import hardware_profile as hp, hardware_backend as hb, hardware_kernels as k

EVENT="hardware_run_v1"
DISPATCH="hardware_dispatch_v1"
SPACE="o_modular"
MAX_RECORD=65536
KEYS={"version","abi","task","policy","profile","capabilities","selection","attempts","state","oracle_sha256","scope"}


def same(a,b):return hb.canonical(a)==hb.canonical(b)
def _positive(x):return type(x) is int and x>0
def _natural(x):return type(x) is int and 0<=x<2**63
def _optional(x):return x is None or _natural(x)


def decode_profile(data):
    if type(data) is not dict or set(data)!=set(hp.MachineProfile.__dataclass_fields__):
        raise ValueError("invalid machine profile")
    if type(data["nvidia_devices"]) not in (list,tuple):
        raise ValueError("invalid GPU inventory")
    devices=tuple(hp.Device(**x) for x in data["nvidia_devices"])
    profile=hp.MachineProfile(**{**data,"nvidia_devices":devices,
        "vector_isa":tuple(data["vector_isa"]),"provenance":tuple(data["provenance"])})
    if (type(profile.version) is not int or profile.version!=hp.VERSION or not _positive(profile.observed_ns)
        or not all(_positive(x) for x in (profile.logical_cpus,profile.affinity_cpus,profile.effective_cpus))
        or not profile.effective_cpus<=profile.affinity_cpus<=profile.logical_cpus
        or not all(_optional(x) for x in (profile.memory_available,profile.memory_limit,profile.disk_free))
        or (profile.memory_limit is not None and profile.memory_available is not None and profile.memory_available>profile.memory_limit)
        or profile.docker not in ("observed","unavailable")
        or profile.gpu_visibility not in ("observed","not-observed","driver-unavailable","driver-probe-failed","malformed-probe")
        or bool(devices)!=(profile.gpu_visibility=="observed") or len(devices)>32
        or len({d.uuid for d in devices})!=len(devices)
        or any(type(x) is not str or len(x)>160 for x in (profile.architecture,profile.system,profile.host_nvcc,*profile.vector_isa,*profile.provenance))
        or not set(profile.vector_isa)<={"sse2","avx","avx2","avx512f","neon","asimd","sve"}):
        raise ValueError("invalid profile bounds")
    if len(profile.provenance)>16 or len(profile.vector_isa)>8:raise ValueError("profile metadata bounds")
    for d in devices:
        hp.gpu_id(d.uuid)
        if (type(d.driver) is not str or not hp.re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",d.driver)
            or not _positive(d.total_bytes) or not _natural(d.free_bytes) or not d.free_bytes<=d.total_bytes<=1024**5):
            raise ValueError("invalid device inventory")
    return profile


def telemetry(t,data,name,successful):
    if type(data) is not dict or set(data)!={"wall_ns","device_metrics"} or not _positive(data["wall_ns"]):
        return False
    return hb.valid_metrics(t,data["device_metrics"]) if name=="cuda" and successful else data["device_metrics"]=={}


def decode_caps(profile,policy,data):
    if type(data) is not dict or set(data)!={"cpu","cuda"}|({"cpp"} if policy.cpp_image else set()):
        raise ValueError("invalid capability set")
    result={}
    for name,obj in data.items():
        if type(obj) is not dict or set(obj)!=set(hp.BackendCapability.__dataclass_fields__):
            raise ValueError("invalid capability fields")
        c=hp.BackendCapability(**obj);result[name]=c
        if (type(c.version) is not int or c.version!=hp.VERSION or c.backend!=name
            or not _positive(c.observed_ns) or c.expires_ns!=c.observed_ns+60*10**9
            or any(type(x) is not bool for x in (c.permission,c.image_ready,c.worker_visibility))
            or c.state not in ("ready","unavailable") or type(c.reason) is not str or not 1<=len(c.reason)<=160
            or (c.toolchain is not None and (type(c.toolchain) is not str or not 1<=len(c.toolchain)<=512))
            or not _optional(c.memory_free)):
            raise ValueError("invalid capability metadata")
        if name=="cpu":
            if (not c.permission or not c.image_ready or not c.worker_visibility or c.image is not None or c.device is not None
                or c.smoke!="trusted-reference" or c.state!="ready" or c.reason!="portable-reviewed-kernel"
                or c.host_visibility!="observed" or c.runtime is not None or c.memory_free is not None
                or c.smoke_evidence is not None or not c.toolchain or not c.toolchain.startswith("Python ")):
                raise ValueError("invalid CPU capability")
            continue
        cuda=name=="cuda";device=policy.cuda_device if cuda else None
        image=policy.cuda_image if cuda else policy.cpp_image
        permission=policy.allow_cuda if cuda else image is not None
        host=profile.gpu_visibility if cuda else profile.docker
        if (c.permission!=permission or c.image!=image or c.device!=device or c.host_visibility!=host
            or c.smoke not in ("not-run","unknown","refuted","verified")
            or (c.worker_visibility and not c.image_ready)
            or (c.image_ready and not permission)):
            raise ValueError("capability authority or state mismatch")
        if image is not None:hp.image_id(image)
        observed=next((x for x in profile.nvidia_devices if x.uuid==device),None) if cuda else None
        if not cuda and (c.memory_free is not None or c.runtime is not None):
            raise ValueError("CPU compiler claims GPU resources")
        if cuda and c.memory_free is not None and (observed is None or c.memory_free>observed.total_bytes):
            raise ValueError("GPU memory provenance mismatch")
        evidence=c.smoke_evidence
        if evidence is not None:
            if (type(evidence) is not dict or set(evidence)!={"task","outputs","telemetry","source_sha256"}
                or not same(evidence["task"],asdict(hb.SMOKE)) or evidence["source_sha256"]!=hb.REGISTRY[name].source_sha256
                or not k.valid_output(hb.SMOKE,evidence["outputs"])
                or not telemetry(hb.SMOKE,evidence["telemetry"],name,True)):
                raise ValueError("malformed smoke evidence")
            agrees=evidence["outputs"]==k.oracle(hb.SMOKE)
            if agrees!=(c.smoke=="verified"):raise ValueError("smoke result mismatch")
            if cuda and (c.runtime!=str(evidence["telemetry"]["device_metrics"]["runtime"]) or evidence["telemetry"]["device_metrics"]["uuid"]!=device):
                raise ValueError("runtime provenance mismatch")
        elif c.smoke in ("verified","refuted"):raise ValueError("missing smoke evidence")
        if c.state=="ready":
            if (not permission or not c.image_ready or not c.worker_visibility or not c.toolchain
                or not c.toolchain.strip() or c.smoke!="verified" or evidence is None
                or c.reason!="isolated-computation-verified" or profile.docker!="observed"
                or (cuda and (observed is None or c.memory_free is None or c.memory_free<hb.GPU_RESERVE+4096))):
                raise ValueError("unqualified backend marked ready")
        elif c.smoke=="verified":raise ValueError("verified smoke marked unavailable")
    return result


def _attempt(t,r,name,cap,plan):
    fields={"backend","state","reason","plan","outputs","telemetry","backend_contract","compiler","image","device"}
    if (type(r) is not dict or set(r)!=fields or r["backend"]!=name or r["state"] not in hb.STATES
        or not same(r["plan"],asdict(plan)) or not same(r["backend_contract"],asdict(hb.REGISTRY[name]))
        or r["compiler"]!=cap.toolchain or r["image"]!=cap.image or r["device"]!=cap.device
        or type(r["reason"]) is not str or len(r["reason"])>160):
        raise ValueError("backend attempt contract mismatch")
    state=r["state"];out=r["outputs"]
    if state in ("verified","refuted"):
        if (not k.valid_output(t,out) or (out==k.oracle(t))!=(state=="verified")
            or r["reason"]!=("" if state=="verified" else "independent-oracle-mismatch")
            or not telemetry(t,r["telemetry"],name,True)
            or (name=="cuda" and r["telemetry"]["device_metrics"]["uuid"]!=cap.device)):
            raise ValueError("independent result or telemetry mismatch")
    elif out is not None or not r["reason"] or not telemetry(t,r["telemetry"],name,False):
        raise ValueError("invalid incomplete attempt")


def verify_record(record,expected_task=None):
    try:
        if type(record) is not dict or set(record)!=KEYS or len(hb.canonical(record))>MAX_RECORD:
            return False
        t=k.Task(**record["task"]);policy=hb.Policy(**record["policy"])
        if (type(record["version"]) is not int or record["version"]!=hb.VERSION or record["abi"]!=k.ABI
            or (expected_task is not None and t!=expected_task)
            or record["scope"]!="finite exact block counts; no speedup or general CUDA qualification claim"
            or record["oracle_sha256"]!=hb.digest(k.oracle(t))):
            return False
        p=decode_profile(record["profile"]);caps=decode_caps(p,policy,record["capabilities"])
        name,reason,plan=hb.choose(p,t,policy,caps)
        if not same(record["selection"],{"backend":name,"reason":reason,"plan":asdict(plan) if plan else None}):
            return False
        runs=record["attempts"]
        if type(runs) is not list or len(runs)>2:return False
        if name is None:
            expected="resource-limited" if reason in ("disk-reserve","host-memory","compiler-host-memory","cuda-resource-limited") else "capability-unavailable"
            return not runs and record["state"]==expected
        if not runs:return False
        _attempt(t,runs[0],name,caps[name],plan)
        if len(runs)==2:
            if name!="cuda" or not policy.cpu_fallback or runs[0]["state"]=="verified":return False
            cpu_name="cpp"
            if caps[cpu_name].state!="ready":return False
            _attempt(t,runs[1],cpu_name,caps[cpu_name],hb.resource_plan(p,t,policy,cpu_name))
        return record["state"]==runs[-1]["state"]
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,RuntimeError,RecursionError):return False


def failure_for(record):
    state=record["state"]
    return None if state=="verified" else "unknown" if state=="refuted" else state


def data_for(work,record):
    if work.candidate.space.name!=SPACE or not verify_record(record,k.task_for(work.candidate.rank)):
        raise ValueError("hardware evidence failed independent verification")
    return {"version":1,"node":work.node_id,"fence":work.fence,"candidate":work.candidate.key,"record":record}


def existing(store,fence):
    rows=store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.fence')=? LIMIT 2",(EVENT,fence)).fetchall()
    if len(rows)>1:raise ValueError("duplicate hardware evidence")
    return json.loads(rows[0][0]) if rows else None


def dispatch_data(work,policy):
    if work.candidate.space.name!=SPACE or type(policy) is not hb.Policy:
        raise ValueError("invalid hardware dispatch")
    return {"version":1,"node":work.node_id,"fence":work.fence,"candidate":work.candidate.key,"policy":asdict(policy)}


def dispatch(store,work,policy):
    store.event(store.latest_tick()+1,DISPATCH,dispatch_data(work,policy))


def _dispatch(store,fence):
    rows=store.db.execute("SELECT data_json FROM events WHERE type=? AND json_extract(data_json,'$.fence')=? LIMIT 2",(DISPATCH,fence)).fetchall()
    if len(rows)!=1:raise ValueError("missing or duplicate hardware policy seal")
    return json.loads(rows[0][0])


def seal(store,work,record,failure):
    d=data_for(work,record)
    if (existing(store,work.fence) is not None or failure_for(record)!=failure
        or not same(_dispatch(store,work.fence),dispatch_data(work,hb.Policy(**record["policy"])))):
        raise ValueError("hardware completion evidence conflict")
    store.event(store.latest_tick()+1,EVENT,d)


def audit(store):
    try:
        from .frontier import exists
        from .frontier_spaces import CandidateIdentity
        count=store.db.execute("SELECT COUNT(*) FROM events WHERE type=?",(EVENT,)).fetchone()[0]
        dispatch_count=store.db.execute("SELECT COUNT(*) FROM events WHERE type=?",(DISPATCH,)).fetchone()[0]
        if not exists(store):
            if count or dispatch_count:raise ValueError("hardware journal without frontier")
            return True,"hardware unused"
        expected_dispatches=0
        for row in store.db.execute("""SELECT e.data_json,n.encoding FROM events e JOIN m_nodes n
            ON n.id=json_extract(e.data_json,'$.node') WHERE e.type='frontier_dispatch_v1' AND n.space=?""",(SPACE,)):
            expected_dispatches+=1;md=json.loads(row["data_json"]);d=_dispatch(store,md["fence"])
            c=CandidateIdentity.decode(row["encoding"]);policy=hb.Policy(**d["policy"])
            if not same(d,{"version":1,"node":md["node"],"fence":md["fence"],"candidate":c.key,"policy":asdict(policy)}):
                raise ValueError("hardware policy dispatch mismatch")
        if expected_dispatches!=dispatch_count:raise ValueError("detached hardware policy seal")
        expected=0
        for row in store.db.execute("SELECT r.fence,r.node_id,r.payload,n.encoding FROM m_receipts r JOIN m_nodes n ON n.id=r.node_id WHERE n.space=? ORDER BY r.fence",(SPACE,)):
            expected+=1;d=existing(store,row["fence"])
            c=CandidateIdentity.decode(row["encoding"]);payload=json.loads(row["payload"])
            if (d is None or set(d)!={"version","node","fence","candidate","record"} or type(d["version"]) is not int or d["version"]!=1
                or not same(d["node"],row["node_id"]) or not same(d["fence"],row["fence"]) or d["candidate"]!=c.key
                or not verify_record(d["record"],k.task_for(c.rank))
                or not same(d["record"]["policy"],_dispatch(store,row["fence"])["policy"])
                or failure_for(d["record"])!=payload["failure"]
                or (payload["failure"] is None and (payload["done"] is not True or payload["checkpoint"]!={"version":1,"position":1,"value":1}))):
                raise ValueError("hardware receipt evidence mismatch")
        if expected!=count:raise ValueError("detached hardware evidence")
        return True,"hardware unused" if not count else f"{count} sealed hardware dispatch records"
    except (ValueError,TypeError,KeyError,ArithmeticError,RuntimeError,RecursionError):return False,"hardware audit: invalid or detached evidence"


def page(store,after=0,limit=20):
    if not _natural(after) or type(limit) is not int or not 1<=limit<=50:raise ValueError("bounded hardware page")
    rows=[{"seq":r["seq"],**json.loads(r["data_json"])} for r in store.db.execute(
        "SELECT seq,data_json FROM events WHERE type=? AND seq>? ORDER BY seq LIMIT ?",(EVENT,after,limit))]
    return {"version":1,"rows":rows,"next_after":rows[-1]["seq"] if rows else after}
