"""M4: bounded offline observations; observation never grants execution rights."""
import os
import platform
import shutil
import sys
from pathlib import Path


def _read(path):
    try:
        with Path(path).open("r", encoding="ascii") as f:
            return f.read(256).strip()
    except (OSError, UnicodeError):
        return None


def inspect(home):
    cpu = os.cpu_count()
    try:
        cpu = min(cpu or 1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        pass
    quota = _read("/sys/fs/cgroup/cpu.max")
    if quota:
        try:
            q, period = quota.split()
            if q != "max" and int(q)>0 and int(period)>0:
                cpu = min(cpu or 1, max(1, int(q)//int(period)))
        except ValueError:
            pass
    memory = available_memory()
    location = Path(home)
    while not location.exists() and location != location.parent:
        location = location.parent
    try:
        free = shutil.disk_usage(location).free
    except OSError:
        free = None
    tools = {name: {"state": "observed" if shutil.which(name) else "unavailable"}
             for name in ("docker", "cc", "c++", "nvcc", "nvidia-smi")}
    # The existing local-socket-only adapter performs a bounded image check.
    from .coding import DockerSandbox
    docker_ready=tools['docker']['state']=='observed' and DockerSandbox().available()
    gpu_device=Path('/dev/nvidia0').exists()
    return {"version": 1, "os": platform.system(), "architecture": platform.machine(),
            "python": platform.python_version(), "cpu_count": cpu,
            "memory_available": memory, "disk_free": free, "tools": tools,
            "docker_readiness": "observed" if docker_ready else "unavailable",
            "gpu_device": "observed" if gpu_device else "unknown",
            "cuda_execution": "unauthorized", "backend": "cpu",
            "reason": "Campaign M authorizes reviewed CPU kernels only; no CUDA dispatch"}


def available_memory():
    memory = None
    try:
        memory = os.sysconf("SC_AVPHYS_PAGES")*os.sysconf("SC_PAGE_SIZE")
        if memory < 0:
            memory = None
    except (OSError, ValueError, AttributeError):
        pass
    cap = _read("/sys/fs/cgroup/memory.max")
    used = _read("/sys/fs/cgroup/memory.current")
    if cap and used and cap.isdecimal() and used.isdecimal():
        available = max(0, int(cap)-int(used))
        memory = min(memory, available) if memory is not None else available
    return memory
