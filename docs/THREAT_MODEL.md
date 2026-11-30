# Threat model and permission contract

## Threats considered

- Untrusted LLM output attempting to manipulate actions or add parameters
- Infinite loops or runaway experiment quotas
- Expense from model/API calls
- Irreversible filesystem/network side effects
- Hallucinated evidence, inflated research claims
- Undetected accidental ledger edits

## Enforced boundaries in v0.1

- The model is **not** given a subprocess runner, terminal, arbitrary Python evaluator, file-writing tool, or git tool.
- All model proposals must parse into four specifically authorized experiment families with fixed bounded numeric parameter ranges. Unrecognized keys and malformed parameters are rejected.
- No code is generated or executed by the model.
- HTTP inference allows only a local loopback Ollama origin, with a timeout and response-size limit. **This is application-level filtering, not a full process-network sandbox.**
- Experiments operate on synthetic data, do not execute external instructions, and cap sizes.
- Lifetime count, per-day experiment count, max agents, and per-run LLM calls are limited. The `--forever` option does not bypass the ceilings.
- External side effects are local SQLite, local research digest, and loopback model inference when explicitly configured.

## Assumptions and known gaps

- Linux service hardening, OS-level isolation, disk quotas, memory limits, CPU limits and administrator controls are **not** applied by this application. Use a dedicated non-root account and systemd/container resource restrictions for always-on deployments.
- Model URL validation does not protect against a compromised local Ollama process, malicious proxy configuration, or privileged host users.
- SQLite writes are not protected against a user with filesystem write access; hash linkage is only basic local tamper evidence.
- The current release does not support multiple concurrent writers.
- Resource caps do not bound total runtime of a single Python process under a maliciously altered interpreter or environment.
- No secrets or external GitHub tokens are required; avoid adding them until a separate signed permission design exists.

## Policy for planned autonomous coding agents

Keep a fixed, non-self-modifying **trusted kernel** with a strict capability broker. Agents may propose modifications, but new tools and privileges require human approval. Execute experimental code inside ephemeral containers with no secrets, denied egress, user namespaces/low privileges, tight CPU/memory/time quotas, and clean workspaces. Run tests and independent checks before allowing artifacts out. Review external publication/PR actions. Avoid deploying agent-authored changes to the live orchestrator.

## v0.4 expanded boundary

The coding tool no longer has the v0.1 property of never executing generated code. It permits **container-only execution** of tightly constrained candidate programs. The trusted host process itself never evaluates candidate source. See `CODING_LAB.md` for required Docker flags, image pre-pull policy, and residual daemon/host escape threats. Live container safety remains unverified in this release's build environment.

Deep research may fetch OpenAlex abstracts only with a new explicit network flag and a persisted lookup budget. External content is untrusted even when it comes from a fixed HTTPS endpoint. A model-produced dossier is labeled `evidence_checked` only after integrity/citation checks; no automatic scientific fact-validation is claimed. These controls lower risk but do not establish source reliability.


## v0.5 core assurance

One engine may own a habitat at a time; the lock is automatically released on process death. SQLite state transitions and their corresponding ledger updates commit together. The audit checks the retained chain, its locally stored head, state row seals and goal counters. These detect ordinary local edits, deletions and truncations; **they are not an externally authenticated signature** and cannot resist a privileged attacker who rewrites the entire database and all anchors. Existing v0.4 state is sealed after its original chain passes; integrity before migration has only the original guarantees. Do not mix v0.4 and v0.5 writers on one habitat.

Sandbox output is bounded while streaming both stdout and stderr, container logging is disabled, and the named container is removed on timeout, overflow or interruption. Cleanup is best-effort if the daemon itself is unavailable. The Docker isolation boundary is still not a formal safety proof. The CI Docker job uses only trusted seed programs, not arbitrary live Gemini output.

Forever mode keeps a 256-cycle in-memory history. Persistent evidence grows intentionally; no automatic deletion is performed. A free-space preflight and offline verified snapshots support operator-managed archival. Configure OS-level disk limits and backups for hard storage guarantees. A disk full event, filesystem corruption, hostile administrator, or compromised Docker daemon is outside the guarantee of application-level guards.


## v0.7 cognitive role boundary

The optional planner and critic consume only a bounded verified numerical context and return strictly typed JSON. A model cannot introduce a laboratory family, arbitrary command, external task ID, file path, executable tool or new permission. The critic's verdict is advisory and never promotes evidence; admission is controlled by deterministic validation and the existing scheduler, and lab results are still independently checked. The model's raw response/prose is not persisted as instructions. Both roles may use the same provider/model, so this is not independent model consensus. Actual cloud inference transmits the bounded context to the configured provider and remains opt-in.

Round attempts share a hard local budget and use existing durable provider reservations before network I/O; response validity affects only a small quota-eligible ranking adjustment. A crash may consume a request without admitting a plan; no refund or automatic replay is inferred. The journal and actual graph commit atomically, and structural audit detects inconsistent admission or missing context provenance. A privileged database/host attacker remains outside the local integrity threat model. Docker execution, network and artifact policies from previous campaigns remain unchanged.


## v0.8 knowledge boundary

The knowledge graph is a deterministic projection of sealed local evidence and a fixed typed hypothesis registry. Model prose, arbitrary document text, operational exception text, exploratory timing and structurally checked dossier claims never become verified finite context. Numerical evidence is replayed with the existing independent oracle, and the audit also checks monotonic finite prime-prefix observations across records. A counterexample is a verified observation that contradicts a registered proposition; an operational failure is not scientific refutation. No knowledge record can grant a tool, change a quota or approve its own evidence.

The index, term edges, assessments, registry and recall/follow-up journal are reconciled during audit. Ordinary edits, omissions and inconsistent historical references are detected; the local hash chain is not a signature against a privileged attacker who rewrites all evidence and anchors. Model input contains at most eight recalled finite observations only when knowledge mode is enabled, and cloud calls still require explicit provider configuration. Historical context exposure is a deliberate opt-in. Research source authenticity, semantic truth, arbitrary hypothesis induction, and long-term target-host isolation remain outside this release's guarantees.


## v0.9 invention boundary

Comparator networks are typed bounded data, not arbitrary programs. Model seeds cannot contain commands, source, additional tools or approval authority. Exact costs and independent finite oracles precede project replication and export; the ledger also replays the search. Extension recipes remain inert until explicit operator approval and can be consumed once. The trusted renderer produces a candidate source artifact; executing it is restricted to the existing hardened Docker sandbox, with bounded persistent attempts and separate holdout evidence. Export does not imply isolated verification unless `source_checked` is true, and terminal source failures block export. No new network destination, tool or orchestrator mutation permission is introduced. Existing daemon/host escape and privileged local-integrity limitations remain.


## v1.0 monitoring and recovery boundary

The managed heartbeat is advisory, private and separate from authoritative sealed evidence. A stale or forged heartbeat cannot change quota, goal or task state. The dashboard reads only bounded heartbeat JSON; it serves only fixed read-only loopback paths, validates Host, escapes HTML, emits no commands and does not expose a generic filesystem handler. No remote authentication is provided; do not expose it to untrusted clients. Graceful shutdown is cooperative between existing cycles, and SIGKILL relies on prior durable recovery. A verified restore copies a defined archive to a new directory; it cannot safely refund or reset external provider reservations. Do not restore an old quota ledger to resume live cloud calls without reconciliation. A privileged local attacker, full disk, actual rootless Docker configuration and live provider billing remain outside these finite acceptance claims.
