"""Autonomous coding laboratory. Untrusted programs run ONLY in hardened Docker.

The host generates immutable challenge tests and calculates reference outputs.
No generated source executes in the orchestrator process. Docker is an OS
isolation boundary, not a mathematical proof of safety; do not give this host
user Docker access if the host contains secrets or production workloads.
"""
from __future__ import annotations
import ast
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import uuid
import threading
import time
from dataclasses import dataclass
from pathlib import Path


class SandboxUnavailable(RuntimeError):
    pass


class CodeRejected(ValueError):
    pass


@dataclass(frozen=True)
class Challenge:
    name: str
    specification: str


CHALLENGES = (
    Challenge('stable_deduplication', 'Input: JSON array of integers. Return an array containing each distinct integer exactly once, in first-seen order.'),
    Challenge('longest_increasing_contiguous_run', 'Input: JSON array of integers. Return length of longest strictly increasing contiguous run; return 0 for empty input.'),
    Challenge('balanced_brackets', 'Input: string containing only ()[]{}. Return true iff brackets are properly nested.'),
    Challenge('merge_two_sorted_arrays', 'Input: object {"a": sorted integer array, "b": sorted integer array}. Return a merged sorted integer array retaining duplicates.'),
    Challenge('union_closed_intervals', 'Input: array of integer pairs [start,end] with start<=end. Return sorted merged closed intervals, merging overlapping or touching intervals.'),
    Challenge('count_unordered_pairs', 'Input: object {"values": integer array, "target": integer}. Return the count of distinct index pairs i<j whose values sum to target.'),
)


SEED_SOURCES = (
    '''def solve(data):
    result = []
    seen = set()
    for value in data:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result
''',
    '''def solve(data):
    if not data:
        return 0
    longest = current = 1
    for i in range(1, len(data)):
        if data[i] > data[i-1]:
            current += 1
        else:
            current = 1
        longest = max(longest, current)
    return longest
''',
    '''def solve(data):
    stack = []
    close = {')':'(', ']':'[', '}':'{'}
    for ch in data:
        if ch in '([{':
            stack.append(ch)
        elif not stack or stack.pop() != close[ch]:
            return False
    return not stack
''',
    '''def solve(data):
    a, b = data['a'], data['b']
    i = j = 0
    out = []
    while i < len(a) and j < len(b):
        if a[i] <= b[j]:
            out.append(a[i]); i += 1
        else:
            out.append(b[j]); j += 1
    return out + a[i:] + b[j:]
''',
    '''def solve(data):
    result = []
    for start, end in sorted(data):
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result
''',
    '''def solve(data):
    count = 0
    seen = {}
    for number in data['values']:
        count += seen.get(data['target'] - number, 0)
        seen[number] = seen.get(number, 0) + 1
    return count
''',
)


def reference(challenge: int, data):
    """Separate trusted oracle; source under test never calls this."""
    if challenge == 0:
        return list(dict.fromkeys(data))
    if challenge == 1:
        return max(([j-i for i in range(len(data)) for j in range(i+1,len(data)+1)
                     if all(data[k-1] < data[k] for k in range(i+1,j))]), default=0)
    if challenge == 2:
        stack=[]; mapping={')':'(',']':'[','}':'{'}
        for ch in data:
            if ch in '([{': stack.append(ch)
            elif not stack or stack.pop()!=mapping[ch]: return False
        return len(stack)==0
    if challenge == 3:
        return sorted(data['a']+data['b'])
    if challenge == 4:
        blocks=sorted(data)
        out=[]
        for lo,hi in blocks:
            if out and lo<=out[-1][1]: out[-1][1]=max(hi,out[-1][1])
            else: out.append([lo,hi])
        return out
    if challenge == 5:
        return sum(a+b == data['target'] for i,a in enumerate(data['values'])
                   for b in data['values'][i+1:])
    raise ValueError('unknown challenge')


def cases(challenge: int, seed: int, *, independent: bool = False) -> list:
    r=random.Random(seed + (1777777 if independent else 0))
    inputs=[]
    if challenge in (0,1):
        inputs=[[],[1],[1,1,1],[1,2,3],[3,2,1],[-2,0,-2,3]]
        inputs += [[r.randint(-15,15) for _ in range(r.randint(0,48))] for _ in range(25)]
    elif challenge == 2:
        inputs=['','()','([{}])','([)]','((((','{[]}','}']
        alphabet='()[]{}'
        inputs += [''.join(r.choice(alphabet) for _ in range(r.randint(0,75))) for _ in range(35)]
    elif challenge == 3:
        inputs=[{'a':[],'b':[]},{'a':[1],'b':[]},{'a':[1,1],'b':[1,1]}]
        inputs += [{'a':sorted(r.randint(-30,30) for _ in range(r.randint(0,30))),
                    'b':sorted(r.randint(-30,30) for _ in range(r.randint(0,30)))} for _ in range(30)]
    elif challenge == 4:
        inputs=[[],[[1,1]],[[1,2],[2,3]],[[0,5],[1,4]],[[1,2],[3,4]]]
        for _ in range(30):
            spans=[]
            for _ in range(r.randint(0,20)):
                a=r.randint(-50,50); spans.append([a,a+r.randint(0,20)])
            inputs.append(spans)
    elif challenge == 5:
        inputs=[{'values':[],'target':0},{'values':[1,1,1],'target':2},
                {'values':[-2,2,0,0],'target':0}]
        inputs += [{'values':[r.randint(-15,15) for _ in range(r.randint(0,35))],
                    'target':r.randint(-30,30)} for _ in range(30)]
    else:
        raise ValueError('unknown challenge')
    return inputs


def code_prompt(challenge: int) -> str:
    item = CHALLENGES[challenge]
    return (
        'You are an autonomous coding research agent. Write a novel or efficient Python 3.11 '
        'implementation of ONE well-specified algorithm. No imports, files, network, environment access, '
        'subprocesses, packages or external services. Define exactly one top-level function def solve(data). '
        'The function must return JSON-serializable data. Do not write tests; hidden tests are generated '
        'independently. Return ONLY a JSON object with keys "source" (Python function source) and "rationale". '
        'Task: '+item.name+'. '+item.specification
    )


def parse_source(text: str) -> tuple[str,str]:
    try:
        obj=json.loads(text)
    except (TypeError,ValueError):
        raise CodeRejected('generation was not JSON') from None
    if not isinstance(obj,dict) or not isinstance(obj.get('source'),str):
        raise CodeRejected('missing source field')
    source=obj['source']
    rationale=str(obj.get('rationale',''))[:400]
    validate_source(source)
    return source,rationale


def validate_source(source: str) -> None:
    """Reject high-risk syntax; this is a filter, NOT an execution sandbox."""
    if not isinstance(source,str) or not 0 < len(source.encode('utf-8')) <= 16000:
        raise CodeRejected('source size outside limits')
    try:
        tree=ast.parse(source)
    except SyntaxError:
        raise CodeRejected('source syntax invalid') from None
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef) or tree.body[0].name!='solve':
        raise CodeRejected('exactly one top-level solve function required')
    f=tree.body[0]
    if (len(f.args.args)!=1 or f.args.args[0].arg!='data' or f.args.posonlyargs or
        f.args.kwonlyargs or f.args.vararg or f.args.kwarg or f.decorator_list or
        f.args.defaults or f.args.kw_defaults or f.returns is not None or
        f.args.args[0].annotation is not None):
        raise CodeRejected('solve must take a single data argument')
    forbidden=(ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal,ast.ClassDef,ast.AsyncFunctionDef,
               ast.Await,ast.Yield,ast.YieldFrom,ast.With,ast.AsyncWith,ast.Try,ast.Raise,
               ast.Delete,ast.NamedExpr)
    forbidden_names={'eval','exec','open','compile','__import__','input','globals','locals',
                     'vars','getattr','setattr','delattr','breakpoint','help','dir','type',
                     'object','super','memoryview','bytearray','exit','quit'}
    for n in ast.walk(tree):
        if isinstance(n,forbidden): raise CodeRejected('forbidden syntax')
        if isinstance(n,ast.Name) and (n.id in forbidden_names or n.id.startswith('__')):
            raise CodeRejected('forbidden identifier')
        if isinstance(n,ast.Attribute) and n.attr.startswith('_'):
            raise CodeRejected('forbidden attribute')


def bounded_run(cmd, *, env, timeout, limit=200_000, **_):
    """Drain both pipes concurrently, keeping at most limit bytes per stream."""
    with subprocess.Popen(cmd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
        buffers = [bytearray(),bytearray()]
        exceeded = threading.Event()
        read_failed = threading.Event()
        def drain(pipe, buf):
            try:
                while True:
                    data = pipe.read(8192)
                    if not data:
                        return
                    if len(buf)+len(data)>limit:
                        exceeded.set()
                        return
                    buf.extend(data)
            except OSError:
                read_failed.set()
        threads = [threading.Thread(target=drain,args=(pipe,buf),daemon=True) for pipe,buf in zip((proc.stdout,proc.stderr),buffers)]
        for thread in threads:
            thread.start()
        end = time.monotonic()+timeout
        try:
            while proc.poll() is None or any(t.is_alive() for t in threads):
                if exceeded.is_set():
                    raise CodeRejected('sandbox output exceeded bound')
                if read_failed.is_set():
                    raise SandboxUnavailable('sandbox output transport failed')
                if time.monotonic()>=end:
                    raise subprocess.TimeoutExpired(cmd,timeout)
                time.sleep(.01)
            if exceeded.is_set():
                raise CodeRejected('sandbox output exceeded bound')
            if read_failed.is_set():
                raise SandboxUnavailable('sandbox output transport failed')
            return subprocess.CompletedProcess(cmd,proc.returncode,bytes(buffers[0]),bytes(buffers[1]))
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            for thread in threads:
                thread.join(timeout=1)


def strict_json_equal(a,b):
    if type(a) is not type(b):
        return False
    if isinstance(a,list):
        return len(a)==len(b) and all(strict_json_equal(x,y) for x,y in zip(a,b))
    if isinstance(a,dict):
        return a.keys()==b.keys() and all(strict_json_equal(a[k],b[k]) for k in a)
    return a==b


class DockerSandbox:
    def __init__(self, *, image='python:3.11-alpine', executable='docker', timeout=12,
                 workspace_root: Path | None = None):
        if not re.fullmatch(r'[A-Za-z0-9._/:@-]{3,130}',image):
            raise ValueError('invalid sandbox image')
        self.image=image; self.executable=executable; self.timeout=timeout
        self.workspace_root=Path(workspace_root) if workspace_root is not None else None

    def available(self) -> bool:
        if shutil.which(self.executable) is None:
            return False
        try:
            check=subprocess.run([self.executable,'image','inspect',self.image],
                                 capture_output=True,timeout=4,env=self._env(),check=False)
            return check.returncode==0
        except (OSError,subprocess.TimeoutExpired,SandboxUnavailable):
            return False

    @staticmethod
    def _env():
        # Restrict daemon connection to a local Unix socket; no remote TLS/TCP.
        host=os.environ.get('DOCKER_HOST','unix:///var/run/docker.sock')
        if not re.fullmatch(r'unix://(?:/var/run/docker\.sock|/run/user/[0-9]+/docker\.sock)',host):
            raise SandboxUnavailable('Docker daemon must use an approved local Unix socket')
        return {'PATH':os.environ.get('PATH','/usr/bin:/bin'),
                'DOCKER_HOST':host,'HOME':'/tmp'}

    def execute(self, source: str, inputs: list) -> list:
        validate_source(source)
        if len(inputs)>100 or len(json.dumps(inputs).encode())>60000:
            raise CodeRejected('test cases exceed configured bounds')
        if not self.available():
            raise SandboxUnavailable('Docker CLI/daemon/image missing; install and pre-pull sandbox image')
        # Temporary workspace is writable by the host, read-only inside container.
        if self.workspace_root is not None:
            self.workspace_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='autogenesis-code-',dir=self.workspace_root) as directory:
            root=Path(directory); root.chmod(0o755)
            files={
                'candidate.py':source,
                'cases.json':json.dumps(inputs,ensure_ascii=False),
                'runner.py': '''import json, runpy\nfrom pathlib import Path\nsolve = runpy.run_path('/work/candidate.py')['solve']\ncases = json.loads(Path('/work/cases.json').read_text())\noutputs = []\nfor data in cases:\n    outputs.append(solve(data))\nprint(json.dumps(outputs, separators=(',',':'), allow_nan=False))\n'''
            }
            for name,value in files.items():
                p=root/name; p.write_text(value,encoding='utf-8'); p.chmod(0o644)
            container='autogenesis-'+uuid.uuid4().hex[:16]
            cmd=[self.executable,'run','--rm','--pull=never','--name',container,
                 '--network=none','--read-only','--cap-drop=ALL','--log-driver=none',
                 '--security-opt=no-new-privileges','--user=65534:65534',
                 '--pids-limit=32','--cpus=1','--memory=128m','--memory-swap=128m',
                 '--tmpfs=/tmp:rw,noexec,nosuid,size=8m','--workdir=/work',
                 '--mount',f'type=bind,source={root},target=/work,readonly',
                 '--entrypoint=python',self.image,'-I','-B','/work/runner.py']
            try:
                result=bounded_run(cmd,env=self._env(),timeout=self.timeout)
                if result.returncode==125:
                    raise SandboxUnavailable('Docker failed to start the sandbox')
            except BaseException as exc:
                # Kill the daemon-side container even when the CLI is interrupted.
                try:
                    bounded_run([self.executable,'rm','-f',container],env=self._env(),timeout=5)
                except (OSError,CodeRejected,subprocess.TimeoutExpired,SandboxUnavailable):
                    pass
                if isinstance(exc,subprocess.TimeoutExpired):
                    raise CodeRejected('sandbox timed out') from None
                if isinstance(exc,OSError):
                    raise SandboxUnavailable('Docker executable unavailable') from exc
                raise
            if result.returncode:
                raise CodeRejected('sandbox returned nonzero exit status')
            if len(result.stdout)>200_000:
                raise CodeRejected('sandbox stdout exceeded bound')
            try:
                outputs=json.loads(result.stdout)
            except (UnicodeDecodeError,ValueError):
                raise CodeRejected('sandbox output was not JSON') from None
            if not isinstance(outputs,list) or len(outputs)!=len(inputs):
                raise CodeRejected('sandbox output count mismatch')
            return outputs


def evaluate(source: str, challenge: int, seed: int, sandbox, *, independent=False) -> dict:
    inputs=cases(challenge,seed,independent=independent)
    actual=sandbox.execute(source,inputs)
    expected=[reference(challenge, inp) for inp in inputs]
    if type(actual) is not list or len(actual)!=len(expected):
        raise CodeRejected('sandbox output count mismatch')
    correct=sum(strict_json_equal(a,b) for a,b in zip(actual,expected))
    return {'passed':correct,'total':len(inputs),'all_passed':correct==len(inputs),
            'independent_batch':independent}


def persist_source(root: Path, goal_id: int, source: str, provenance: str) -> tuple[Path,str]:
    validate_source(source)
    folder=root/'coding'/str(goal_id); folder.mkdir(parents=True,exist_ok=True)
    dest=folder/'candidate.py'
    if dest.exists():
        raise FileExistsError('existing candidate source is immutable')
    dest.write_text(source,encoding='utf-8')
    digest=hashlib.sha256(source.encode('utf-8')).hexdigest()
    (folder/'provenance.json').write_text(json.dumps({'sha256':digest,'origin':provenance},indent=2)+'\n',encoding='utf-8')
    return dest,digest


def verify_saved_source(root: Path, goal_id: int, digest: str, *, expected_origin: str | None = None) -> str:
    path=root/'coding'/str(goal_id)/'candidate.py'
    source=path.read_text(encoding='utf-8')
    if hashlib.sha256(source.encode()).hexdigest()!=digest:
        raise CodeRejected('artifact digest mismatch')
    provenance=json.loads((path.parent/'provenance.json').read_text(encoding='utf-8'))
    if not isinstance(provenance,dict) or provenance.get('sha256')!=digest or (expected_origin is not None and provenance.get('origin')!=expected_origin):
        raise CodeRejected('artifact provenance mismatch')
    validate_source(source)
    return source
