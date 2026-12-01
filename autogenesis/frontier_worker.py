"""Finite supervised execution of reviewed CPU kernels; never generated code."""
import multiprocessing as mp
import os
import subprocess
import sys
from pathlib import Path
from dataclasses import asdict
from .frontier_spaces import CandidateIdentity, Checkpoint, WorkSlice, advance, canonical
import json


def _worker(connection, work):
    try:
        checkpoint,done=advance(work)
        connection.send_bytes(canonical({"checkpoint":asdict(checkpoint),"done":done}).encode("ascii"))
    except (ValueError,ArithmeticError):
        connection.send_bytes(b'{"failure":"unknown"}')
    finally:
        connection.close()


def _stdio():
    """Fixed trusted entry point; no inherited provider environment or DB handle."""
    try:
        raw=sys.stdin.buffer.read(4097)
        if len(raw)>4096:
            raise ValueError("oversized work")
        data=json.loads(raw)
        c=CandidateIdentity.decode(canonical(data["candidate"]))
        work=WorkSlice(data["node_id"],c,Checkpoint(**data["checkpoint"]),
                       data["fence"],data["lane"],data["fuel"])
        cp,done=advance(work)
        sys.stdout.write(canonical({"checkpoint":asdict(cp),"done":done}))
    except (ValueError,TypeError,KeyError,ArithmeticError):
        sys.stdout.write('{"failure":"unknown"}')


def _decode_result(raw, work):
    if len(raw)>1024:
        return "unknown"
    obj=json.loads(raw)
    if obj=={"failure":"unknown"}:
        return "unknown"
    if type(obj) is not dict or set(obj)!={"checkpoint","done"} or type(obj["done"]) is not bool:
        return "unknown"
    cp=Checkpoint(**obj["checkpoint"])
    cp.validate(work.candidate)
    return cp,obj["done"]


def _isolated(work, timeout, observer=None):
    # Fixed trusted code and at most one bounded record, not a generated program.
    # -I disables environment-based Python imports; the installed package parent
    # is the only explicit import path. No secrets or habitat path are passed.
    bootstrap="import sys; sys.path.insert(0,sys.argv[1]); from autogenesis.frontier_worker import _stdio; _stdio()"
    env={"PATH":os.defpath}
    if os.name=="nt" and "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
    try:
        cmd=[sys.executable,"-I","-c",bootstrap,str(Path(__file__).resolve().parent.parent)]
        data=canonical(asdict(work)).encode("ascii")
        if observer is None:
            proc=subprocess.run(cmd,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                timeout=timeout,check=False,env=env)
            output=proc.stdout
        else:
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL,env=env) as proc:
                try:
                    observer(proc.pid)
                    output,_=proc.communicate(data,timeout=timeout)
                except BaseException:
                    proc.kill()
                    proc.communicate()
                    raise
        return _decode_result(output,work) if proc.returncode==0 else "unknown"
    except subprocess.TimeoutExpired:
        return "timeout"
    except OSError:
        return "capability-unavailable"
    except (ValueError,TypeError,KeyError,ArithmeticError):
        return "unknown"


def execute_bounded(work, *, timeout=5.0, worker=None, observer=None):
    """Separate process, bounded output, mandatory terminate/kill/join.

    The worker argument is trusted test instrumentation, never external data.
    """
    if type(timeout) not in (int,float) or not 0<timeout<=10:
        raise ValueError("invalid worker timeout")
    if worker is None:
        return _isolated(work,timeout,observer)
    if observer is not None:
        raise ValueError('observer only supported on the reviewed subprocess path')
    ctx=mp.get_context("spawn")
    reader,writer=ctx.Pipe(duplex=False)
    process=ctx.Process(target=worker,args=(writer,work),daemon=True)
    started=False
    try:
        process.start()
        started=True
        writer.close()
        if not reader.poll(timeout):
            return "timeout"
        try:
            raw=reader.recv_bytes(1024)
            return _decode_result(raw,work)
        except (EOFError,OSError,ValueError,TypeError,KeyError):
            return "unknown"
    finally:
        reader.close()
        writer.close()
        if started:
            process.join(.1)
            if process.is_alive():
                process.terminate()
                process.join(.5)
            if process.is_alive():
                process.kill()
                process.join(.5)
            if process.is_alive():
                raise RuntimeError("worker termination not confirmed")
            process.close()
