# Campaign C — v0.7 cognitive runtime

Baseline: GitHub v0.6.0 merge `4787f0d65109f771c745bc8b3616f14014b5bfa7`, local content tree `28b2053f3640266dce66fb0ca898d9f16588fbb6`. Preserve all previous laboratories, mathematical contracts, task/goal transitions, artifact validation, quota reservations, verification gates and historical evidence. No new runtime dependency, network destination, shell authority, self-modifying orchestrator or automatic deployment.

## Contract and requirements

| Requirement | Implementation | Acceptance evidence |
|---|---|---|
| C01 Typed specialist contracts | `cognition.py`: distinct planner and critic role contracts, strict JSON decoder, closed laboratory schemas | Invalid/duplicate keys, non-integer values, nesting and byte caps, malformed verdicts and unauthorized capabilities tested |
| C02 Shared verified context | Bounded numerical projection of up to eight sealed, verified goals; same snapshot for both roles | Context provenance, cap, exclusion of unverified records, model prose and exploratory timing; journal reconciliation |
| C03 Controlled collaboration | Validated connected 1–4-step plan, separate critique, deterministic fallback, atomic scheduler admission | Real scheduler integration, rejection, quota exhaustion, reviewer rewrite refusal; exhaustive 75 small graphs against independent reachability oracle |
| C04 Adaptive provider routing | Role-specific validated-response outcomes, bounded reliability adjustment, shared attempt budget, existing atomic reservations, bounded client cache | Mocked provider failover, actual Gemini request adapter with mocked HTTP transport, persistent role history, disabled-model and quota gates |
| C05 Interruption and evidence continuity | Anchored round journal, atomic graph admission, restart abortion of incomplete rounds, additive fleet label migration | Actual process exits before provider response and during admission, injected transaction failure, replay audit, archive verification, v0.6 upgrade |
| C06 Preserve A/B assurance and operator controls | Opt-in CLI, bounded history pages, offline mode, unchanged labs and task verification, hosted Python matrix and real Docker integration | 152 prior tests preserved plus 33 new tests; 1,000-goal run; compile, package, manifest and hosted acceptance gates |

## Architecture

```mermaid
flowchart TD
  A[Capability and admission limits] --> B[Shared verified context]
  B --> C[Planner: typed graph proposal]
  C --> D{Trusted schema and graph validation}
  D -->|valid| E[Critic: accept or reject]
  E -->|valid acceptance| F[Trusted controller]
  D -->|invalid or unavailable| G[Procedural comparison]
  E -->|reject or unavailable| G
  G --> F
  F --> H[Atomic graph admission + journal completion]
  H --> I[Campaign B durable scheduler]
  I --> J[Laboratory execution]
  J --> K[Independent verification]
  K --> L[Sealed evidence]
  L --> B
  C <-->|quota-reserved inference| M[Gemini fleet / local provider]
  E <-->|shared round budget| M
```

### Role and trust contracts

The **planner** may return exactly `{"steps":[{"family":"prime_gaps","parameters":{"limit":200},"after":[]}]}`. A plan must be nonempty and fit the actual admission capacity. The first step has no predecessors, and every later step has one or more distinct zero-based predecessor indices strictly less than its own. Therefore the admitted graph is rooted and acyclic. Laboratory names and parameter values are validated by the existing laboratory validator. Duplicate historical or within-plan goals, arbitrary keys, commands, code, new tools and references to external task IDs are rejected. Only the trusted controller builds actual goal/task identities and edges. A dependency requires the producer's existing independent verification to succeed; it does not mean its hypothesis was supported.

The **critic** sees the exact same bounded context and normalized plan. It may return only `{"accept":true,"reason":"ok"}` or a Boolean false with reason `weak_comparison`, `scope`, `redundancy` or `other`. It cannot rewrite the plan, invoke tools, change permissions, or mark outcomes verified. A separate prompt/role is not an independent model, and a model can play both roles. Model review is advisory, not scientific proof. The controller admits a model plan only after a valid accepting review. Otherwise it performs a procedural comparison (one bounded experiment, optionally a second same-family experiment that varies one parameter and depends on the first). No model-generated hypothesis/prose becomes execution authority. No provider is needed for procedural mode.

A response is at most 16 KiB UTF-8, nested at most 16 levels, with duplicate keys and floating/nonfinite numbers rejected. Both roles receive only a projection of up to eight sealed `verified` records with actual verification evidence: goal IDs, validated numeric parameters and selected numeric/Boolean observations. Unverified goals, `evidence_checked` dossiers, model prose, file paths, coding source and exploratory timing claims are excluded. Context is finite observation data, not a proof or broad knowledge store. Enabling cloud inference sends that bounded data to the configured provider.

Planner events are attributed to the founder; a persistent skeptic is used for critique when the agent cap permits. Coding/research goals are assigned to their specialist role where available; otherwise the founder is used. These are logical specialist contracts and persistent role identities within the single-owner engine, not concurrently running model processes. The previous lab execution and independent verifier remain authoritative.

### Admission, interruption and quotas

Admission capacity is the minimum of configured plan steps (default 3, range 1–4), remaining daily/lifetime goals and half of free pending-task capacity. Each goal still requires one execute and one verify task. Cognitive mode uses an entire cycle to admit a graph and never immediately executes the new graph in the planning cycle. This separates inference budgeting from later lab execution. Coding is not admitted into a cognitive graph while the sandbox is unavailable, including in proposal-only configuration; the preexisting proposal-only behavior remains available in non-cognitive mode. Already queued tasks retain Campaign B recovery and capability semantics.

`cognitive_started` records the context, capability set, budget and round identity before any model call. Typed planner/critic messages record only validated structured values and provider labels. All admitted goals, their scheduler tasks/edges and `cognitive_finished` commit in one SQLite transaction. If an interruption occurs before this commit, restart or a later cycle marks the open round `cognitive_aborted` and refuses partial admissions. No external request is replayed automatically or refunded. Prior specialist births can remain, but no partial graph may survive. The audit reconciles round ordering, contexts against sealed evidence, accepted review provenance, admitted goals and exact dependencies. Ordinary database/ledger corruption is detectable; this is not cryptographic protection against a privileged attacker who rewrites all state and seals.

The cognitive round attempt budget defaults to two (configurable 2–8); for a Gemini fleet it is also capped by existing `max_attempts_per_cycle` (maximum four). The planner must leave at least one attempt for the critic. A cap of one in the fleet configuration intentionally disables model collaboration and uses procedural planning instead. Local and remote attempts share this budget, failed/malformed responses consume attempts, and all cloud requests are reserved in the original durable quota ledger before transport. The planner and critic use the existing `complex_ideation` and `ideation` output budget categories, respectively, with short fleet targets of 2,048 and 512 tokens, further constrained by model, project and task headroom. Local legacy uses these short targets; legacy single-model Gemini retains its configured output ceiling and original quota counters. No task budget or provider output ceiling is raised. No billing/free-tier assumption is changed.

For cognitive role routing only, the fleet adds `2 * (reliability - 0.5)` to its existing score. Reliability is `(successes + 2) / (successes + failures + 4)` over the last 32 reservations for the same project/model/role. Success requires response contract validation; a valid critical rejection also counts as a valid response. Unknown reservations stay charged but are not scored as successes. This is a bounded response-reliability heuristic, **not** scientific correctness, model intelligence, utility or SOTA measurement. Model enablement, cooldowns and hard project/model quotas remain decisive. Client cache is limited to 64 entries. Persistent history is intentionally retained rather than deleted.

### CLI and compatibility

The new behavior is explicit opt-in so an existing service or finite-cycle script does not silently change its research or API consumption. For a bounded offline exercise:

```bash
python -m autogenesis --home habitat run --cognitive --no-coding --cycles 50 --interval 0 --max-experiments 30
python -m autogenesis --home habitat cognitive-history --limit 10
python -m autogenesis --home habitat queue --all --limit 10
python -m autogenesis --home habitat audit
```

`cognitive-history` returns bounded JSON pages (1–200 events) with `next_after`; request `--after N` for the next page. It does not dispatch model or lab tasks. As with other inspection commands, opening a legacy habitat may add compatible SQLite indexes/schema. `audit` is the integrity check, not the history display.

For ongoing Gemini operation use the **same habitat and project quota ledger**, after verifying the actual account is unbilled and enabled model IDs and limits are correct:

```bash
python -m autogenesis --home habitat run --cognitive --gemini-config config/models.user.json \
  --forever --interval 60 --daily-limit 100
```

Add `--no-coding` on a host without reviewed Docker access. Do not copy model keys into a snapshot, repository or command history. The supplied service templates are unchanged; add `--cognitive` deliberately to the reviewed deployment command if desired.

### Live provider smoke gate (operator-owned credentials)

This gate requires a configured, explicitly confirmed free-tier Gemini project and a valid key in the configured environment variable. Stop the service and use its existing habitat/ledger (or a truly separate dedicated project), preserve its configured resource caps, and run a bounded `run --cognitive --gemini-config ... --no-coding --cognitive-max-steps 1 --cognitive-call-budget 2 --cycles N --interval 5` with sufficient remaining budget. Inspect new `cognitive-history` events and `models`, then `audit`. The live gate passes only when an actual new round contains validated Gemini planner and critic messages, a `model_reviewed` completion, charged provider reservations and a subsequent independently verified finite result. Procedural fallback, rejected reviews or quota exhaustion do not pass it; do not loop beyond configured quotas. No live call is made by CI. This gate remains **UNVERIFIED** without operator credentials; mocked transport is not live-provider validation.

### Upgrade and rollback

Stop v0.6 and create a verified snapshot before upgrading. Existing scheduler schema version 2 is unchanged. The cognitive journal uses the existing append-only ledger; additional indexes are additive. Fleet initialization transactionally adds `task_label` with default `legacy` and its history index, preserving every reservation, input/output token amount, state and cooldown. No in-place downgrade or mixed-version writer guarantee. Rollback means stop v0.7 and restore the immutable pre-upgrade snapshot to a separate working habitat with v0.6; preserve newer evidence separately.

## Observed local evidence

Python 3.13.5 Linux: all 185 regression tests passed (152 preserved, 33 added). The graph decoder was compared against an independently computed reachability oracle for all 75 backward-edge subsets on 1–4 vertices; 26 accepted and 49 rejected as expected. Real process exits tested the provider-reservation and graph-admission crash boundaries. The mocked HTTP integration passed through the real Gemini request/response adapter with no external API use. An initial adversarial test exposed reliance on interpreter-specific JSON recursion depth; explicit pre-parse depth checking corrected it, with a regression also covering quoted/escaped brackets. The entire prior suite was rerun.

Actual v0.6 habitat upgrade preserved 50 goals, four agents, 100 tasks, 50 dependency edges, 922 original ledger events and three historical provider reservations (including an outstanding reservation). After continuing to 100 goals, the ledger reconciled 1,884 events and 26 cognitive rounds; SQLite integrity and snapshot verification passed.

Separate 1,000-goal offline cognitive run: 522 procedural planning rounds, 956 finite computational results verified, 44 dossiers evidence-checked, all 2,000 scheduler tasks succeeded, 1,478 dependency edges, 19,251 ledger events, context maximum eight, no model calls. SQLite integrity and full ledger/journal audit passed. Run wall time 14.55 seconds and peak process RSS 101,544 KiB on this specific local environment (audit time excluded); these finite measurements are not long-term or speed-superiority claims.

Hosted CI must separately pass Python 3.11–3.13 and the real Docker trusted-code cognitive graph/restart/verification gate. The same Docker fixture is executed in the offline test suite with mocked sandbox transport to catch fixture errors. Local Docker is unavailable. Actual Gemini account access, target-machine rootless Docker, scientific correctness of research dossiers and months-long operation remain unverified. No production security, novelty, AGI or exactly-once external-call guarantee is claimed.
