"""T1: opt-in profiles, inventory and durable fair cross-laboratory dispatch.

Profiles select reviewed algorithms, never permissions. The old run CLI and
portfolio schema retain their original semantics. Machine detection is an
observation, not a grant of GPU or remote execution authority.
"""
from dataclasses import asdict
from pathlib import Path
import json

PROFILES = ("fixed-v2", "cpu-offline", "proof", "distributed", "cuda-qualified")
FRONTIER_POLICIES = ("hybrid_v1", "fair_v1", "heuristic_v1", "evolutionary_v1")


def apply_profile(args, argv=()):
    """Apply a reviewed preset; conflicting explicit choices fail closed."""
    name = args.research_profile
    if name is None:
        return args
    if name not in PROFILES:
        raise ValueError("unknown research profile")
    if args.research_network or args.ollama_model or args.gemini_config or args.gemini_free_model or args.gemini_confirmed_free_tier or args.lab_synthesis_model:
        raise ValueError("research profiles are offline/model-free; use explicit legacy flags for provider access")
    if args.propose_code_without_sandbox:
        raise ValueError("profiles do not authorize unchecked code proposals")
    if name == "fixed-v2":
        if (args.open_ended or args.integrated_research or args.program_synthesis
                or args.mathematical_discovery or args.laboratory_evolution or args.literature_research
                or args.hardware_adaptive or args.distributed_workers != 1
                or args.distributed_config is not None or args.frontier_policy != "hybrid_v1"):
            raise ValueError("fixed-v2 conflicts with open-ended research flags")
        args.no_coding = True
        return args
    args.open_ended = True
    args.integrated_research = True
    args.mathematical_discovery = True
    args.no_coding = True
    if name != "proof":
        args.program_synthesis = True
        args.hardware_adaptive = True
        args.laboratory_evolution = True
        args.literature_research = True
    if name != "distributed" and (args.distributed_config is not None or args.distributed_workers != 1):
        raise ValueError("worker resources require the distributed profile or explicit legacy flags")
    if name == "distributed" and args.distributed_workers == 1 and not any(
            x == "--distributed-workers" or x.startswith("--distributed-workers=") for x in argv):
        args.distributed_workers = 2
    if name == "cuda-qualified":
        if (not args.allow_cuda or args.cuda_device is None or args.cuda_image is None
                or args.backend_policy == "cpu"):
            raise ValueError("CUDA profile requires explicit device, pinned image and --allow-cuda")
    else:
        if args.allow_cuda or args.cuda_device is not None or args.cuda_image is not None or args.cpu_fallback or args.backend_policy == "cuda":
            raise ValueError("CPU-only profile cannot authorize CUDA")
        if args.hardware_adaptive:
            if any(x == "--backend-policy" or x.startswith("--backend-policy=") for x in argv) and args.backend_policy != "cpu":
                raise ValueError("CPU-only profile conflicts with explicit backend policy")
            args.backend_policy = "cpu"
    return args


def inventory(home):
    from .hardware_profile import inspect
    from .operations import read_status
    from .portfolio import control
    home = Path(home)
    return {"version": 1, "machine": asdict(inspect(home)),
            "profiles": list(PROFILES), "frontier_policies": list(FRONTIER_POLICIES),
            "initialized": (home / "state.sqlite3").is_file(),
            "control": control(home), "service": read_status(home),
            "authority": {"cuda": "explicit-device-and-image-required",
                          "remote": "explicit-authenticated-inventory-required",
                          "laboratory": "stopped-owner-review-approval-canary-activation"},
            "inventory_is_readiness": False}


def startup(engine):
    from .hardware_profile import inspect
    profile = inspect(engine.cfg.home)
    cfg = engine.cfg
    return {"version": 1, "machine": asdict(profile), "frontier_policy": cfg.frontier_policy,
            "backend_policy": cfg.backend_policy, "cuda_authorized": cfg.allow_cuda,
            "remote_configured": cfg.distributed_config is not None,
            "local_worker_cap": cfg.distributed_workers,
            "program_synthesis": cfg.program_synthesis, "mathematical_discovery": cfg.mathematical_discovery,
            "laboratory_evolution": cfg.laboratory_evolution, "literature_research": cfg.literature_research,
            "backend_qualification": "per-dispatch reviewed capability checks; observation alone grants no authority"}


def lane(policy, dispatches):
    """Persisted dispatch index; every adaptive arm reserves fair service.

    The legacy hybrid is bit-for-bit unchanged. Evolutionary scheduling uses
    the existing completion/negative-evidence priority and N's typed mutation
    policy (when enabled), never unreviewed execution.
    """
    if policy not in FRONTIER_POLICIES or type(dispatches) is not int or dispatches < 0:
        raise ValueError("invalid frontier policy/index")
    if policy == "fair_v1":
        return "fair"
    if policy == "heuristic_v1":
        return "fair" if dispatches % 4 == 0 else "heuristic"
    if policy == "evolutionary_v1":
        return "heuristic" if dispatches % 2 else "fair"
    return "heuristic" if dispatches % 4 == 3 else "fair"


def auxiliary_order(store):
    """At most one auxiliary action between frontier dispatches.

    Derive the rotation from the sealed journal, so repeated restarts cannot
    continually reset the priority of laboratory or literature work. A lab
    proposal awaiting approval never prevents ordinary frontier work.
    """
    latest = {}
    for kind in ("frontier_dispatch_v1", "lab_evolution_v1", "literature_v1"):
        latest[kind] = store.db.execute(
            "SELECT COALESCE(MAX(seq),0) FROM events WHERE type=?", (kind,)).fetchone()[0]
    f, q, r = (latest[k] for k in ("frontier_dispatch_v1", "lab_evolution_v1", "literature_v1"))
    if f <= max(q, r):
        return ()
    return ("laboratory", "literature") if q <= r else ("literature", "laboratory")
