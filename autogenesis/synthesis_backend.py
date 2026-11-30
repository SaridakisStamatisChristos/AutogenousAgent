"""N4: isolated reviewed lowering adapter, never a native fallback."""
from hashlib import sha256
import json
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from .coding import DockerSandbox, SandboxUnavailable, CodeRejected, bounded_run
from . import synthesis_ir as ir, synthesis_lower as lower, synthesis_verify as verify

IMAGE=re.compile(r"sha256:[0-9a-f]{64}")
BACKENDS=("python","cpp")
VERSION=1
TOOLCHAIN_PROBE_TIMEOUT=20  # bounded cold container startup, not candidate runtime


def text_hash(s):return sha256(s.encode("utf-8")).hexdigest()


def validate_image(image):
    if type(image) is not str or IMAGE.fullmatch(image) is None:
        raise ValueError("explicit local immutable image ID required")
    return image


class Backend:
    def __init__(self,image,*,executable="docker",timeout=30):
        self.image=validate_image(image)
        if type(timeout) not in (int,float) or not 1<=timeout<=60:
            raise ValueError("invalid backend timeout")
        self.timeout=timeout;self.docker=DockerSandbox(image=image,executable=executable)
    def pin(self):
        try:
            r=bounded_run([self.docker.executable,"image","inspect","--format","{{.Id}}",self.image],
                          env=self.docker._env(),timeout=4,limit=4096)
            if r.returncode or r.stdout.decode("ascii").strip()!=self.image:
                raise SandboxUnavailable("local pinned image unavailable")
        except (OSError,UnicodeError,subprocess.TimeoutExpired,CodeRejected) as exc:
            raise SandboxUnavailable("local pinned image probe failed") from exc
    def _invoke(self,lang,entry,args,root=None,timeout=None):
        container="autogenesis-n-"+uuid.uuid4().hex[:16]
        cmd=[self.docker.executable,"run","--rm","--pull=never","--name",container,
             "--network=none","--read-only","--cap-drop=ALL","--log-driver=none",
             "--security-opt=no-new-privileges","--user=65534:65534",
             "--pids-limit=64","--cpus=1","--memory=512m","--memory-swap=512m",
             "--tmpfs=/tmp:rw,exec,nosuid,nodev,size=64m","--env","HOME=/tmp"]
        if root is not None:
            cmd.extend(["--workdir=/work","--mount",f"type=bind,source={root},target=/work,readonly"])
        cmd.extend(["--entrypoint",entry,self.image,*args])
        try:
            r=bounded_run(cmd,env=self.docker._env(),timeout=timeout or self.timeout,limit=65536)
            if r.returncode==125:raise SandboxUnavailable("isolated backend could not start")
            if r.returncode:raise CodeRejected("isolated compiler/runtime returned nonzero")
            return r.stdout
        except BaseException as exc:
            try:bounded_run([self.docker.executable,"rm","-f",container],env=self.docker._env(),timeout=5,limit=4096)
            except (OSError,subprocess.TimeoutExpired,CodeRejected,SandboxUnavailable):pass
            if isinstance(exc,subprocess.TimeoutExpired):raise CodeRejected("isolated backend timed out") from exc
            if isinstance(exc,OSError):raise SandboxUnavailable("Docker executable unavailable") from exc
            raise
    def run(self,program,inputs,lang):
        if lang not in BACKENDS:raise ValueError("unsupported backend")
        source=lower.lower(program,lang)
        inp=lower.encode_inputs(program["domain"],inputs)
        self.pin()
        entry="python" if lang=="python" else "g++"
        try:
            versions=self._invoke(lang,entry,["--version"],timeout=TOOLCHAIN_PROBE_TIMEOUT).decode("utf-8").splitlines()
        except (CodeRejected,UnicodeError) as exc:
            raise SandboxUnavailable("local pinned toolchain unavailable") from exc
        if not versions or not versions[0]:raise SandboxUnavailable("local pinned toolchain unavailable")
        compiler=versions[0][:256]
        with tempfile.TemporaryDirectory(prefix="autogenesis-n-") as tmp:
            root=Path(tmp);root.chmod(0o755)
            # No database, hidden answers, environment keys or other candidate
            # artifacts are mounted. Only current public inputs and fixed source.
            names={"candidate.py" if lang=="python" else "candidate.cpp":source,
                   "cases.json" if lang=="python" else "cases.txt":ir.canonical(inputs) if lang=="python" else inp}
            for name,data in names.items():
                p=root/name;p.write_text(data,encoding="utf-8");p.chmod(0o644)
            start=time.perf_counter_ns()
            if lang=="python":
                raw=self._invoke(lang,"python",["-I","-B","/work/candidate.py"],root)
                flags=["-I","-B"]
            else:
                flags=list(lower.FLAGS)
                # Constant trusted shell command; no model-supplied flags or
                # paths. Compilation and execution both inside this container.
                command="g++ "+" ".join(flags)+" /work/candidate.cpp -o /tmp/candidate && /tmp/candidate"
                raw=self._invoke(lang,"/bin/sh",["-c",command],root)
            elapsed=time.perf_counter_ns()-start
        try:outputs=ir.strict_load(raw.decode("utf-8"))
        except (ValueError,UnicodeError) as exc:raise CodeRejected("invalid backend JSON") from exc
        record=observation(program,inputs,lang,outputs)
        return {**record,"image_id":self.image,"compiler":compiler,"flags":flags,
                "wall_ns":elapsed,"limits":{"cpus":1,"memory_mib":512,"pids":64,"timeout_seconds":self.timeout},
                "scope":"compile and execution in isolated local container; wall includes Docker startup"}


def observation(program,inputs,lang,outputs):
    if lang not in BACKENDS or type(outputs) is not list or len(outputs)!=len(inputs):
        raise CodeRejected("backend output count mismatch")
    if len(ir.canonical(outputs))>65536:raise CodeRejected("backend result bound")
    expected=[verify.reference(program["domain"],c) for c in inputs]
    interpreted=[ir.evaluate(program,c)[0] for c in inputs]
    failures=[{"index":i,"input":c,"actual":a,"reference":r,"interpreter":p}
              for i,(c,a,r,p) in enumerate(zip(inputs,outputs,expected,interpreted))
              if ir.canonical(a)!=ir.canonical(r) or ir.canonical(a)!=ir.canonical(p)]
    return {"version":VERSION,"backend":lang,"source_sha256":text_hash(lower.lower(program,lang)),
            "input_sha256":ir.digest(inputs),"oracle_sha256":ir.digest(expected),
            "outputs":outputs,"all_passed":not failures,"counterexamples":failures}


def verify_observation(program,inputs,obs):
    """Independent host comparison. Timing is telemetry, never a proof field."""
    try:
        lang=obs["backend"];expected=observation(program,inputs,lang,obs["outputs"])
        if any(ir.canonical(obs[k])!=ir.canonical(v) for k,v in expected.items()):return False
        validate_image(obs["image_id"])
        flags=["-I","-B"] if lang=="python" else list(lower.FLAGS)
        return (set(obs)==set(expected)|{"image_id","compiler","flags","wall_ns","limits","scope"}
            and obs["flags"]==flags and type(obs["compiler"]) is str and 0<len(obs["compiler"])<=256
            and type(obs["wall_ns"]) is int and obs["wall_ns"]>0
            and type(obs["limits"]) is dict and set(obs["limits"])=={"cpus","memory_mib","pids","timeout_seconds"}
            and type(obs["limits"]["cpus"]) is int and obs["limits"]["cpus"]==1
            and type(obs["limits"]["memory_mib"]) is int and obs["limits"]["memory_mib"]==512
            and type(obs["limits"]["pids"]) is int and obs["limits"]["pids"]==64
            and type(obs["limits"]["timeout_seconds"]) in (int,float) and 1<=obs["limits"]["timeout_seconds"]<=60
            and obs["scope"]=="compile and execution in isolated local container; wall includes Docker startup")
    except (ValueError,TypeError,KeyError,ArithmeticError,CodeRejected):return False
