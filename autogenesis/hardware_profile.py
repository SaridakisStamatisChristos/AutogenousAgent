"""O1: local, bounded observations; readiness is not inferred from inventory."""
from dataclasses import dataclass, asdict
from pathlib import Path
import os
import platform
import re
import shutil
import subprocess
import time
from .hardware import _read, available_memory
from .coding import bounded_run, CodeRejected, SandboxUnavailable, DockerSandbox

MIB=1024**2
GPU_ID=re.compile(r"GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")
IMAGE_ID=re.compile(r"sha256:[0-9a-f]{64}")
VERSION=1


def image_id(value):
    if type(value) is not str or IMAGE_ID.fullmatch(value) is None:
        raise ValueError("immutable local image ID required")
    return value


def gpu_id(value):
    if type(value) is not str or GPU_ID.fullmatch(value) is None:
        raise ValueError("one explicit physical NVIDIA GPU UUID required")
    return value


@dataclass(frozen=True)
class Device:
    uuid: str
    driver: str
    total_bytes: int
    free_bytes: int


@dataclass(frozen=True)
class MachineProfile:
    version: int
    observed_ns: int
    architecture: str
    system: str
    logical_cpus: int
    affinity_cpus: int
    effective_cpus: int
    memory_limit: int | None
    memory_available: int | None
    disk_free: int | None
    vector_isa: tuple
    gpu_visibility: str
    nvidia_devices: tuple
    host_nvcc: str
    docker: str
    provenance: tuple


@dataclass(frozen=True)
class BackendCapability:
    version: int
    backend: str
    observed_ns: int
    expires_ns: int
    host_visibility: str
    permission: bool
    image: str | None
    image_ready: bool
    worker_visibility: bool
    toolchain: str | None
    smoke: str
    state: str
    reason: str
    device: str | None = None
    memory_free: int | None = None
    runtime: str | None = None
    smoke_evidence: dict | None = None


def _bounded(cmd,timeout=4):
    # No shell, provider keys, remote Docker daemon, or tool installation.
    env={"PATH":os.defpath,"HOME":"/tmp","LC_ALL":"C"}
    if os.name=="nt" and "SYSTEMROOT" in os.environ:env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
    try:
        p=bounded_run(cmd,env=env,timeout=timeout,limit=16384)
        if p.returncode:return None,"probe-failed"
        return p.stdout.decode("ascii","strict"),"observed"
    except (OSError,UnicodeError,subprocess.TimeoutExpired,CodeRejected):
        return None,"probe-failed"


def parse_devices(raw):
    if type(raw) is not str or len(raw)>16384:raise ValueError("GPU inventory bound")
    out=[];seen=set()
    for line in raw.splitlines():
        if not line.strip():continue
        fields=[x.strip() for x in line.split(",")]
        if len(fields)!=4:raise ValueError("invalid NVIDIA inventory")
        uid,driver,total,free=fields;gpu_id(uid)
        if uid in seen or len(out)>=32 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",driver):
            raise ValueError("invalid GPU identity or driver")
        if not all(re.fullmatch(r"[0-9]{1,8}",x) for x in (total,free)):
            raise ValueError("invalid GPU memory")
        t,f=int(total)*MIB,int(free)*MIB
        if not 0<t<=1024**5 or not 0<=f<=t:raise ValueError("invalid GPU memory range")
        seen.add(uid);out.append(Device(uid,driver,t,f))
    return tuple(sorted(out,key=lambda x:x.uuid))


def _nvidia():
    tool=shutil.which("nvidia-smi")
    if tool is None:
        return ("driver-unavailable" if Path("/dev/nvidia0").exists() else "not-observed"),()
    raw,state=_bounded([tool,"--query-gpu=uuid,driver_version,memory.total,memory.free",
                         "--format=csv,noheader,nounits"])
    if raw is None:return "driver-probe-failed",()
    try:
        devices=parse_devices(raw)
    except ValueError:return "malformed-probe",()
    return ("observed" if devices else "not-observed"),devices


def _cgroup_roots(controller):
    """Standard Linux cgroup mounts and every visible ancestor; no arbitrary paths."""
    base=Path("/sys/fs/cgroup")
    out={base}
    if controller!="unified":out.add(base/controller)
    try:
        with open("/proc/self/cgroup","r",encoding="ascii") as f:raw=f.read(16385)
        if len(raw)>16384:return tuple(sorted(out))
        for line in raw.splitlines():
            parts=line.split(":",2)
            if len(parts)!=3:continue
            _,controllers,relative=parts
            if (controller=="unified" and controllers) or (controller!="unified" and controller not in controllers.split(",")):
                continue
            path=Path(relative)
            if not path.is_absolute() or ".." in path.parts:continue
            root=base if controller=="unified" else base/controller
            for i in range(len(path.parts)):
                out.add(root.joinpath(*path.parts[1:i+1]))
    except (OSError,UnicodeError):pass
    return tuple(sorted(out))


def _memory_constraints():
    limits=[];heads=[]
    try:
        n=os.sysconf("SC_PHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")
        if n>0:limits.append(n)
    except (OSError,ValueError,AttributeError):pass
    for group,cap_name,used_name in (("unified","memory.max","memory.current"),
                                    ("memory","memory.limit_in_bytes","memory.usage_in_bytes")):
        for root in _cgroup_roots(group):
            cap,used=_read(root/cap_name),_read(root/used_name)
            if cap and cap.isdecimal() and int(cap)<2**60:
                limit=int(cap);limits.append(limit)
                if used and used.isdecimal():heads.append(max(0,limit-int(used)))
    return min(limits,default=None),min(heads,default=None)


def _isa():
    # Report intersection only when every processor exposes a feature list.
    # No ISA-specific code is dispatched based on this informational field.
    try:
        with open("/proc/cpuinfo","r",encoding="ascii",errors="strict") as f:raw=f.read(262145)
        if len(raw)>262144:return ()
        lists=[set(line.split(":",1)[1].split()) for line in raw.splitlines()
               if ":" in line and line.split(":",1)[0].strip().lower() in ("flags","features")]
        if not lists:return ()
        return tuple(sorted(set.intersection(*lists)&{"sse2","avx","avx2","avx512f","neon","asimd","sve"}))
    except (OSError,UnicodeError):return ()


def inspect(home):
    logical=max(1,os.cpu_count() or 1)
    try:affinity=max(1,min(logical,len(os.sched_getaffinity(0))))
    except (AttributeError,OSError):affinity=logical
    effective=affinity
    for root in _cgroup_roots("unified"):
        quota=_read(root/"cpu.max")
        if quota:
            try:
                q,p=quota.split()
                if q!="max" and int(q)>0 and int(p)>0:effective=min(effective,max(1,int(q)//int(p)))
            except ValueError:pass
    for root in _cgroup_roots("cpu"):
        q,p=_read(root/"cpu.cfs_quota_us"),_read(root/"cpu.cfs_period_us")
        if q and p and q.isdecimal() and p.isdecimal() and int(q)>0 and int(p)>0:
            effective=min(effective,max(1,int(q)//int(p)))
    location=Path(home).absolute()
    while not location.exists() and location!=location.parent:location=location.parent
    try:disk=shutil.disk_usage(location).free
    except OSError:disk=None
    visibility,devices=_nvidia()
    nvcc="not-observed"
    if devices:
        compiler=shutil.which("nvcc")
        if compiler:
            raw,state=_bounded([compiler,"--version"])
            nvcc=raw.strip().splitlines()[-1][:160] if raw and raw.strip() else state
    memory=available_memory();cap,head=_memory_constraints()
    candidates=[x for x in (memory,cap,head) if x is not None]
    # A limit alone is not available memory: require either headroom or OS availability.
    memory=min(candidates) if memory is not None or head is not None else None
    return MachineProfile(VERSION,time.time_ns(),platform.machine(),platform.system(),logical,
        affinity,effective,cap,memory,disk,_isa(),visibility,devices,nvcc,
        "observed" if shutil.which("docker") else "unavailable",
        ("platform","affinity/cgroup","sysconf/cgroup","disk_usage","proc_cpuinfo","bounded_nvidia_smi"))


class CapabilityCache:
    """Process-local monotonic TTL. Never persist authorization across sessions."""
    def __init__(self,ttl=60,clock=time.monotonic):
        if type(ttl) is not int or not 1<=ttl<=300:raise ValueError("capability TTL")
        self.ttl=ttl;self.clock=clock;self.entries={}
    def get(self,key,probe):
        now=self.clock();entry=self.entries.get(key)
        if entry is not None and now-entry[0]<self.ttl:return entry[1]
        value=probe()
        # At most one entry per backend per controller in normal operation.
        if len(self.entries)>=8:self.entries.clear()
        self.entries[key]=(self.clock(),value);return value
    def invalidate(self):self.entries.clear()
