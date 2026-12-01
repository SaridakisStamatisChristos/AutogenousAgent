"""Fixed trusted process for declarative Q plans, not a generated-code sandbox."""
import json
import os
from pathlib import Path
import subprocess
import sys
import platform
import time
from hashlib import sha256
from . import lab_evolution_dsl as d
from .coding import bounded_run,CodeRejected,SandboxUnavailable

FILES=("lab_evolution_dsl.py","lab_evolution_ops.py","lab_evolution_verify.py",
       "lab_evolution_worker.py","math_statements.py","math_search.py","math_proof.py",
       "symbolic_invention.py","synthesis_ir.py","synthesis_search.py","synthesis_verify.py",
       "invention_spaces.py","coding.py","lab_evolution.py","graph_lab.py","store.py")

FILES_V2=(*FILES,'transfer.py')

def registry_v2():
    from .transfer import registry_digest
    return d.digest({'q_v1':d.registry_digest(),'transfer_v2':registry_digest()})

def environment():
    root=Path(__file__).resolve().parent
    return {"version":2,"registry":registry_v2(),"python":platform.python_version(),
            "implementation":platform.python_implementation(),"system":platform.system(),
            "architecture":platform.machine(),"capabilities":[d.CAPABILITY],
            "sources":{name:sha256((root/name).read_bytes()).hexdigest() for name in FILES_V2},
            "isolation":"fixed_reviewed_subprocess_v1"}

def validate_environment(e):
    if (type(e) is not dict or set(e)!={"version","registry","python","implementation","system","architecture",
        "capabilities","sources","isolation"} or type(e["version"]) is not int or e["version"] not in (1,2)
        or e["registry"]!=(d.registry_digest() if e["version"]==1 else registry_v2()) or e["capabilities"]!=[d.CAPABILITY]
        or e["isolation"]!="fixed_reviewed_subprocess_v1" or type(e["sources"]) is not dict
        or set(e["sources"])!=set(FILES if e["version"]==1 else FILES_V2)):
        raise ValueError("invalid environment contract")
    for x in e["sources"].values():d.sha(x)
    for k in ("python","implementation","system","architecture"):
        if type(e[k]) is not str or not 1<=len(e[k])<=128:raise ValueError("invalid environment metadata")
    return e

def _entry(raw):
    # Additional process-local resource ceilings where supported. The parent
    # always enforces the output bound and wall timeout.
    try:
        import resource
        for key,value in ((resource.RLIMIT_AS,512*1024**2),(resource.RLIMIT_CPU,25),(resource.RLIMIT_CORE,0)):
            soft,hard=resource.getrlimit(key)
            limit=value if hard==resource.RLIM_INFINITY else min(value,hard)
            resource.setrlimit(key,(limit,limit))
    except ImportError:pass
    from .lab_evolution_ops import execute
    x=d.load(raw)
    if type(x) is not dict or set(x)!={"plan","case"}:raise ValueError("invalid worker request")
    before=d.digest(environment())
    obs=execute(x["plan"],x["case"])
    data=d.canonical({"before":before,"after":d.digest(environment()),"observation":obs})
    if len(data)>d.MAX_WORKER_OUTPUT:raise ValueError("worker record bound")
    sys.stdout.write(data)

def execute(plan,case,*,expected_environment=None):
    # Only immutable installed source, one bounded input, no DB/path/keys passed.
    # This is process isolation for trusted operators, not a security sandbox
    # for arbitrary code. Existing J/N generated code remains Docker-only.
    raw=d.canonical({"plan":plan,"case":case})
    if len(raw)>16384:raise ValueError("worker input bound")
    code="import sys; sys.path.insert(0,sys.argv[1]); from autogenesis.lab_evolution_worker import _entry; _entry(sys.argv[2])"
    env={"PATH":os.defpath,"LC_ALL":"C"}
    if os.name=="nt" and "SYSTEMROOT" in os.environ:env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
    start=time.perf_counter_ns()
    before=d.digest(environment())
    expected=before if expected_environment is None else d.sha(expected_environment)
    def result(state,reason,observation=None,observed=None):
        return {"state":state,"reason":reason,"observation":observation,
                "environment_sha256":observed,"wall_ns":max(1,time.perf_counter_ns()-start)}
    if before!=expected:return result("unknown","environment-changed",observed=before)
    try:
        p=bounded_run([sys.executable,"-I","-B","-c",code,str(Path(__file__).resolve().parent.parent),raw],
                      env=env,timeout=plan["termination"]["timeout_seconds"],limit=d.MAX_WORKER_OUTPUT)
        if p.returncode:return result("unknown","worker-nonzero")
        data=d.load(p.stdout.decode("ascii"))
        if type(data) is not dict or set(data)!={"before","after","observation"}:
            return result("unknown","worker-output-invalid")
        a=d.sha(data["before"]);b=d.sha(data["after"]);after=d.digest(environment())
        if a!=expected or b!=expected or after!=expected:
            return result("unknown","environment-changed",observed=next(x for x in (a,b,after) if x!=expected))
        return result("observed","",data["observation"],observed=expected)
    except subprocess.TimeoutExpired:return result("unknown","worker-timeout")
    except (OSError,SandboxUnavailable):return result("unknown","worker-unavailable")
    except (CodeRejected,UnicodeError,ValueError):return result("unknown","worker-output-invalid")
