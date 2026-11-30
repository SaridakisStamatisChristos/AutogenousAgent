# Campaign B — v0.6 autonomous execution kernel

Baseline: v0.5 merged on GitHub at `59e0b6b67c46f66df51195577c0665ab4fc92470`; local baseline content tree `056d10d2099be4157558a63b200f0648b410651c`. The campaign preserves existing labs, strict oracles, provider reservations, evidence labels, no-host-execution boundary, and historical goals. No new Python runtime dependency, network tool, external deployment or arbitrary task interpreter is introduced.

## Contract and architecture

| Requirement | Implementation | Acceptance evidence |
|---|---|---|
| B01 Durable task graph | `scheduler.py`, `store.py`: schema v2, paired execute/verify tasks, immutable backward dependencies | Task and edge seals, migration and rollback tests; seeded 40-goal independent topological oracle |
| B02 Atomic dispatch/completion | `engine.py`, `scheduler.py`: claimed attempt token, atomic task/goal transitions and ledger entries | Stale dispatch/completion refusal, injected completion failure, real process exit tests |
| B03 Recovery and bounded retries | persisted attempts, ready-at UTC epoch, source checkpoint, exponential backoff | Actual subprocess exits after execute/verify claim, bounded retry, artifact reuse/refusal and snapshot tamper tests |
| B04 Capability-aware dispatch | earliest eligible task; legacy verification fairness; failure propagation; disabled/unavailable Docker bypass | Capability filter, failed DAG branch, unavailable proposal flood, legacy fairness tests |
| B05 Resource and operator control | pending capacity, daily/lifetime admission budget, existing storage floor and bounded forever history; paginated `queue` | Config boundaries, queue limit and pagination, budget drain, 1,000-goal run |
| B06 Retain A verification and deployability | Original regression suite, additive migration, snapshot verifier, wheel and CI | All 123 prior tests unchanged; additional 28 tests; Python matrix and real Docker CI gate |

```mermaid
flowchart TD
  A[Validated goal / quota admission] --> B[SQLite execute task]
  P[Older successful verification tasks] --> B
  B --> C{Eligible capability and deadline?}
  C -->|yes| D[Claim durable attempt]
  D --> E[Existing laboratory]
  E -->|success| F[Atomic result + execute success]
  F --> G[Independent verify task]
  G --> H[Atomic evidence + verdict]
  E -->|transient / interrupted| I[Bounded retry with persisted deadline]
  I --> C
  E -->|permanent / exhausted| J[Fail and cancel dependent branch]
  G -->|temporary dependency failure| I2[Verifier-only retry]
  I2 --> G
  H --> K[Sealed research history]
```

### State semantics

Each goal has an execution task and verification task. Both start queued. The verifier depends on its own producer; optional external dependencies are verification task IDs of older goals. Edges are immutable and always point to smaller IDs, so cycles cannot be constructed through admission. A prerequisite must **succeed**, not merely terminate. Dossier success means citation/provenance checks, not scientific truth. Failed/cancelled prerequisites cancel downstream work in bounded batches (up to 64 per call). Unrelated eligible work continues.

`queued/retry -> running -> succeeded/failed` or `running -> retry`, and queued/retry tasks can become `cancelled` when prerequisites fail. Claim increments the attempt number exactly once, persists the transition and (for execution) sets the goal running. A completed producer stores its result and releases verification atomically. The attempt token prevents stale completions and stale dispatch before laboratory I/O. Failed verification is not successful evidence.

A single exclusive habitat owner controls execution. There are no distributed leases or competing workers; OS release of the lock after process death is the ownership boundary. Legacy raw `Store` operations are retained for existing tooling and tests, not a second dispatcher. Do not mix application versions or use concurrent low-level writers. The SQLite database is the scheduler's authoritative state. Task row and dependency digests are recorded in the existing anchored event ledger; this detects ordinary corruption, not a privileged attacker who rewrites all data and seals.

### Interruption and retries

An interrupted managed task is never promoted merely because an artifact exists. On restart after ownership is acquired, tasks with safe replay are retried; unknown legacy running/proposed goals keep the v0.5 conservative rejection behavior. Historical pending verification is still eligible and cannot starve behind newer managed tasks.

Attempt budget defaults to 3 per stage, is stored per task at admission, and is not reset on restart. A transient failure or process interruption consumes an already claimed attempt; retry delay is `min(300, 2**attempt)` seconds. No attempt is consumed just because a capability is unavailable before dispatch. Generic lab/validation errors are terminal, not blindly retried. Once the attempt budget is exhausted the producer is blocked or verifier rejected. Retry keeps the goal identity; provider quota reservations remain charged. UTC wall-clock deadlines assume a reasonably synchronized machine clock; clock regression can delay a retry. Execution is at-least-once up to the configured attempt budget, not exactly-once external I/O.

Coding persists its immutable source and a sealed `{sha256, origin}` checkpoint before executing it. Retries reuse and validate the same source, without regenerating it or refunding model quotas. A crash between file publication and checkpoint commit fails closed, retaining the incomplete file. A research dossier written before its result transaction commits is likewise preserved and rejected rather than overwritten. These are explicit conservative decisions: no cross-filesystem transaction or arbitrary external side-effect replay is claimed.

### Resources and CLI

- `--max-pending-tasks` (2–4096, default 64) caps active managed tasks, including dependency waits and retries; a goal admits exactly two tasks. Existing active tasks are retained if the limit is lowered. Historical completed tasks and evidence are retained, never silently pruned.
- `--task-max-attempts` (1–10, default 3) applies to newly admitted tasks only. Existing daily/lifetime experiment limits apply to **new goals**, while admitted work drains at the boundary. Retries are separately capped by persisted attempt budgets. Existing Gemini and OpenAlex quota accounting is unchanged.
- Capability filters bypass unavailable coding tasks and prevent repeated proposal-only admissions while one coding goal is pending. Explicitly disabled work remains in the queue. At capacity, admission pauses; forever mode sleeps on idle/backoff rather than spinning. Existing storage reserve and bounded history apply. There is no hard total disk quota; use operator-managed quotas and snapshots for indefinite retention.
- `python -m autogenesis --home habitat queue` displays up to 50 active tasks by default. `queue --all --limit 50 --after 0` includes completed tasks and returns `next_after` for bounded keyset pagination. It does not dispatch tasks. Like existing status commands, opening a legacy habitat can apply the additive schema migration.
- Python-level `Autogenesis.schedule_candidate(tick, founder, candidate, score=0.0, dependencies=(verify_task_id, ...))` validates the existing lab contract and admits within quotas. Campaign C/E may use this graph API for multi-step research planning. The current autonomous selector still proposes bounded laboratory goals, not arbitrary software, tools or new laboratories.

### Upgrade and rollback

Stop the existing engine, take an offline verified snapshot using v0.5, and keep it immutable. Start v0.6 against a separate working habitat. Schema v2 migration first validates the v0.5 ledger/state and transactionally adds tasks, dependencies, indexes and a baseline event. It does not rewrite legacy rows or the historical hash chain. Interrupted migration rolls back, so retry is safe. Rollback means stop v0.6 and restore the pre-upgrade snapshot to a new working habitat with v0.5; new v0.6 evidence stays archived separately. No in-place downgrade or mixed-version writer guarantee.

## Evidence and limits

Local Python 3.13.5 Linux: 152 regression tests passed (123 existing, 29 added). Compile and wheel build succeeded. Actual v0.5 habitat: 50 goals, 4 agents and 417 events preserved byte-for-byte at the row/prefix level; migration audit passed at 418 events, continued to 100 goals and 1,332 events, then snapshot verification passed. Separate 1,000-goal offline run: 944 computational results verified, 56 dossiers evidence-checked, all 2,000 tasks succeeded, 18,212 ledger events; SQLite `integrity_check` returned `ok`. These finite local runs are not long-term or throughput guarantees. No live Gemini calls were made. First hosted Docker attempt exposed an out-of-range scheduler fixture seed; the seed was corrected within the existing laboratory contract, and an offline regression now executes the identical scheduler fixture with mocked transport. Hosted CI must separately pass the Python 3.11–3.13 matrix and real Docker trusted-code scheduler restart gate. Local Docker unavailable. Rootless target-host validation and months-long operations remain outside Campaign B.

Design choices: keep standard-library Python/SQLite, one owner, one execute and one verify task per goal; avoid distributed brokers, arbitrary command execution, automatic deployment, unbounded retry, or deletion of evidence. Task planning beyond existing labs belongs to later campaigns. No production security, scientific novelty, general intelligence or exactly-once provider-call guarantee.
