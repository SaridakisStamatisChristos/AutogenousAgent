"""O2/O3/O4: reviewed native and isolated backend dispatch. No native fallback
from a requested isolated worker. A GPU is ready only after a real smoke.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time
from types import MappingProxyType
import uuid
from . import hardware_profile as hp, hardware_kernels as k
from .coding import DockerSandbox, bounded_run, CodeRejected, SandboxUnavailable

VERSION=1
TOOLCHAIN_PROBE_TIMEOUT=20  # bounded cold startup, separate from compile/run
POLICIES=("auto","cpu","cuda")
CPP_FLAGS=("-std=c++17","-O2","-Wall","-Wextra","-pedantic-errors")
CUDA_FLAGS=("-std=c++17","-O2","-arch=native")
CUDA_THRESHOLD=131072
GPU_RESERVE=64*hp.MIB
CPU_WORKER_BYTES=32*hp.MIB
COMPILE_MEMORY=1024*hp.MIB
SMOKE=k.Task(2**32-1031,1031,65520,65520,32761)
STATES=("verified","refuted","unknown","timeout","capability-unavailable","resource-limited")


def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
def digest(x):return sha256(canonical(x).encode("ascii")).hexdigest()
def source_hash(source):return sha256(source.encode("ascii")).hexdigest()


class WorkerFailure(RuntimeError):
    def __init__(self,state,reason):
        if state not in STATES[2:]:raise ValueError("invalid failure state")
        self.state=state;self.reason=reason
        super().__init__(reason)


@dataclass(frozen=True)
class Policy:
    mode: str = "auto"
    allow_cuda: bool = False
    cuda_device: str | None = None
    cuda_image: str | None = None
    cpp_image: str | None = None
    cpu_fallback: bool = False
    max_workers: int = 4
    min_free_bytes: int = 128*hp.MIB
    def __post_init__(self):
        if self.mode not in POLICIES or type(self.mode) is not str:
            raise ValueError("unknown backend policy")
        if type(self.allow_cuda) is not bool or type(self.cpu_fallback) is not bool:
            raise ValueError("explicit boolean authority required")
        if type(self.max_workers) is not int or not 1<=self.max_workers<=4:
            raise ValueError("workers must be 1..4")
        if type(self.min_free_bytes) is not int or not 1<=self.min_free_bytes<2**63:
            raise ValueError("invalid storage reserve")
        if self.cpp_image is not None:hp.image_id(self.cpp_image)
        if self.cpu_fallback and (self.mode=="cpu" or self.cpp_image is None):
            raise ValueError("CUDA fallback requires an explicitly pinned isolated C++ image")
        if self.allow_cuda:
            hp.gpu_id(self.cuda_device);hp.image_id(self.cuda_image)
            if self.mode=="cpu":raise ValueError("CPU-only policy cannot authorize CUDA")
        elif self.cuda_device is not None or self.cuda_image is not None:
            raise ValueError("CUDA image/device requires explicit --allow-cuda")


@dataclass(frozen=True)
class ResourcePlan:
    workers: int
    tile_blocks: int
    estimated_host_bytes: int
    estimated_device_bytes: int
    cpu_slots: int
    disk_reserve: int
    timeout_seconds: int


@dataclass(frozen=True)
class Backend:
    name: str
    abi: str
    numeric: str
    contract: str
    isolation: str
    requirements: tuple
    flags: tuple
    min_batch: int
    source_sha256: str | None
    execute_hook: str
    verify_hook: str = "independent_direct_modular_oracle"
    build_hook: str = "fixed_reviewed_source_or_native"
    cost_model: str = "bounded_block_count_and_resource_plan_v1"


REGISTRY=MappingProxyType({
    "cpu":Backend("cpu",k.ABI,"exact unsigned integers","modular_blocks",
        "reviewed_native_only",("CPU",),(),1,None,"reviewed_python_recurrence"),
    "cpp":Backend("cpp",k.ABI,"exact unsigned integers","modular_blocks",
        "pinned_readonly_container",("local pinned C++ image","compiler","memory"),
        CPP_FLAGS,1,source_hash(k.CPP_SOURCE),"isolated_cpp"),
    "cuda":Backend("cuda",k.ABI,"exact unsigned integers","modular_blocks",
        "pinned_readonly_single_device_container",("explicit permission","host NVIDIA","isolated UUID",
        "pinned CUDA image","nvcc","real smoke","VRAM"),CUDA_FLAGS,CUDA_THRESHOLD,
        source_hash(k.CUDA_SOURCE),"isolated_cuda"),
})


def resource_plan(profile,t,policy,backend):
    if backend not in REGISTRY:raise ValueError("unknown backend")
    if profile.disk_free is None or profile.disk_free<policy.min_free_bytes+hp.MIB:
        raise WorkerFailure("resource-limited","disk-reserve")
    blocks=(t.n+k.BLOCK-1)//k.BLOCK
    if backend=="cpu":
        mem=profile.memory_available
        if mem is not None and mem<CPU_WORKER_BYTES:
            raise WorkerFailure("resource-limited","host-memory")
        slots=min(profile.effective_cpus,policy.max_workers,4)
        workers=max(1,min(slots,mem//CPU_WORKER_BYTES if mem is not None else 1))
        if t.n<CUDA_THRESHOLD:workers=1
        # Each worker gets at most one quarter of a maximal task. Split at
        # block boundaries; do not make a queue proportional to search rank.
        tile=max(1,(blocks+workers-1)//workers)
        return ResourcePlan(workers,tile,workers*CPU_WORKER_BYTES,0,slots,policy.min_free_bytes,8)
    if profile.memory_available is None or profile.memory_available<COMPILE_MEMORY:
        raise WorkerFailure("resource-limited","compiler-host-memory")
    device_bytes=40+4*blocks if backend=="cuda" else 0
    return ResourcePlan(1,blocks,COMPILE_MEMORY,device_bytes,1,policy.min_free_bytes,35)


def _json(raw):
    def pairs(xs):
        d={}
        for key,v in xs:
            if key in d:raise ValueError("duplicate worker JSON key")
            d[key]=v
        return d
    def bad(_):raise ValueError("nonfinite worker JSON")
    try:
        if len(raw)>16384:raise ValueError("worker output bound")
        return json.loads(raw.decode("ascii"),object_pairs_hook=pairs,parse_constant=bad)
    except (ValueError,UnicodeError,RecursionError) as e:
        raise WorkerFailure("unknown","malformed-worker-output") from e


class Isolated:
    """A fixed reviewed toolchain and kernel; not a candidate execution API."""
    def __init__(self,image,device=None):
        self.image=hp.image_id(image)
        self.device=hp.gpu_id(device) if device is not None else None
        self.docker=DockerSandbox(image=image)

    def pin(self):
        try:
            r=bounded_run([self.docker.executable,"image","inspect","--format","{{.Id}}",self.image],
                          env=self.docker._env(),timeout=4,limit=4096)
            if r.returncode or r.stdout.decode("ascii").strip()!=self.image:
                raise WorkerFailure("capability-unavailable","local-image-unavailable")
        except (OSError,UnicodeError,CodeRejected,SandboxUnavailable,subprocess.TimeoutExpired) as e:
            raise WorkerFailure("capability-unavailable","local-image-probe-failed") from e

    def _invoke(self,entry,args,root=None,timeout=8):
        name="autogenesis-o-"+uuid.uuid4().hex[:16]
        cmd=[self.docker.executable,"run","--rm","--pull=never","--name",name,
             "--network=none","--read-only","--cap-drop=ALL","--log-driver=none",
             "--security-opt=no-new-privileges","--user=65534:65534",
             "--pids-limit=64","--cpus=1","--memory=1g","--memory-swap=1g",
             "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=128m","--env","HOME=/tmp"]
        if self.device:
            cmd+=["--gpus","device="+self.device,"--env","NVIDIA_DRIVER_CAPABILITIES=compute,utility"]
        if root is not None:
            cmd+=["--workdir=/work","--mount",f"type=bind,source={root},target=/work,readonly"]
        cmd+=["--entrypoint",entry,self.image,*args]
        try:
            p=bounded_run(cmd,env=self.docker._env(),timeout=timeout,limit=16384)
            if p.returncode:
                err=p.stderr.decode("ascii","replace").lower()
                if p.returncode in (125,126,127):raise WorkerFailure("capability-unavailable","isolated-start-or-toolchain")
                if p.returncode==5 or "out of memory" in err:
                    raise WorkerFailure("resource-limited","gpu-or-worker-memory")
                if "device lost" in err or "device is unavailable" in err:
                    raise WorkerFailure("capability-unavailable","device-lost")
                raise WorkerFailure("unknown","isolated-compile-or-runtime-failed")
            return p.stdout
        except BaseException as e:
            try:bounded_run([self.docker.executable,"rm","-f",name],env=self.docker._env(),timeout=4,limit=4096)
            except (OSError,CodeRejected,SandboxUnavailable,subprocess.TimeoutExpired):pass
            if isinstance(e,subprocess.TimeoutExpired):raise WorkerFailure("timeout","isolated-timeout") from e
            if isinstance(e,(OSError,CodeRejected,SandboxUnavailable)):
                raise WorkerFailure("capability-unavailable","isolated-transport") from e
            raise

    def visible(self):
        if not self.device:return False
        raw=self._invoke("nvidia-smi",["--query-gpu=uuid","--format=csv,noheader,nounits"])
        try:return raw.decode("ascii").strip().splitlines()==[self.device]
        except UnicodeError:return False

    def compiler(self,backend):
        tool="nvcc" if backend=="cuda" else "g++"
        raw=self._invoke(tool,["--version"],timeout=TOOLCHAIN_PROBE_TIMEOUT)
        try:lines=raw.decode("ascii").strip().splitlines()
        except UnicodeError as e:raise WorkerFailure("unknown","malformed-compiler-version") from e
        if not lines or len(raw)>4096:raise WorkerFailure("capability-unavailable","missing-compiler-version")
        version=" | ".join(lines)[:512]
        # Merely reporting a version is not sufficient; the smoke compiles.
        if (backend=="cuda" and "release" not in version.lower()) or (backend=="cpp" and "g++" not in version.lower()):
            raise WorkerFailure("capability-unavailable","incompatible-compiler")
        return version

    def run(self,t,backend):
        if backend not in ("cpp","cuda") or (backend=="cuda")!=bool(self.device):
            raise ValueError("device/backend mismatch")
        spec=REGISTRY[backend];source=k.CUDA_SOURCE if backend=="cuda" else k.CPP_SOURCE
        self.pin()
        with tempfile.TemporaryDirectory(prefix="autogenesis-o-") as tmp:
            root=Path(tmp);root.chmod(0o755)
            suffix="cu" if backend=="cuda" else "cpp"
            for name,data in (("kernel."+suffix,source),("task.txt"," ".join(str(x) for x in asdict(t).values())+"\n")):
                p=root/name;p.write_text(data,encoding="ascii");p.chmod(0o644)
            tool="nvcc" if backend=="cuda" else "g++"
            command=tool+" "+" ".join(spec.flags)+" /work/kernel."+suffix+" -o /tmp/kernel && /tmp/kernel"
            start=time.perf_counter_ns()
            raw=self._invoke("/bin/sh",["-c",command],root,timeout=35)
            wall=time.perf_counter_ns()-start
        result=_json(raw)
        if backend=="cpp":
            out=result;metrics={}
        else:
            if type(result) is not dict or set(result)!={"outputs","uuid","driver","runtime","free_bytes","total_bytes","allocated_bytes","h2d_ms","kernel_ms","d2h_ms"}:
                raise WorkerFailure("unknown","malformed-cuda-telemetry")
            out=result.pop("outputs");metrics=result
            if not valid_metrics(t,metrics):raise WorkerFailure("unknown","invalid-cuda-telemetry")
        if not k.valid_output(t,out):raise WorkerFailure("unknown","invalid-worker-output")
        return out,{"wall_ns":wall,"device_metrics":metrics}


def valid_metrics(t,m):
    return (type(m) is dict and set(m)=={"uuid","driver","runtime","free_bytes","total_bytes","allocated_bytes","h2d_ms","kernel_ms","d2h_ms"}
        and type(m["uuid"]) is str and hp.GPU_ID.fullmatch(m["uuid"]) is not None
        and all(type(m[x]) is int and m[x]>0 for x in ("driver","runtime","total_bytes","allocated_bytes"))
        and type(m["free_bytes"]) is int and GPU_RESERVE+m["allocated_bytes"]<=m["free_bytes"]<=m["total_bytes"]<=1024**5
        and m["allocated_bytes"]==40+4*((t.n+k.BLOCK-1)//k.BLOCK)
        and all(type(m[x]) in (int,float) and math.isfinite(m[x]) and 0<=m[x]<=35000 for x in ("h2d_ms","kernel_ms","d2h_ms")))


def capability(profile,policy,backend,*,runner_factory=Isolated):
    now=time.time_ns();expires=now+60*10**9
    if backend=="cpu":
        return hp.BackendCapability(VERSION,"cpu",now,expires,"observed",True,None,True,True,
            "Python "+__import__("platform").python_version(),"trusted-reference","ready","portable-reviewed-kernel")
    if backend not in ("cuda","cpp"):raise ValueError("unknown backend")
    cuda=backend=="cuda";image=policy.cuda_image if cuda else policy.cpp_image
    device=policy.cuda_device if cuda else None
    observed=next((x for x in profile.nvidia_devices if x.uuid==device),None) if cuda else None
    permitted=policy.allow_cuda if cuda else image is not None
    host=profile.gpu_visibility if cuda else profile.docker
    image_ready=False;worker=False;compiler=None;smoke="not-run";evidence=None;runtime=None
    def finish(state,reason):
        finished=time.time_ns()
        return hp.BackendCapability(VERSION,backend,finished,finished+60*10**9,host,permitted,image,image_ready,
            worker,compiler,smoke,state,reason,device,observed.free_bytes if observed else None,runtime,evidence)
    if not permitted:return finish("unavailable","operator-permission-required")
    if cuda and observed is None:return finish("unavailable","authorized-device-not-observed")
    if cuda and observed.free_bytes<GPU_RESERVE+4096:return finish("unavailable","insufficient-vram")
    if profile.docker!="observed":return finish("unavailable","docker-not-observed")
    if profile.memory_available is None or profile.memory_available<COMPILE_MEMORY:
        return finish("unavailable","compiler-host-memory")
    if profile.disk_free is None or profile.disk_free<policy.min_free_bytes+hp.MIB:
        return finish("unavailable","disk-reserve")
    try:
        runner=runner_factory(image,device);runner.pin();image_ready=True
        worker=runner.visible() if cuda else True
        if not worker:return finish("unavailable","isolated-device-visibility-mismatch")
        compiler=runner.compiler(backend)
        out,telemetry=runner.run(SMOKE,backend)
        if (type(telemetry) is not dict or set(telemetry)!={"wall_ns","device_metrics"}
            or type(telemetry["wall_ns"]) is not int or telemetry["wall_ns"]<=0
            or not k.valid_output(SMOKE,out)):
            smoke="unknown";return finish("unavailable","malformed-smoke-output")
        metrics=telemetry["device_metrics"]
        if cuda:
            if not valid_metrics(SMOKE,metrics) or metrics["uuid"]!=device:
                smoke="unknown";return finish("unavailable","invalid-smoke-telemetry")
            runtime=str(metrics["runtime"])
        elif metrics!={}:
            smoke="unknown";return finish("unavailable","invalid-smoke-telemetry")
        evidence={"task":asdict(SMOKE),"outputs":out,"telemetry":telemetry,
                  "source_sha256":REGISTRY[backend].source_sha256}
        if out!=k.oracle(SMOKE):
            smoke="refuted";return finish("unavailable","smoke-oracle-mismatch")
        smoke="verified";return finish("ready","isolated-computation-verified")
    except WorkerFailure as e:
        smoke="unknown";return finish("unavailable",e.reason)


def choose(profile,t,policy,caps):
    """Pure selection; no capability grant, no IO, no performance claim."""
    cpu_backend="cpp" if policy.cpp_image is not None else "cpu"
    def ready(name):return caps[name].state=="ready"
    if policy.mode in ("auto","cuda") and ready("cuda"):
        if (policy.mode=="cuda" or t.n>=CUDA_THRESHOLD):
            try:
                plan=resource_plan(profile,t,policy,"cuda")
                c=caps["cuda"]
                observed=next((d for d in profile.nvidia_devices if d.uuid==c.device),None)
                if observed and min(observed.free_bytes,c.memory_free or 0)>=GPU_RESERVE+plan.estimated_device_bytes:
                    return "cuda","authorized-qualified-batch",plan
            except WorkerFailure:
                pass
            if policy.mode=="cuda" and not policy.cpu_fallback:
                return None,"cuda-resource-limited",None
    if policy.mode=="cuda" and not policy.cpu_fallback:
        return None,"cuda-unavailable:"+caps["cuda"].reason,None
    if not ready(cpu_backend):return None,"isolated-cpu-unavailable:"+caps[cpu_backend].reason,None
    try:plan=resource_plan(profile,t,policy,cpu_backend)
    except WorkerFailure as e:return None,e.reason,None
    reason=("cpu-policy" if policy.mode=="cpu" else
            "declared-cpu-fallback" if policy.mode=="cuda" else
            "auto-below-cuda-threshold" if ready("cuda") and t.n<CUDA_THRESHOLD else
            "auto-cpu:"+caps["cuda"].reason)
    return cpu_backend,reason,plan


def attempt(t,name,cap,plan,*,runner_factory=Isolated):
    spec=REGISTRY[name];start=time.perf_counter_ns()
    try:
        if name=="cpu":
            out=k.cpu(t,plan.workers,plan.tile_blocks)
            telemetry={"wall_ns":time.perf_counter_ns()-start,"device_metrics":{}}
        else:
            runner=runner_factory(cap.image,cap.device);out,telemetry=runner.run(t,name)
        if not k.valid_output(t,out):
            raise WorkerFailure("unknown","malformed-backend-output")
        if type(telemetry) is not dict or set(telemetry)!={"wall_ns","device_metrics"} or type(telemetry["wall_ns"]) is not int or telemetry["wall_ns"]<=0:
            raise WorkerFailure("unknown","invalid-worker-telemetry")
        if (name=="cuda" and (not valid_metrics(t,telemetry["device_metrics"]) or telemetry["device_metrics"]["uuid"]!=cap.device)) or (name!="cuda" and telemetry["device_metrics"]!={}):
            raise WorkerFailure("unknown","invalid-device-telemetry")
        expected=k.oracle(t)
        state="verified" if out==expected else "refuted"
        return {"backend":name,"state":state,"reason":"" if state=="verified" else "independent-oracle-mismatch",
                "plan":asdict(plan),"outputs":out,"telemetry":telemetry,
                "backend_contract":asdict(spec),"compiler":cap.toolchain,"image":cap.image,
                "device":cap.device}
    except (WorkerFailure,subprocess.TimeoutExpired,OSError,RuntimeError,ValueError) as e:
        state=e.state if isinstance(e,WorkerFailure) else "timeout" if isinstance(e,subprocess.TimeoutExpired) else "unknown"
        reason=e.reason if isinstance(e,WorkerFailure) else "trusted-worker-failed"
        return {"backend":name,"state":state,"reason":reason,"plan":asdict(plan),"outputs":None,
                "telemetry":{"wall_ns":time.perf_counter_ns()-start,"device_metrics":{}},
                "backend_contract":asdict(spec),"compiler":cap.toolchain,"image":cap.image,"device":cap.device}


class Controller:
    def __init__(self,home,policy,*,profile_probe=hp.inspect,runner_factory=Isolated,cache=None):
        self.home=Path(home);self.policy=policy;self.probe=profile_probe;self.factory=runner_factory
        self.cache=cache or hp.CapabilityCache()
    def snapshot(self):
        p=self.probe(self.home);pol=self.policy
        # Include authorization, local device+driver, memory availability class
        # and image in the cache key; faults explicitly invalidate the cache.
        caps={"cpu":capability(p,pol,"cpu")}
        for name in ("cpp","cuda"):
            if name=="cpp" and pol.cpp_image is None:continue
            if name=="cuda" and (not pol.allow_cuda or pol.mode=="cpu"):
                caps[name]=capability(p,pol,name);continue
            dev=next((x for x in p.nvidia_devices if x.uuid==pol.cuda_device),None)
            key=(name,pol,p.gpu_visibility,p.docker,dev.uuid if dev else None,dev.driver if dev else None,
                 bool(dev and dev.free_bytes>=GPU_RESERVE+4096),
                 p.memory_available is not None and p.memory_available>=COMPILE_MEMORY,
                 p.disk_free is not None and p.disk_free>=pol.min_free_bytes+hp.MIB)
            caps[name]=self.cache.get(key,lambda:capability(p,pol,name,runner_factory=self.factory))
            if caps[name].expires_ns<=time.time_ns():
                self.cache.invalidate()
                caps[name]=self.cache.get(key,lambda:capability(p,pol,name,runner_factory=self.factory))
        return p,caps
    def run(self,t):
        p,caps=self.snapshot();pol=self.policy
        name,reason,plan=choose(p,t,pol,caps)
        runs=[]
        if name:
            r=attempt(t,name,caps[name],plan,runner_factory=self.factory);runs.append(r)
            if r["state"]!="verified":
                self.cache.invalidate()
                # Never downgrade a requested compiled CPU worker to host.
                # CUDA->CPU is an explicitly authorized change to another
                # isolated backend. Never fall back to host execution.
                if name=="cuda" and pol.cpu_fallback:
                    cpu_name="cpp"
                    try:
                        if caps[cpu_name].state=="ready":
                            cp=resource_plan(p,t,pol,cpu_name)
                            runs.append(attempt(t,cpu_name,caps[cpu_name],cp,runner_factory=self.factory))
                    except WorkerFailure:pass
        state=runs[-1]["state"] if runs else ("resource-limited" if reason in ("disk-reserve","host-memory","compiler-host-memory","cuda-resource-limited") else "capability-unavailable")
        return {"version":VERSION,"abi":k.ABI,"task":asdict(t),"policy":asdict(pol),
            "profile":asdict(p),"capabilities":{n:asdict(c) for n,c in caps.items()},
            "selection":{"backend":name,"reason":reason,"plan":asdict(plan) if plan else None},
            "attempts":runs,"state":state,"oracle_sha256":digest(k.oracle(t)),
            "scope":"finite exact block counts; no speedup or general CUDA qualification claim"}
