# Coding laboratory specification — v0.4

## Workflow

1. Intrinsic goal generator may choose `code_challenge` when an actual Docker sandbox is available (or the operator explicitly permits collecting blocked proposals).
2. Researcher/coder role spawns if room remains in the fixed population cap.
3. A deterministic challenge defines the contract. The Gemini fleet selects a model from current quotas and requests structured JSON containing `source` and `rationale`. A local Ollama model can be used; if neither is available, a known seed implementation is visibly labeled `deterministic_seed_not_model_generated`.
4. The host uses `ast.parse` to reject imports, top-level actions, dangerous syntax, and malformed `solve(data)` signatures. This is only a syntactic filter.
5. Candidate Python is saved to `habitat/artifacts/coding/<goal>/candidate.py`. SHA-256 and origin are persisted. Existing candidate files are not overwritten.
6. Tests are built by trusted host oracles, not by the candidate model. The implementation executes with a JSON test harness only inside Docker, using a first hidden batch.
7. A separate verification cycle re-hashes the file and runs a *different* hidden batch. `verified` requires both batches to pass; tests verify bounded input/output correctness, not algorithmic novelty or formal correctness.

## Implemented challenge set

- Stable deduplication, preserving first occurrence
- Longest strictly increasing contiguous run
- Balanced parentheses/brackets/braces
- Merge sorted integer arrays
- Union closed integer intervals
- Count unordered index pairs summing to a target

Six contracts and a deterministic test generator allow reproducible comparative investigations. The model may propose a new implementation for any one, but cannot inject its own tests or change the oracle. This is **not** general software engineering across arbitrary repositories yet.

## Container boundary

The sandbox command uses Docker `run --rm --pull=never`, `--network=none`, `--read-only`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, a non-root UID/GID, CPU/memory/PID caps, tmpfs, bounded subprocess time and stdout, plus a read-only bind of a fresh temporary workspace with no secrets. The `docker` CLI receives a minimal environment, no Gemini API credentials, and only an approved local Unix socket. The orchestrator never executes untrusted Python directly.

**Known gap:** Docker daemon privileges, container escape vulnerabilities, rootless support, image supply chain, host kernel vulnerabilities and filesystem visibility must be assessed on the target machine. A Docker socket often confers root-equivalent permissions. Run on a dedicated non-sensitive host; prefer rootless Docker; pin image digests for deployments. We did not test live containers in the build environment, because Docker is unavailable.

If no sandbox is available, ordinary automatic selection excludes coding work. The optional `--propose-code-without-sandbox` keeps source as a blocked goal and never marks it verified. No auto-pull or auto-install behavior is provided.

## Future work

- General project-level issue discovery and multi-file tasks
- External repository clones under explicit read scopes
- Property-based and mutation tests
- Sandbox execution verified against independent OS-level isolation tests
- Proposal-based self-improvement without privilege escalation
