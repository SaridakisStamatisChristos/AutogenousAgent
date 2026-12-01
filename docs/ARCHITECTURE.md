# Architecture — AUTOGENESIS v2.0

[Home](../README.md) · [Operations](OPERATIONS.md) · [Verification](VERIFICATION.md) · [Threat model](THREAT_MODEL.md)

The system is a single-owner, standard-library Python process backed by SQLite. Logical specialist roles do not imply concurrent independent agents. The design isolates untrusted model proposals from trusted execution, and distinguishes finite verification from scientific truth.

![System architecture](assets/architecture.svg)

## 1. Component boundaries

| Layer | Module | Responsibility |
| --- | --- | --- |
| Interface | `autogenesis/cli.py`, `config.py` | Validated CLI and operating limits; feature opt-in. |
| Operations | `operations.py` | Managed cycle supervisor, pause policy, signal handling, heartbeat, read-only dashboard and restore. |
| Director | `engine.py`, `brains.py` | Intrinsic goal selection, role creation, laboratory choice and admission. |
| Cognitive runtime | `cognition.py` | Typed planner/critic exchange, bounded shared context, connected graph validation, durable round journal. |
| Model fleet | `fleet.py`, `inference.py`, `limits.py`, `metadata.py` | Configured provider access, persistent reservations, bounded retries, response validation and model-specific output ceilings. |
| Scheduler | `scheduler.py` | Execute/verify tasks, dependency edges, bounded attempts, recovery and capability-aware dispatch. |
| Laboratories | `labs.py`, `coding.py`, `research.py`, `invention.py` | Bounded computational experiments, isolated code testing, evidence dossiers and comparator-network projects. |
| Knowledge | `knowledge.py` | Derived source-sealed observations, typed hypotheses, counterexamples, retrieval, lineage and failure memory. |
| Portfolio / resource control | `portfolio.py`, `resources.py` | Strict weighted admission, caps, local pause/drain and bounded resource telemetry. |
| Cross-domain director | `director.py`, `director_types.py`, `director_graph.py`, `director_corpus.py` | Typed source-dependent plans, hypotheses, provenance and local corpus packets. |
| Generalized invention | `invention_spaces.py`, `symbolic_invention.py`, `software_invention.py`, `invention_artifacts.py` | Bounded discovery, independent holdout/replication and sealed exports. |
| Composition authority | `composition.py`, `lab_synthesis.py` | Inert proposals, independent review, scoped approval and canary lifecycle. |
| Evidence | `store.py`, `habitat.py` | SQLite state ownership, hash-linked ledger, seals, snapshots and integrity checks. |

## 2. Research and execution lifecycle

```mermaid
flowchart TD
  A[Self-directed opportunity selection] --> B{Cognitive mode?}
  B -->|Off| C[Procedural goal or typed model suggestion]
  B -->|On| D[Planner sees bounded evidence context]
  D --> E[Critic reviews normalized plan]
  E --> F{Trusted validation}
  F -->|Invalid or unavailable| C
  F -->|Accepted| G[Atomic goal and task graph admission]
  C --> G
  G --> H[Execute task]
  H --> I[Independent verify task]
  I --> J{Evidence classification}
  J -->|Finite oracle passes| K[Verified observation]
  J -->|Dossier structure passes| L[Evidence checked]
  J -->|Invalid or unavailable| M[Rejected or blocked]
  K --> N[Durable evidence and knowledge projection]
  L --> N
  M --> N
  N --> A
```

The cognitive plan is limited to 1–4 connected steps. Each dependency points to an earlier step; the trusted controller owns task identities. A predecessor must verify successfully before dependent execution. The planner and critic receive the same bounded context (at most eight sealed finite observations), not arbitrary past prompts or research prose. Model review cannot mark a result verified. Invalid or unavailable review falls back to procedural research. See [Campaign C](CAMPAIGN_C.md).

### Scheduler states and recovery

```mermaid
flowchart LR
  A[Admitted execute task] --> B[Eligible when prerequisites pass]
  B --> C[Running]
  C -->|Success| D[Execute succeeded]
  D --> E[Independent verification eligible]
  E --> F[Verify task]
  F --> G[Terminal evidence outcome]
  C -->|Interrupted or recoverable failure| H[Bounded retry or backoff]
  H --> B
  C -->|Attempts exhausted| I[Terminal failure]
  I --> J[Cancel dependent work]
```

This is a conceptual state diagram, not a list of literal database status strings. The engine is the single habitat writer. Goal/task/event updates are transactional, and sealed coding source checkpoints avoid needless regeneration on restart. Incomplete unsealed artifacts are rejected rather than overwritten. Prior API reservations are not refunded on uncertain completion. No exactly-once external-call guarantee is made. [Campaign A](CAMPAIGN_A.md) · [Campaign B](CAMPAIGN_B.md)

## 3. Laboratories and finite boundaries

| Family | Input bounds / scope | Verification |
| --- | --- | --- |
| `affine_period` | Modulus 2–250; bounded multiplier and increment | Independent finite recurrence check |
| `modular_permutation` | Modulus 2–250; bounded factor | Finite modular enumeration / arithmetic |
| `prime_gaps` | Limit 100–5,000 | Independent finite prime checks |
| `sort_benchmark` | Length 16–512; four input patterns | Correctness checks; timing is exploratory |
| `code_challenge` | Six challenge types and bounded seeds | Separate trusted hidden cases in Docker |
| `deep_research` | Six research topics and bounded seeds | Structural citation/source/digest verification |
| `algorithm_invention` | Typed widths 3–6, effort 1–128; actual admission/approval narrower | Baseline/search/replication; independent finite oracle |

The validator defines the maximum typed domain; actual invention admission enforces the narrower project policy and approval state. No generic shell/tool execution is available to model output.

```mermaid
flowchart LR
  A[Baseline] --> B[Bounded candidate search]
  B --> C[Replication]
  C --> D{Verified project?}
  D -->|Yes| E[Render and export source]
  E --> F[Optional isolated holdouts]
  D -->|No| G[Retain failed evidence]
  C --> H[Typed extension proposal]
  H --> I{Operator approval}
  I -->|Approved once| J[Expanded bounded project]
```

The first invention domain measures exact comparator count. The trust boundary is the controller, not the candidate's claims. No arbitrary new executable laboratory is installed. [Campaign E](CAMPAIGN_E.md)

## 4. Knowledge and provenance

```mermaid
flowchart TD
  A[Sealed goal and verification result] --> B[Derived knowledge record]
  B --> C[Indexed concepts]
  B --> D[Versioned hypothesis assessments]
  B --> E[Experiment dependency lineage]
  F[Retry and failure journal] --> G[Operational failure history]
  C --> H[Bounded context retrieval]
  D --> H
  E --> H
  G --> H
  H --> I[Future plan or controlled follow-up]
```

Numerical observations are replayed before indexing. A fixed registry tracks six initial finite hypotheses; support is not a proof, while a valid counterexample can refute the corresponding bounded claim. Research dossiers and operational failures do not become mathematical evidence. Retrieval uses controlled concept aliases and indexed conjunctions, not neural embeddings. Historical evidence remains retained. [Campaign D](CAMPAIGN_D.md)

## 5. Model and capability boundary

```mermaid
flowchart TD
  A[Configured role and task] --> B[Check hard model and project quotas]
  B -->|Eligible| C[Persist reservation before call]
  C --> D[Configured model adapter]
  D --> E[Strict response validation]
  E -->|Valid| F[Trusted bounded candidate]
  E -->|Invalid| G[Charged failure / fallback]
  B -->|Unavailable| G
  F --> H[Controller admission and independent verification]
```

Gemini use is opt-in. Role-specific validated-response reliability adjusts routing within existing hard limits, not scientific competence. The planner leaves an attempt for the critic when using model collaboration. Local provider and procedural fallbacks do not expand permissions. Provider-day limits are distinct from UTC experiment-day limits. The ledger records estimates and reservations; Google is authoritative for account access and billing. [Gemini fleet](GEMINI_FLEET.md) · [Campaign C](CAMPAIGN_C.md)

## 6. Operations and state ownership

| State surface | Owner / semantics |
| --- | --- |
| SQLite goals, tasks, dependencies, agents, reservations | Single-owner engine; durable authoritative state. |
| Hash-linked ledger and seals | Integrity and reconciliation evidence; not protection against a privileged full-history rewrite. |
| Knowledge projection | Source-checked derived index, transactionally maintained. |
| Coding and research artifacts | Retained with source/digest provenance. |
| Heartbeat | Private bounded atomic JSON; advisory only, no execution authority. |
| Dashboard | Loopback read-only HTTP or standalone HTML; does not open SQLite. |
| Snapshot | Stopped-owner immutable archive with verified manifest; restore into new path. |

Daily limits, storage pressure and missing required capabilities pause managed operation; explicit finite limits terminate. SIGTERM/SIGINT are cooperative at cycle boundaries, while crash recovery uses the durable scheduler. The same quota ledger must remain authoritative for a cloud project. See [operations](OPERATIONS.md) and [Campaign F](CAMPAIGN_F.md).

## 7. Scope and historical design

The v1.0 system is a bounded autonomous experimenter and invention engine, not general intelligence, unrestricted self-improvement, a distributed worker cluster or a proof of long-term scientific utility. No hosted deployment, publication or privileged new tool can be authorized by a model response. Historical design: [v0.1 architecture](ARCHITECTURE_v010.md), [master specification](MASTER_SPEC.md). Future research: [roadmap](ROADMAP.md).

## 8. Campaign G: versioned laboratory registry

```mermaid
flowchart LR
    A[Operator opt-in / procedural or cognitive plan] --> R[Trusted immutable registry]
    R --> B[Family, bounds, version, cost validation]
    B --> S[Atomic scheduler / durable ledger]
    S --> L[Graph / structure / optimization kernels]
    L --> V[Independent finite oracle and witnesses]
    V --> K[Sealed evidence and bounded knowledge projection]
    K --> A
```

The registry holds exact trusted IDs, schema bounds, domain, capability and
evidence semantics, cost estimates, deterministic sampling/follow-ups and
direct execution/verification/input hooks for v1 families. The legacy
specialized engine adapters for coding, research dossiers and invention remain
unchanged. No import paths or executable hooks are accepted from a model.
New fingerprints include mandatory version=1; old parameters are not rewritten.
Per-family pending limits and the global 128 abstract-cost-unit cap are
admission constraints, not latency estimates. New families drain on opt-out;
they cannot admit additional work. See [Campaign G](CAMPAIGN_G.md).

## 9. Campaign H: method-aware multidisciplinary laboratories

The existing immutable registry now describes 31 families. The fifteen new families use trusted independent producer/reference hooks; the scheduler and quota system are unchanged. H evidence records carry a method class and uncertainty kind, distinguishing bounded exact checks, numerical errors, stochastic intervals, simulations and structural checks. Historical records retain their original shapes. Admission considers least-admitted eligible families and recall reserves domain diversity when science is enabled. No empirical scientific claim follows from a verified computational record. See [Campaign H](CAMPAIGN_H.md).

## 10. Campaign I: cross-domain research director

The opt-in director adds an append-only typed journal, immutable scoped predicate candidates, distinct evidence roles, a namespaced graph, registered two-stage dataflow adapters, and fair/adaptive opportunity allocation. Source and target verification remain independent; a verified source cannot authorize arbitrary target parameters. Corpus sources enter only via explicit licensed local ingestion and produce structurally checked citation packets. See [Campaign I](CAMPAIGN_I.md).

## 11. Campaign J: generalized invention

The opt-in J portfolio adds bounded algorithm and symbolic projects plus Docker-only software projects, integrated with the unchanged goal/task scheduler and quota system. Trusted candidate searches preserve discovery-only selection, separate holdout/replication, negative outcomes and typed acceptance. The software verifier pins an immutable local image and checks a new independent partition. Content-addressed bundles are tied to the verified parent goal and sealed export journal; snapshots validate their actual bytes. See [Campaign J](CAMPAIGN_J.md).

## 12. Campaign K: controlled laboratory synthesis

The opt-in K controller maintains an append-only digest-bound approval lifecycle over strict inert typed graph proposals. Preflight checks independently enumerated fixtures, oracle separation, mutations, capabilities and resource bounds. A scoped local operator approval admits one scheduler canary; verified canary and explicit activation are required for later runs. Separate trusted worker processes and independent oracle evidence are versioned and replayable. No arbitrary executable operators can be installed. See [Campaign K](CAMPAIGN_K.md).

## Campaign L — portfolio layer

`portfolio.py` strictly parses and normalizes versioned operator JSON, hashes its canonical form, and supplies exact rational weighted preferences plus historical family caps. Admission routes share the caps; execution of already-admitted tasks is not filtered by new admission eligibility. Cross-domain targets, staged invention and approved compositions retain their independent constraints. `resources.py` aggregates bounded per-process timing distributions and cycle-boundary queue measurements; it does not affect scheduling. Atomic local admission control pauses new work, drains existing tasks and survives verified archives. The dashboard distinguishes liveness from admission readiness. No profile grants network, executable or approval authority.

## v2.0 trust and scheduling summary

The portfolio is an admission restriction, never a new capability source. The controller admits only registered families with compatible budgets. Model and procedural suggestions remain untrusted input. Existing tasks drain independently of profile eligibility; K approval and activation stay distinct. Independent checks seal evidence before knowledge, cross-domain reuse or artifact export. See [final acceptance](CAMPAIGN_L.md) for the finite verified scope.

## Experimental v3.0 architecture (M–T)

The opt-in unified configuration retains the fixed-family scheduler and shared budget/journal. M's persistent frontier admits reviewed spaces with explicit fair service; N evolves typed finite programs; O qualifies CPU/CUDA backends; P distinguishes exact proof, bounded observation, refutation and unknown; Q controls composed laboratories; R links checked results to licensed source passages; S uses local workers or explicitly configured authenticated remotes. T's journal-derived auxiliary rotation prevents laboratory/literature activity from monopolizing frontier dispatch. See [T contract](CAMPAIGN_T.md).

```mermaid
flowchart LR
    CLI[Reviewed CLI profiles] --> C[Single coordinator]
    C --> J[(Sealed journal and shared quotas)]
    C --> M[M durable frontier]
    M --> N[N typed synthesis]
    M --> O[O qualified hardware]
    M --> P[P proof search]
    C --> S[S supervised workers]
    S --> M
    N --> T[T frozen evidence transfer]
    T --> Q[Q review and explicit authorization]
    P --> J
    O --> J
    Q --> R[R licensed evidence follow-up]
    R --> J
    Q --> J
```

The version-2 Q transfer plan binds one verified N record and its frozen candidate, reconstructs actual metamorphic cases, and checks an exact finite P certificate. Old Q version-1 records retain their original verifier. Version-2 worker environments have a distinct registry and source digest; old approvals cannot be reinterpreted as current execution authority. Literature outputs remain inert follow-up proposals. Remote workers cannot write the ledger. Generated Python/C++ remains confined to the existing pinned Docker interface.
