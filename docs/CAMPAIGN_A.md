# Campaign A — v0.5 core assurance evidence

Baseline: `80eced7296544a5a6618a9e4c7c7363d3605d173` (v0.4.0). Scope: preserve all existing laboratories, model caps, safety boundaries and historical evidence while fixing the 15 audit findings. Python remains standard-library-only. The active engine is a single writer; no automatic deletion, external publication, host execution of model-authored code, or trusted-kernel self-modification is introduced.

## Requirement ledger

| ID | Repair | Executable gate |
|---|---|---|
| A01 | Strict recursive JSON type/value equality; full batch length; Boolean identity in verification | Integer-as-Boolean and nested type confusion rejected; missing and extra outputs rejected |
| A02 | Separate SQLite exclusive owner lock; release on process exit or initialization failure | Second engine refused in same process and subprocess; abrupt process exit releases lock |
| A03 | Transactional state seals and locally stored ledger anchor; validate prior seal before update or bounded read | Raw result mutation, subsequent attempted laundering, deleted rows and counter tampering rejected |
| A04 | Atomic goal creation, transitions and corresponding events; nested savepoint rollback; recover proposed/running in bounded batches | Injected ledger error, subprocess exit mid-transaction, nested rollback and committed orphan restart |
| A05 | Bounded 256-cycle ring in forever mode; finite mode retains complete requested history | 601 simulated cycles retain 256; 300 finite cycles retain all |
| A06 | Capability-aware pending query and retry at budget boundary | Blocked coding head does not starve numerical work; daily boundary defers until sandbox returns |
| A07 | Stream both subprocess pipes with 200,000-byte caps, timeout, named-container cleanup and disabled daemon logging | Real child stdout/stderr floods, timeout and mocked Docker cleanup; real Docker integration job added |
| A08 | Transactional sequence/head anchor; detect missing anchor, gaps and tail truncation | Tail deletion and subsequent append refused; missing anchor not reinitialized |
| A09 | Strict numerical observation schema and complete finite timing map | Empty, missing, extra, Boolean, nonfinite and negative measurements rejected |
| A10 | Canonical Markdown rendering verified alongside JSON; coding source and provenance checked | Markdown mutation and source-origin mutation rejected; rehashed archive cannot conceal dossier mismatch |
| A11 | Bounded candidate resampling and nonfatal exhaustion outcome | Forced duplicate generator collision returns controlled idle cycle |
| A12 | Periodic sandbox discovery and failure-triggered invalidation; infrastructure errors deferred | Refresh and cooldown tested, Docker exit 125 is not candidate rejection |
| A13 | Legacy task-specific local generation consumes shared router budget/cooldown | One-call cap applies to extended tasks; original fleet tests retained |
| A14 | No implicit lifetime cap with CLI `--forever`; explicit lifetime/daily limits preserved | CLI finite/default/explicit limit tests, original UTC quota tests |
| A15 | Transactional counters; indexed recent/eligibility/quota queries; free-space guard; exclusive offline snapshot and verification | Low-disk refusal, snapshot/tamper checks, v0.4 migration, endurance and independent raw SQL counts |
| CI | Permanent Python 3.11–3.13 regression, compile, checksum, CLI, wheel gates; separate real Docker integration | `.github/workflows/ci.yml`; only an observed successful remote run can close the hosted gate |

## Observed local verification

- Python 3.13.5 Linux: **123 unit tests passed**, including the original 94 and 29 new targeted regression tests. The original Docker command assertion patches the new bounded transport instead of `subprocess.run`; its isolation assertions remain unchanged.
- Actual old-source migration: v0.4 generated 40 goals, 4 agents and 174 ledger events. On first v0.5 audit, all original rows and the entire event prefix matched exactly; 219 events passed after sealing. Continued to 70 goals, audit passed (465 events), and snapshot verification passed.
- Offline endurance: 1,000 goals, 944 verified bounded computational results, 56 evidence-checked dossiers, zero blocked/rejected/pending; 8,211 ledger events passed audit. One observed run took 7.53 seconds, peak RSS 101,140 KiB. These are one-host observations, not a throughput guarantee or a multi-month endurance claim.
- Local Python wheel build succeeded. No live Gemini calls were made; Docker is unavailable in the local build environment. The hosted Docker job exercises trusted seed programs only and does not establish formal isolation or rootless target-host readiness.

## Compatibility and operational decisions

- Migration is additive and transactional; legacy chains are verified before their retained state is sealed. Existing v0.4 state was not authenticated by state seals; old undetectable corruption cannot be retrospectively ruled out. Back up before upgrading; do not run mixed-version writers. Restore the pre-migration copy for rollback.
- The head and seals protect against ordinary edits and truncations, not a privileged attacker who rewrites the complete database/anchors. Audit time grows with retained history. Runtime count queries use transactional aggregates; detailed queries remain indexed/bounded.
- Forever mode has no implicit lifetime cap only when requested via CLI (or `Config(max_experiments=None)`); sample service files retain their explicit caps. The free-space reserve is a preflight, not a hard filesystem quota. Snapshots retain data, require an inactive engine, and never prune the live habitat. Operators should manage storage and hard quotas separately.
- Artifact publication and SQLite are separate resources: a crash may leave an uncommitted artifact, but its goal is never promoted to verified merely because the file exists. Uncommitted artifacts remain available for investigation.
- Scientific dossiers remain `evidence_checked`, not fact-checked. Numerical and coding verification is finite and domain-bounded. No AGI, novelty, production security, or external provider readiness claim is made.

## Closure policy

All fifteen repair surfaces have implementations and local regression evidence. Hosted CI and real Docker integration are separate evidence gates. A green local suite is not a substitute for an observed hosted run. Live Gemini, rootless target-host Docker and months-long operations require separate deployment evidence.
