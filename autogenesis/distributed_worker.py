"""Opt-in owner-operated worker. No habitat, model provider, or generated-code API."""
from dataclasses import asdict
from pathlib import Path
import argparse
import socket
import time
from . import distributed_protocol as p
from .frontier_spaces import O_SPACES
from .frontier_worker import execute_bounded
from .hardware_profile import inspect
from .hardware_backend import Controller, Policy
from .hardware_kernels import task_for
from .hardware_evidence import decode_profile


class Worker:
    def __init__(self, identity, scratch, policy=None):
        self.identity = p.identifier(identity)
        self.scratch = Path(scratch)
        if not self.scratch.is_dir():
            raise ValueError("operator-provisioned scratch directory required")
        self.controller = Controller(self.scratch, policy) if policy is not None else None

    def profile(self):
        return inspect(self.scratch)

    def handle(self, request):
        work = p.validate_request(request, self.identity)
        profile = self.profile()
        if work is None:
            return p.response(request, {"profile": asdict(profile),
                    "policy": asdict(self.controller.policy) if self.controller else None})
        if (profile.memory_available is None or profile.memory_available < p.CPU_BYTES
                or profile.disk_free is None or profile.disk_free < 128 * 1024**2):
            return p.response(request, {"failure": "resource-limited"})
        if work.candidate.space.name in O_SPACES:
            if (self.controller is None or
                    p.encode(request["policy"]) != p.encode(asdict(self.controller.policy))):
                return p.response(request, {"failure": "capability-unavailable"})
            result = {"hardware": self.controller.run(task_for(work.candidate.rank))}
        else:
            outcome = execute_bounded(work)
            if isinstance(outcome, str):
                result = {"failure": outcome}
            else:
                cp, done = outcome
                result = {"checkpoint": asdict(cp), "done": done}
        return p.response(request, result)


def serve(listener, worker, context, coordinator_pin, *, stop=None):
    """Single-slot worker: a request cannot enlarge its own local concurrency."""
    p.hash_id(coordinator_pin)
    listener.settimeout(.25)
    while stop is None or not stop.is_set():
        try:
            raw, _ = listener.accept()
        except TimeoutError:
            continue
        with raw:
            try:
                raw.settimeout(4)
                with context.wrap_socket(raw, server_side=True) as conn:
                    p.peer_pin(conn, coordinator_pin)
                    req = p.receive(conn, time.monotonic() + 4)
                    reply = worker.handle(req)
                    p.send(conn, reply, time.monotonic() + 4)
            except (OSError, EOFError, ValueError, TypeError, KeyError, ArithmeticError, RuntimeError, RecursionError):
                # Disconnect on malformed/untrusted data; do not log its contents.
                continue


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--identity", required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    for name in ("ca", "cert", "key"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--coordinator-pin", required=True)
    parser.add_argument("--hardware-policy", type=Path)
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("port must be 1..65535")
    policy = Policy(**p.read_config(args.hardware_policy)) if args.hardware_policy else None
    worker = Worker(args.identity, args.scratch, policy)
    ctx = p.server_context(args.ca, args.cert, args.key)
    try:
        with socket.create_server((args.bind, args.port), backlog=4) as listener:
            serve(listener, worker, ctx, args.coordinator_pin)
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
