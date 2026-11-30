# Campaign D — v0.8 knowledge accumulation

Baseline: GitHub v0.7.0 merge `5fa4f0dceec4f749a04c36b836c2c235056a671f`, source tree `bdc052dea397ac05643e2981775c010ea4857f17`. Preserve the 185 existing regression tests, mathematical domains, scheduler/role contracts, provider limits, sandbox, ledger, source artifacts and prior history. No new runtime package, network destination, tool authority or automatic deployment.

## Requirements and acceptance gates

| ID | Contract | Implementation and evidence |
|---|---|---|
| D01 | Persistent knowledge graph and provenance | `knowledge.py`, `Store.update_goal`, transactional indexed records/terms/assessments, existing dependency edges; exact reconciliation, tampering and process-crash tests |
| D02 | Hypothesis registry and contradiction detection | Six fixed universal claims over the finite affine and modular domains, observed support/counterexamples, narrower revision links; independent enumeration of 1,000 distinct inputs, numerical replay and cross-record prime-prefix consistency |
| D03 | Failure memory | Sealed rejected/blocked records, historical operational failure events and retry/cancellation transitions; failed infrastructure is not scientific refutation, successful retry retains original failure history |
| D04 | Bounded semantic retrieval and lineage | Controlled concept aliases, conjunctive indexed search, keyset pages, provenance SHA-256, direct dependency and recall/follow-up edge types; query bounds, injection handling, lineage pagination and index tamper tests |
| D05 | Cumulative use across sessions | Opt-in historical recall prioritized by counterexamples and domain diversity, shared typed context with unchanged size cap, bounded novel follow-up variation; restart, shared role context, historical-seal and real-Docker fixture tests |
| D06 | Migration and unchanged assurance | Additive schema and transactional backfill, pre-upgrade history preservation, snapshots, prior test suite, Python CI matrix and real Docker integration; no live Gemini claim |

## Architecture

```mermaid
flowchart TD
  A[Existing independent verification] --> B[Sealed goal + event transaction]
  B --> C[Derived knowledge record]
  C --> D[Concept term edges]
  C --> E[Hypothesis assessments]
  E --> F[Finite counterexamples and candidate refinements]
  B --> G[Existing scheduler dependency edges]
  B --> H[Operational failure history]
  D --> I[Bounded operator retrieval]
  E --> I
  G --> I
  H --> I
  F --> J[Historical evidence recall]
  C --> J
  J --> K[Shared planner and critic context]
  J --> L[Bounded procedural follow-up]
  K --> M[Campaign C typed admission]
  L --> M
  M --> N[Campaign B scheduler]
  N --> A
```

### Evidence and integrity

`knowledge_records` has one record per goal in a verified, evidence-checked, rejected or blocked state. A blocked goal may later run again, so this projection is not an immutable event history; the anchored ledger retains its past failures. `knowledge_terms` stores deterministic controlled concepts. `knowledge_hypotheses` is a fixed registry with a digest in the versioned `knowledge_baseline` event. `knowledge_assessments` links applicable hypothesis IDs to finite observations and their assessment. Existing scheduler prerequisites and recall/follow-up events supply the other graph edge types. SQLite is the sole persistence mechanism.

Projection updates occur inside the same transaction as the sealed goal transition. Existing projection data is checked before replacement; a crash rolls back both the goal and its derived index. Backfill after migration audits existing state before committing the new tables and baseline marker. Missing initialized tables or marker refuse silent recreation. Full audit reconciles all records, terms, assessments, registry and historical recall provenance with sealed goals. Numeric replay uses the existing independent lab verifier, and an additional cross-record invariant requires prime counts and maximal observed gaps not to decrease as the verified finite prefix increases. Invalid numeric results carrying a positive verification flag fail audit rather than enter context. Missing evidence in older manual records remains unsubstantiated. This is local tamper evidence, not protection against a privileged party rewriting the entire database and its anchors.

Evidence classes:

- `finite_observation`: independently replayed numerical result, not a proof or novelty claim; sorting timings are excluded.
- `finite_test`: previously independently checked finite code tests with stored source digest/origin; the knowledge index does not re-execute code on the host. Snapshot verification checks retained artifacts as before.
- `structural_only`: dossier structure/citation integrity, not scientific fact verification. No dossier claims enter model context.
- `operational_failure`: rejected or blocked experiment; never counts as a mathematical counterexample.
- `none`: missing or insufficient verification evidence; not eligible for recall.
- `conflicting_finite_evidence`: claimed verified numerical result that fails independent replay or lacks required observation data; fails audit.

### Hypotheses, retrieval and lineage

The six registered hypotheses are three affine recurrence claims and three modular multiplication claims. They are deliberately fixed, versioned and mathematically typed, including broader propositions that can be falsified and narrower alternatives. A finite counterexample refutes the corresponding universal claim in its scope. Positive finite observations yield `consistent_observations`, never `proved`; no observations yield `untested`. Once a parent is refuted its narrower registry child is labeled a revision candidate, not an accepted theorem. The registry does not ingest arbitrary prose or create unrestricted model-authored propositions; new hypothesis languages belong to future research work.

`knowledge-search` supports at most 256 characters and 16 distinct ASCII-normalized concept terms; known aliases such as `bijective` → `bijection`, `sorting` → `sort`, `counterexamples` → `counterexample`, and multiword controlled concepts are indexed. All terms must match, results are ordered by goal ID, and pages are capped at 200. This is dependency-free concept retrieval, not vector/embedding similarity or a general natural-language search engine. Unrecognized queries return no results. Empty queries enumerate records. Returned source-state SHA-256 values tie each result to its sealed goal. `hypotheses --id` pages through assessment evidence.

`knowledge-lineage` returns direct scheduler predecessors/successors, explicit knowledge-follow-up sources/successors, and the recalled context IDs for the admitted round. Scheduler and knowledge edges remain distinct: recalled evidence does not become an execution prerequisite. `knowledge-failures` returns bounded historical event identities, digests and safe categories without arbitrary exception prose; retry/failed/cancelled transitions retain stage and attempt metadata. Every CLI knowledge inspection first runs a full audit to detect omitted/tampered indexes; the full replay cost scales with history. Internal recall checks the selected source records and the engine audits on startup.

### Active reuse and bounded behavior

`--knowledge` requires `--cognitive`. The new projection is always maintained, but model/goal selection remains unchanged unless reuse is enabled. Recall selects up to four distinct historical counterexamples from the registered claims, then recent verified observations from allowed families, then recent verified context until the original eight-record cap. A planner and critic receive the same existing finite context format; no extra inference category, attempt, output ceiling or quota is added. Recalled IDs and strategy are anchored with the original cognitive start event, and the historical source seal must precede the recall. When procedural planning is used on every fourth internal tick, it may propose a novel one-parameter variation of a recalled affine/modular counterexample, using a fixed bounded candidate set. Its source and target are recorded atomically with the admitted graph. If no eligible novel variation exists, ordinary procedural planning remains available. All resulting goals still use the existing independent lab verification, capability admission and resource caps. Prior knowledge can influence planning but cannot approve an experiment or expand authority. No claim is made that this policy is statistically better than a no-recall baseline.

### CLI, migration and rollback

```bash
python -m autogenesis --home habitat run --cognitive --knowledge --no-coding --cycles 80 --interval 0 --max-experiments 50
python -m autogenesis --home habitat knowledge-search 'counterexamples' --limit 8
python -m autogenesis --home habitat hypotheses
python -m autogenesis --home habitat hypotheses --id affine.coprime_increment --limit 8
python -m autogenesis --home habitat knowledge-lineage 1 --limit 8
python -m autogenesis --home habitat knowledge-failures --limit 8
python -m autogenesis --home habitat audit
```

Pages use `--after` and `--limit` (1–200); `next_after` is a keyset cursor. For continuous model-backed operation, add `--knowledge` alongside `--cognitive` to the reviewed existing `--gemini-config ... --forever` command and keep the same quota ledger, credentials and isolation. No actual provider call is required for offline mode. The service templates are unchanged. Cloud inference transmits the bounded historical observations only if explicitly configured and enabled; see Campaign C for the live-provider gate.

Stop the old engine before upgrading, create a verified pre-upgrade snapshot, and work on a separate writable copy. The scheduler's existing SQLite `user_version=2` remains unchanged; the knowledge subsystem has its own versioned baseline marker. Migration is additive and never rewrites older goal rows, scheduler tasks, provider reservations or original events. Rollback restores the pre-upgrade snapshot using v0.7, with newer evidence retained separately. No mixed-version writer guarantee or automatic pruning. The derived index is included in verified habitat archives.

## Verification evidence

Local and hosted results are recorded separately. Hosted CI must pass all prior gates plus knowledge-enabled CLI/restart/retrieval/audit/archive and real Docker finite code-evidence recall. The Docker fixture is additionally run with mocked sandbox transport in the offline test suite. Live Gemini, target rootless Docker, semantic truth of dossier claims, open-ended hypothesis invention and months-long operation remain unverified. No AGI, novelty, production security or exactly-once API guarantee is claimed.

### Observed local results (final implementation)

- Python 3.13.5 Linux: 216 regression tests passed (185 inherited, 31 new). Independent exhaustive assessment comparisons covered 505 affine inputs and 495 modular inputs; all 1,000 matched their independent enumeration oracles. A real subprocess exit after the knowledge projection write demonstrated transaction rollback. The suite also injected index deletion, stale historical seals, false verification flags, malformed inputs, a correlated per-record oracle error, migration failure, and retry/restart boundaries.
- Actual Campaign C habitat upgrade preserved all 100 goals, four agents, 200 tasks, 124 dependency edges, 1,884 original event rows and three provider reservations, byte-for-byte at the SQL row level. It continued to 120 goals, 2,285 events and 37 cognitive rounds; knowledge and snapshot audits passed.
- Separate final offline 1,000-goal run: 964 verified finite observations, 36 structural-only dossier records, 2,000 successful tasks, 1,481 dependency edges, 519 cognitive/recall rounds, 122 explicit knowledge-driven follow-ups, 1,586 hypothesis assessments (1,038 supporting, 548 counterexample assessments), and 22,521 concept edges. These assessment counts are not distinct counterexample discoveries: one goal may assess several hypotheses. All 19,888 event records reconciled and SQLite integrity check returned `ok`. Maximum recalled context eight; oldest recalled goal was 1,517 internal ticks before its recall. Run wall time 15.06 s, peak process RSS 102,160 KiB, separate audit 2.24 s on this particular execution environment. No live model or external research calls. These bounded measurements are not speed-superiority or long-term deployment evidence.
