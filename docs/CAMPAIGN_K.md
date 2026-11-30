# Campaign K — v1.5 controlled laboratory synthesis

Baseline: v1.4 main d161fa19795d0f71b6f329f5c6c62b281b78b639. [PR #14](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/14).

## Contract and acceptance ledger

| Stage | Implementation | Evidence gate |
|---|---|---|
| K1 | Strict v1 inert content-addressed proposal with scientific question, domain, typed units, bounds, objective, termination, operator/oracle/verifier IDs, data requirements, resource estimate, risks, approval and test plan. | Strict normalization, unknown operator inert export, malformed/overflow/path/URL/coercion rejection. |
| K2 | Registered operator signatures, capability check, cost calculation, independent Floyd reference and third independent small-path enumeration; verifier mutation checks. | 75 exhaustive graphs per metric, four required mutation classes, incorrect fixture and circular-oracle falsifiers, bounded missing-capability review. |
| K3 | Digest-bound local operator approval tied to version, normalized plan, successful review, capability and 1–8-run budget. Append-only state machine; execution only through shared scheduler. | Modified digest, repeated approval, revocation, unregistered goals, forged lifecycle events, real fleet quota role mocked transport. |
| K4 | Isolated trusted worker, separate discovery and hidden partitions, exact verification, explicit post-canary activation, quarantine, dependency cancellation, disable and retire, versioned replay. | Failed execution and hidden canary, scope exhaustion, no premature activation, crash during activation, concurrent ownership guard, declined activation, snapshot restore. |
| K5 | Running-system procedural proposal, actual old v1.4 habitat upgrade, operator CLI lifecycle, benchmark, installed CLI and inherited CI. | Exact historical prefix, J artifact and E approvals retained, canary + two active runs, restored retirement and replay, full CI. |

The initial implementation deliberately uses a closed typed graph composition rather than allowing self-written executable code. Every proposal is a strict canonical JSON document sealed in the authoritative event journal and exportable as inert JSON. No new external service, network permission, executable installation or persistent secret is needed. The local operator trust boundary is the habitat's exclusive-owner lock and filesystem/database permissions, not remote authentication or cryptographic signatures from an external identity provider.

## Execution and authority flow

```mermaid
flowchart TD
    A[Running system or operator proposes JSON] --> B[Strict schema and content digest]
    B --> C[Capability/type/unit/resource review]
    C --> D[Independent fixtures and verifier mutations]
    C --> M[Unknown capability: inert specification only]
    D -->|Reject| Q[Rejected or quarantined evidence]
    D -->|Pass| E[Await explicit operator approval]
    E -->|Revoke before dispatch| R[Revoked]
    E -->|Digest and scoped budget| F[One bounded canary]
    F --> G[Independent hidden oracle check]
    G -->|Fail| Q
    G -->|Pass| H[Await explicit activation]
    H -->|Decline| I[Disable and retire]
    H -->|Operator activates| J[Scoped scheduler runs]
    J -->|Fail| Q
    J -->|Drain or exhaust| I
    I --> K[Immutable historical replay]
```

The versioned registry has one controlled composition family, separate from G/H/J ordinary model-planner portfolios. It cannot be scheduled by public candidate submission. Only the trusted K controller can enqueue a run after matching the sealed approval and phase; its goal and dispatch record are committed in the same transaction. The first run is a canary; no later run exists until successful hidden verification and explicit activation. Each subsequent run has a scheduler dependency on the previous verification task and uses the ordinary daily/lifetime/pending cost limits. Pending authorized verification is drained before unrelated new admissions. Approval is scope-limited, can be revoked before dispatch, and cannot be transferred to a modified digest. Terminal worker/verification failure quarantines the proposal and cancels dependent tasks; no additional runs are admitted. A passed canary can be disabled without activation, or a reviewed proposal retired without approval. Disable requires a drained verified lab; stop new admissions by opt-out, preserving already admitted work.

## Supported compositions

| Stage | Registered operator | Typed data |
|---|---|---|
| 1 | graph_generate_v1 | bounded graph parameters → simple graph |
| 2 | graph_bfs_v1 | graph → shortest-path distance matrix |
| 3A | graph_pair_count_v1 | distance matrix → ordered distinct reachable vertex pairs |
| 3B | graph_diameter_v1 | distance matrix → maximum finite shortest-path length in edges |

The reviewed oracle is a separate Floyd–Warshall implementation and metric reduction. Preflight independently enumerates simple paths for all 75 labeled graphs with one through four vertices per metric, checks the producer/oracle agreement and rejects wrong value, bool-as-int, missing case and wrong input digest mutations. Discovery and hidden streams have distinct seed namespaces, and mixed graph shapes are separated. Graph topology can coincide on tiny graphs; no globally blinded dataset or universal proof is claimed.

Each run allows 1–8 vertices, 2–8 cases per partition, bounded parameter integers, a five-second worker timeout and conservative abstract operation estimate (24,000 maximum per run). One run includes discovery and hidden verification, charged as one experiment. The dedicated Python subprocess runs only versioned trusted code with a reduced environment and fixed input/output schema; it is not an OS security sandbox for arbitrary untrusted code. Existing real Docker isolation remains mandatory for J software candidates and unchanged. No model-controlled import, path, shell, endpoint, credential or code is passed to the worker.

The optional model proposal is a single bounded attempt via the existing Gemini fleet role (complex ideation category, maximum target 2,048 output tokens; existing project/model caps and reservation semantics). A schema validator precedes acceptance; local fallback remains capped. Tests use mock transport through the actual quota router. No live credentials are used. Proposal attempts, number of proposals, review retries and per-proposal runs are bounded.

## Initial executed acceptance evidence

[Run 46447471322](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46447471322) completed the dedicated K job. The actual old v1.4 habitat contained 40 goals, 80 tasks, 53 dependencies, 780 events, 33 historical family signatures, 40 knowledge records, 961 terms, six legacy hypotheses, 11 director records, four existing J artifact files and one simulated failed inference reservation. Migration preserved all recorded historical rows, artifact bytes and quota record. The upgraded running system proposed a new laboratory; the test operator explicitly approved three runs, verified canary goal 41, activated and finished two more. All 43 goals and 86 tasks completed; the three composition runs covered 12 discovery and 12 hidden cases, were disabled and retired, and remained independently replayable after archive/restore.

The benchmark used two metrics, three graph sizes (2, 4, 8), eight cases per partition, five repeats per workload; each worker result was checked against independent oracle evidence. Raw timings, platform, cost estimates and replay evidence are CI artifacts. No comparative performance or scientific novelty claim.

### Failure/repair ledger

- First hosted run 46446331391 failed one new scope-exhaustion regression on Python 3.11/12/13: ordinary work consumed lifetime budget while an approved composed run awaited verification. Fixed admission ordering without increasing or weakening budget. Run 46446743791 passed all inherited jobs and tests.
- Adversarial review identified that the existing fleet router had no lab_proposal role, so mocked engine-only transport did not establish real route compatibility. Added a typed role with single-call budget and validator, retained existing provider quota logic, and tested the actual router with fake transport. Also capped missing-capability review retries. Run 46447209117 passed.
- Added actual v1.4 migration with a real J artifact, bounded benchmark and operator CLI path (run 46447471322). The final release additionally permits decline/retirement without activation and tests installed v1.5 CLI. Exact release gates are attached to PR #14.

## Operator commands

Run the system briefly to create an inert proposal:

```bash
python -m autogenesis --home habitat run --no-coding --cognitive --knowledge --lab-synthesis --cycles 1 --max-experiments 20 --interval 0
python -m autogenesis --home habitat lab-synthesis list
```

Inspect/export with show/export --id DIGEST. If the reviewed contract is acceptable, stop the owner and explicitly approve:

```bash
python -m autogenesis --home habitat lab-synthesis approve --id DIGEST --runs 3
python -m autogenesis --home habitat run --no-coding --cognitive --knowledge --lab-synthesis --max-experiments 1 --cycles 30 --interval 0
python -m autogenesis --home habitat lab-synthesis show --id DIGEST
```

On an empty habitat the lifetime limit of one reserves the canary demonstration; for an existing habitat use its current goal count plus one, and adjust daily limits explicitly. When phase is canary_passed, the operator may activate, then run with enough remaining budget. Use activate --id DIGEST; disable --id DIGEST and retire --id DIGEST on a drained lab; revoke --id DIGEST before dispatch. Replay with replay --goal GOAL_ID. Schema emits an example of the strict v1 format; unknown operator proposals can be exported for separately reviewed implementation but cannot execute. CLI operations require the running engine to release exclusive ownership. Never run two writers against the same habitat. Upgrade by stopping v1.4, archiving, verifying and restoring into a separate directory; no destructive migration or automatic release deployment.

## Limits

K supports two finite graph metric compositions, not arbitrary laboratory languages or self-generated executable tool installation. Model proposal transport is mocked; live provider and target-host operation remain unverified. Hidden cases are separate deterministic partitions, not secret from someone with repository access. This is a local trusted-operator authorization boundary; the system does not defend against an administrator with arbitrary filesystem/code execution. K does not authorize Campaign L or unrestricted self-modification.
