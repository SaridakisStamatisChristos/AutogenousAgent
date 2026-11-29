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
