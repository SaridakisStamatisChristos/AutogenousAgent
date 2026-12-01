"""S1: bounded, versioned data-only RPC over explicitly pinned mutual TLS."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import ipaddress
import re
import secrets
import socket
import ssl
import struct
import time
from pathlib import Path
from . import __version__
from .frontier_spaces import (CandidateIdentity, Checkpoint, WorkSlice, FUEL,
                              SPACES, O_SPACES, canonical)

VERSION = 1
MAX_FRAME = 131072
MAX_NODES = 8
CPU_BYTES = 64 * 1024**2
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
HEX = re.compile(r"[0-9a-f]{64}")
KINDS = ("hello", "work")
FAILURES = ("timeout", "interrupted", "unknown", "capability-unavailable", "resource-limited")


def identifier(value):
    if type(value) is not str or not ID.fullmatch(value):
        raise ValueError("invalid worker identity")
    return value


def hash_id(value):
    if type(value) is not str or not HEX.fullmatch(value):
        raise ValueError("invalid SHA-256 identity")
    return value


def encode(value):
    raw = canonical(value).encode("ascii")
    if len(raw) > MAX_FRAME:
        raise ValueError("distributed message exceeds bound")
    return raw


def decode(raw):
    if not 0 < len(raw) <= MAX_FRAME:
        raise ValueError("invalid distributed frame length")
    obj = json.loads(raw.decode("ascii"))
    if encode(obj) != raw:
        raise ValueError("noncanonical or ambiguous distributed message")
    return obj


def digest(value):
    return sha256(encode(value)).hexdigest()


def read_config(path):
    with Path(path).open("rb") as handle:
        raw = handle.read(MAX_FRAME + 1)
    if len(raw) > MAX_FRAME:
        raise ValueError("operator configuration exceeds bound")
    def pairs(items):
        out = {}
        for k, v in items:
            if k in out:
                raise ValueError("duplicate configuration key")
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite configuration")))


def work_from(data):
    if type(data) is not dict or set(data) != {"node_id", "candidate", "checkpoint", "fence", "lane", "fuel"}:
        raise ValueError("invalid work fields")
    c = CandidateIdentity.decode(canonical(data["candidate"]))
    cp = Checkpoint(**data["checkpoint"]).validate(c)
    w = WorkSlice(data["node_id"], c, cp, data["fence"], data["lane"], data["fuel"])
    if (type(w.node_id) is not int or not 1 <= w.node_id < 2**63 or
            type(w.fence) is not int or not 1 <= w.fence < 2**63 or
            type(w.fuel) is not int or w.fuel != FUEL or w.lane not in ("fair", "heuristic") or
            c.space.name not in (*SPACES, "loop", *O_SPACES)):
        raise ValueError("unsupported distributed work")
    if encode(asdict(w)) != encode(data):
        raise ValueError("work encoding mismatch")
    return w


def request(worker, work=None, policy=None):
    if work is not None:
        work_from(asdict(work))
    return {"version": VERSION, "release": __version__, "worker": identifier(worker),
            "nonce": secrets.token_hex(32), "kind": "hello" if work is None else "work",
            "work": asdict(work) if work is not None else None, "policy": policy}


def validate_request(obj, worker):
    if (type(obj) is not dict or set(obj) != {"version", "release", "worker", "nonce", "kind", "work", "policy"}
            or type(obj["version"]) is not int or obj["version"] != VERSION or obj["release"] != __version__
            or obj["worker"] != identifier(worker) or obj["kind"] not in KINDS):
        raise ValueError("worker protocol/version/identity mismatch")
    hash_id(obj["nonce"])
    if obj["kind"] == "hello":
        if obj["work"] is not None or obj["policy"] is not None:
            raise ValueError("invalid hello")
        return None
    w = work_from(obj["work"])
    if (w.candidate.space.name in O_SPACES) != (obj["policy"] is not None):
        raise ValueError("hardware policy must match work")
    return w


def response(req, result):
    return {"version": VERSION, "release": __version__, "worker": req["worker"],
            "request": digest(req), "result": result}


def unwrap(req, reply):
    if (type(reply) is not dict or set(reply) != {"version", "release", "worker", "request", "result"}
            or type(reply["version"]) is not int or reply["version"] != VERSION
            or reply["release"] != __version__ or reply["worker"] != req["worker"]
            or reply["request"] != digest(req)):
        raise ValueError("stale, reordered, forged or mixed-version result")
    return reply["result"]


def result_from(work, result):
    if type(result) is not dict:
        raise ValueError("invalid worker result")
    if set(result) == {"failure"} and result["failure"] in FAILURES:
        return result["failure"]
    if work.candidate.space.name in O_SPACES:
        from .hardware_evidence import data_for
        if set(result) != {"hardware"}:
            raise ValueError("hardware record required")
        data_for(work, result["hardware"])
        return result["hardware"]
    if set(result) != {"checkpoint", "done"} or type(result["done"]) is not bool:
        raise ValueError("invalid checkpoint response")
    cp = Checkpoint(**result["checkpoint"]).validate(work.candidate)
    if encode(asdict(cp)) != encode(result["checkpoint"]):
        raise ValueError("invalid checkpoint encoding")
    return cp, result["done"]


def _remaining(deadline):
    n = deadline - time.monotonic()
    if n <= 0:
        raise TimeoutError("distributed deadline expired")
    return n


def _read(sock, size, deadline):
    out = bytearray()
    while len(out) < size:
        sock.settimeout(_remaining(deadline))
        chunk = sock.recv(size - len(out))
        if not chunk:
            raise EOFError("incomplete distributed frame")
        out.extend(chunk)
    return bytes(out)


def receive(sock, deadline):
    size = struct.unpack("!I", _read(sock, 4, deadline))[0]
    if not 0 < size <= MAX_FRAME:
        raise ValueError("distributed frame size")
    return decode(_read(sock, size, deadline))


def send(sock, obj, deadline):
    raw = encode(obj)
    sock.settimeout(_remaining(deadline))
    sock.sendall(struct.pack("!I", len(raw)) + raw)


def peer_pin(sock, expected):
    if sha256(sock.getpeercert(binary_form=True)).hexdigest() != hash_id(expected):
        raise ssl.SSLError("peer certificate not operator-authorized")


def client_context(ca, cert, key):
    ctx = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=str(ca))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert), str(key))
    return ctx


def server_context(ca, cert, key):
    ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH, cafile=str(ca))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_cert_chain(str(cert), str(key))
    return ctx


@dataclass(frozen=True)
class Endpoint:
    worker: str
    host: str
    port: int
    pin: str
    hardware: bool = False

    def __post_init__(self):
        identifier(self.worker)
        hash_id(self.pin)
        if self.worker.startswith("local-"):
            raise ValueError("reserved local worker namespace")
        if type(self.host) is not str or len(self.host) > 64:
            raise ValueError("numeric IP address required")
        ipaddress.ip_address(self.host)  # no unbounded DNS lookup during a lease
        if (type(self.port) is not int or not 1 <= self.port <= 65535
                or type(self.hardware) is not bool):
            raise ValueError("invalid endpoint")


@dataclass(frozen=True)
class RemoteConfig:
    context: ssl.SSLContext
    nodes: tuple

    @classmethod
    def load(cls, path, *, forbidden_home=None):
        obj = read_config(path)
        if (type(obj) is not dict or set(obj) != {"version", "ca", "cert", "key", "workers"}
                or type(obj["version"]) is not int or obj["version"] != VERSION
                or type(obj["workers"]) is not list or len(obj["workers"]) > MAX_NODES):
            raise ValueError("invalid operator worker configuration")
        nodes = tuple(Endpoint(**n) for n in obj["workers"])
        for attr in ("worker", "pin"):
            if len({getattr(n, attr) for n in nodes}) != len(nodes):
                raise ValueError("duplicate worker authority")
        if len({(n.host, n.port) for n in nodes}) != len(nodes):
            raise ValueError("duplicate worker address")
        def path_for(k):
            if type(obj[k]) is not str or not obj[k] or len(obj[k]) > 4096:
                raise ValueError("invalid TLS path")
            result = (Path(path).resolve().parent / obj[k]).resolve()
            if forbidden_home is not None and result.is_relative_to(Path(forbidden_home).resolve()):
                raise ValueError("TLS material must remain outside the research habitat")
            return result
        return cls(client_context(path_for("ca"), path_for("cert"), path_for("key")), nodes)


def rpc(context, endpoint, req, timeout):
    deadline = time.monotonic() + timeout
    with socket.create_connection((endpoint.host, endpoint.port), timeout=_remaining(deadline)) as raw:
        raw.settimeout(_remaining(deadline))
        with context.wrap_socket(raw, server_hostname=endpoint.host) as conn:
            peer_pin(conn, endpoint.pin)
            send(conn, req, deadline)
            return unwrap(req, receive(conn, deadline))
