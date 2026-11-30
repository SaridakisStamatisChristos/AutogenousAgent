"""M1: versioned finite-stratum encodings and reviewed bounded CPU kernels.

No generated source, eval, imports from data, or model calls. Each space
declares a small explicit family; it does not claim to enumerate all graphs
or programs. SQLite integer capacity is a physical storage limitation.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import math

VERSION = 1
MAX_INT = (1 << 63) - 1
FUEL = 32
SPACES = ("graph", "recurrence", "expression", "algorithm")
N_SPACES = ("n_sort", "n_range", "n_graph", "n_knapsack")
O_SPACES = ("o_modular",)
P_SPACES = ("p_conjecture",)
PROFILE_FAMILIES = {"graph": "graph_invariants", "recurrence": "affine_period",
                    "expression": "general_invention", "algorithm": "sort_benchmark",
                    "n_sort":"sort_benchmark", "n_range":"general_invention",
                    "n_graph":"graph_invariants", "n_knapsack":"knapsack", "o_modular":"modular_permutation", "p_conjecture":"general_invention"}
STATES = ("ready", "leased", "verified", "refuted", "unknown", "timeout",
          "interrupted", "capability-unavailable", "deferred", "resource-limited")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode("ascii")).hexdigest()


def natural(n, *, maximum=MAX_INT):
    if type(n) is not int or not 0 <= n <= maximum:
        raise ValueError("invalid natural integer")
    return n


@dataclass(frozen=True)
class SearchSpace:
    name: str
    version: int = VERSION
    generator: int = VERSION
    oracle: int = VERSION

    def __post_init__(self):
        if self.name not in (*SPACES, *N_SPACES, *O_SPACES, *P_SPACES, "loop") or any(
            type(x) is not int or x != VERSION
            for x in (self.version, self.generator, self.oracle)
        ):
            raise ValueError("unsupported search-space contract")

    def candidate(self, rank):
        natural(rank, maximum=MAX_INT-2)
        if self.name == "loop" and rank != 0:
            raise ValueError("loop is a singleton research control")
        return CandidateIdentity(self, rank)


@dataclass(frozen=True)
class CandidateIdentity:
    space: SearchSpace
    rank: int

    def __post_init__(self):
        if type(self.space) is not SearchSpace:
            raise ValueError("invalid space")
        natural(self.rank, maximum=MAX_INT-2)
        if self.space.name == "loop" and self.rank:
            raise ValueError("invalid loop rank")

    @property
    def encoded(self):
        return canonical(asdict(self))

    @property
    def key(self):
        return sha256(self.encoded.encode("ascii")).hexdigest()

    @property
    def complexity(self):
        # Size strata for graph and arithmetic; encoded grammar length for
        # expressions. Each finite stratum has finitely many encodings.
        if self.space.name in N_SPACES:
            from .synthesis_search import genome,build
            from .synthesis_ir import validate
            domain=self.space.name[2:]
            return validate(build(domain,genome(domain,self.rank)))
        if self.space.name in P_SPACES:
            from .math_statements import complexity,generated
            return complexity(generated(self.rank))
        return (self.rank+1).bit_length() if self.space.name == "expression" else self.rank+1

    @property
    def length(self):
        if self.space.name in (*N_SPACES,*O_SPACES,*P_SPACES):return 1
        return ((self.rank+1).bit_length()-1 if self.space.name == "expression"
                else self.rank+2)

    @property
    def parent(self):
        if not self.rank:
            return None
        return self.space.candidate(self.rank-1).key

    @classmethod
    def decode(cls, raw):
        if type(raw) is not str or len(raw)>256:
            raise ValueError("invalid candidate encoding")
        obj = json.loads(raw)
        if type(obj) is not dict or set(obj) != {"space", "rank"}:
            raise ValueError("invalid candidate fields")
        out = cls(SearchSpace(**obj["space"]), obj["rank"])
        if out.encoded != raw:
            raise ValueError("noncanonical encoding")
        return out


@dataclass(frozen=True)
class Checkpoint:
    version: int
    position: int
    value: int

    def validate(self, candidate):
        if type(self.version) is not int or self.version != VERSION:
            raise ValueError("unsupported checkpoint")
        natural(self.position)
        natural(self.value, maximum=(1 << 66)-1)
        if candidate.space.name != "loop" and self.position > candidate.length:
            raise ValueError("checkpoint exceeds candidate length")
        if candidate.space.name == "recurrence" and self.value >= 97:
            raise ValueError("invalid residue")
        return self

    @classmethod
    def initial(cls, candidate):
        return cls(VERSION, 0, 3 if candidate.space.name == "expression" else 0)


@dataclass(frozen=True)
class SearchNode:
    id: int
    candidate: CandidateIdentity
    checkpoint: Checkpoint
    state: str
    cost: int


@dataclass(frozen=True)
class WorkSlice:
    node_id: int
    candidate: CandidateIdentity
    checkpoint: Checkpoint
    fence: int
    lane: str
    fuel: int = FUEL


@dataclass(frozen=True)
class EvidenceRef:
    candidate: str
    oracle: int
    result: str
    sha256: str


def advance(work):
    """Bounded transition, using at most FUEL primitive operations."""
    c = work.candidate
    cp = work.checkpoint.validate(c)
    if type(work.fuel) is not int or not 1 <= work.fuel <= FUEL:
        raise ValueError("invalid fuel")
    p, v = cp.position, cp.value
    name = c.space.name
    if name == "loop":
        return Checkpoint(VERSION, p+min(work.fuel, MAX_INT-p), 0), False
    if name in (*N_SPACES,*O_SPACES,*P_SPACES):
        # A scheduling token only. The coordinator must atomically record
        # the actual synthesis project and independent oracle evidence.
        return Checkpoint(VERSION,1,1), True
    end = min(c.length, p+work.fuel)
    for i in range(p, end):
        if name == "graph":
            # Path P_n: traverse vertices and accumulate degrees.
            v += int(i>0)+int(i+1<c.length)
        elif name == "recurrence":
            v = (7*v+3) % 97
        elif name == "expression":
            # All strings over unary +1 and *2, length-first rank.
            bit = ((c.rank+1) >> (c.length-i-1)) & 1
            v = v*2 if bit else v+1
        elif name == "algorithm":
            # Parameterized exact lower-bound search workload: linear scan
            # over ordered odd integers, accumulate the count below target.
            v += int(2*i+1 < c.length)
    return Checkpoint(VERSION, end, v), end == c.length


def reference(candidate, position):
    """Independent closed-form / compositional oracle, including checkpoints."""
    natural(position)
    name = candidate.space.name
    n = candidate.length
    if name == "loop":
        return 0
    if position > n:
        raise ValueError("position outside domain")
    if name in (*N_SPACES,*O_SPACES,*P_SPACES):return position
    if name == "graph":
        return 0 if position == 0 else 2*position-1-int(position==n)
    if name == "recurrence":
        # 6 is invertible modulo 97. Geometric sum of the affine recurrence.
        return (3*(pow(7, position, 97)-1)*pow(6, -1, 97)) % 97
    if name == "expression":
        # Compose affine transforms right to left, rather than evaluating
        # the expression from its starting value.
        a, b = 1, 0
        for i in range(position-1, -1, -1):
            bit = ((candidate.rank+1) >> (n-i-1)) & 1
            if bit:
                a *= 2
            else:
                b += a
        return 3*a+b
    if name == "algorithm":
        return min(position, n//2)
    raise ValueError("unknown oracle")


def check(work, checkpoint, done):
    c = work.candidate
    checkpoint.validate(c)
    if type(done) is not bool:
        return False
    expected = (min(MAX_INT, work.checkpoint.position+work.fuel)
                if c.space.name == "loop" else
                min(c.length, work.checkpoint.position+work.fuel))
    return (checkpoint.position == expected and
            done == (c.space.name != "loop" and expected == c.length) and
            checkpoint.value == reference(c, expected))
