"""Finite supervised execution of reviewed CPU kernels; never generated code."""
import multiprocessing as mp
import time
from dataclasses import asdict
from .frontier_spaces import Checkpoint, advance, canonical
import json


def _worker(connection, work):
    try:
        checkpoint,done=advance(work)
        connection.send_bytes(canonical({"checkpoint":asdict(checkpoint),"done":done}).encode("ascii"))
    except (ValueError,ArithmeticError):
        connection.send_bytes(b'{"failure":"unknown"}')
    finally:
        connection.close()


def execute_bounded(work, *, timeout=5.0, worker=_worker):
    """Separate process, bounded output, mandatory terminate/kill/join.

    The worker argument is trusted test instrumentation, never external data.
    """
    if type(timeout) not in (int,float) or not 0<timeout<=10:
        raise ValueError("invalid worker timeout")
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
            obj=json.loads(raw)
            if obj=={"failure":"unknown"}:
                return "unknown"
            if type(obj) is not dict or set(obj)!={"checkpoint","done"} or type(obj["done"]) is not bool:
                return "unknown"
            cp=Checkpoint(**obj["checkpoint"])
            cp.validate(work.candidate)
            return cp,obj["done"]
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
