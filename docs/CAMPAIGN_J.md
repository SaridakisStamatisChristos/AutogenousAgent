# Campaign J — v1.4 generalized algorithm, symbolic and software invention

Baseline: v1.3 main d23add02620d6735b8075a8a5fc12c7635a455e3.
[PR #13](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/13).

## Contract and acceptance ledger

| Stage | Implementation | Evidence gate |
|---|---|---|
| J1 | Versioned typed projects, objectives, baseline, search, separate partitions and explicit acceptance states. All rejected discovery comparisons retained. Original E approval protocol untouched. | Exact replay, mutations, historical E project and approval migration. |
| J2 | Graph shortest paths, range indexing, bounded knapsack; registered algorithm templates and independent finite oracles. | Exhaustive small graph and range checks, independent knapsack enumeration and DP, held-out cost and repeated timing comparisons. |
| J3 | Bounded integer/rational AST, canonical forms, finite predicates, recurrences, exact Newton-basis discovery fit and independent arithmetic. | Invalid syntax/types/fuel bounds, independently checked closed-form coefficients, falsified and surviving finite conjectures. |
| J4 | Procedural closed-interval range-index software library; independent trusted oracle; discovery-only selection; pinned image, real separate isolated holdout and replication. | Hosted Docker execution, incorrect candidate rejection, complete source and test export, fresh-seed isolated reuse, automatic admission. |
| J5 | SHA-256 bundles with source/recipe, regression tests where applicable, report, manifest, original interpreter metadata and parent goal seal; append-only export events. | Bounded catalog, exact ABI/domain/image compatibility, missing/tampered bytes rejection, interrupted export recovery, restored artifacts and replay. |
| J6 | Shared scheduler/lifetime/daily/pending budgets, actual v1.3 migration, inherited test matrix and CI. | Hosted acceptance jobs and post-merge exact-tree evidence. |

Assumptions: registered parameterized algorithms and procedural candidates, no model-generated executable authority. Standard-library runtime only. Two new registry families are separately opt-in; G/H flags and E comparator approval semantics remain unchanged. The old fixed registry-size checks now verify the exact original portfolio while allowing the new families.

## Architecture

```mermaid
flowchart TD
    A[Autonomous invention admission] --> B[Versioned problem and baseline]
    B --> C[Discovery-only candidate search]
    C --> D[Frozen selection]
    D --> E[Independent holdout]
    E --> F[Independent replication]
    F --> G[Sealed evidence and acceptance]
    G --> H[Content-addressed artifact bundle]
    H --> I[Compatibility and provenance checks]
    I --> J[Trusted recipe replay or isolated software reuse]
    C --> K[Negative candidate history]
    E --> K
    F --> K
```

All autonomous projects use the existing two-task execute/verify scheduler and lifetime/daily/pending budgets; the whole bounded candidate batch is charged as one experiment. The J admission policy alternates with ordinary cognitive/director work and prioritizes least-visited registered invention domains. Software admission requires ready local isolation. Opt-out prevents new J work; deterministic admitted work can drain, and software work waits for its capability. No host execution fallback.

## Algorithm invention

| Domain | Baseline | Search space | Independent oracle | Exact objective |
|---|---|---|---|---|
| Graph shortest path | Early-stop BFS | Bidirectional BFS, full BFS, first DFS path | Floyd–Warshall | Neighbor inspections |
| Closed-interval range index | Two binary bounds | Linear scan, bounded binary, ordered scan | Direct finite count | Executed key-boundary comparisons |
| Knapsack | Full subset enumeration | Branch-and-bound, value order, density order | Capacity DP | Search state visits |

Discovery, holdout and replication have domain-separated seeds and disjoint size ranges. Each project runs eight cases per partition. Candidate selection sees only discovery; the selected candidate is not changed if later checks fail. Both holdout and replication must strictly improve exact cost to label replicated improvement. Correct-but-not-improved is retained and exportable as evidence, not marketed as victory. A rejected selection cannot be exported as a reusable algorithm.

Graph cost excludes adjacency construction; range count excludes loop bookkeeping and input sorting; knapsack state visits are not identical CPU operations and exclude preprocessing. Capacity DP is an established independent reference and is timed separately, not counted as a directly comparable search state. Wall-clock samples are five repeats on equal holdout inputs; no speedup or SOTA claim.

### Initial hosted benchmark

[Run 46436668590](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46436668590) exercised six fixed seeds per algorithm domain (18 projects). Aggregate exact costs:

| Domain | Baseline holdout | Selected holdout | Replicated improvements / 6 | Negative discovery candidates |
|---|---:|---:|---:|---:|
| Graph shortest path | 121 | 105 | 1 | 3 |
| Range index | 2254 | 2124 | 6 | 0 |
| Knapsack | 6528 | 1236 | 6 | 0 |

Five graph projects had no replicated improvement. No selected candidate was rejected on this benchmark; incorrect DFS discovery candidates were retained. All figures describe this bounded workload and named objectives only; timing and raw trials are in the CI artifacts. The range comparison counter was subsequently tightened to exactly one actual Python boundary comparison per binary iteration (same abstract count). Release CI must rerun the gates.

## Symbolic research

Typed ASTs admit bounded integer/rational literals, variables, arithmetic, binomial coefficients, recurrence, comparisons and no arbitrary executable code. A seed generates the recurrence with integer coefficients, polynomial degree bound and a discovery-only Newton-basis fit from exact finite differences. Candidate perturbations provide falsification opportunities; an independently expressed closed form provides a comparison. Fit points are not counted as independent checks. Holdout n=9..16 and replication n=17..24 are separate. Every result has finite_survival, counterexample or unknown status; no proof backend and no theorem claim.

## Software invention and reusable artifacts

The procedural controller specifies a complete closed-integer-interval count library: arbitrary integer list and inclusive query bounds, duplicate-safe output. Registered source templates include direct scan, binary index and an exclusive-upper candidate. The selected source is frozen before holdout; each sandbox receives only its own inputs and never the oracle or other partitions. Source, output and case hashes, image ID, Python version and original project evidence are preserved. The audit replays recorded test evidence structurally; actual isolation runs are the engine verification stage and hosted Docker gate, not a claim that every audit reruns Docker.

Run 46436668590 selected binary_index, rejected exclusive_upper on 10/12 discovery cases, passed 12 holdout and 12 replication cases, replayed 24 exported-library cases and passed 12 fresh-seed reuse cases in pinned Python 3.11.18 Docker. Source and generated regression tests, manifest and verification report are in the CI artifact. This is a bounded working library, not unconstrained model software invention.

Artifact directories are addressed by SHA-256 of their canonical manifest. The exact parent goal and evidence seal, environment, seed, ABI, domain, evidence label and file hashes are checked before reuse. An append-only export event detects deletion or substitution during snapshot checks. If interruption occurs after atomic directory rename but before the event, snapshot verification fails closed; rerunning export can seal the exact original bytes, not overwrite them. Missing previously sealed exports require restoring a verified snapshot. Software reuse requires the exact pinned local image and executes only through Docker; general recipe replay uses the trusted implementation and sealed seed.

## Migration and verification

Run 46436668590 passed all eight jobs and 331 tests on each supported interpreter. Actual v1.3 migration 61 → 90 goals preserved 31 family identities, 1,206 events, 122 tasks, 85 dependencies, 61 knowledge records, 1,357 terms, six legacy hypotheses, ten legacy assessments, 38 director records including local corpus/citation packet, two real old dossier artifacts and one simulated inference reservation. Legacy E project and approval remained auditable. Ten J projects and ten exported bundles survived restoration.

The first run (46435824788) passed all eight jobs, but inspection found that the migration's old artifact directory was empty and symbolic candidates were fixed formulas. A subsequent strengthening pass added actual old dossier/corpus fixtures, seed-generated discovery fitting, sealed export events, missing-byte detection and fresh-seed reuse. The second complete run passed. Final release checks additionally test autonomous Docker admission, export interruption and installed v1.4 CLI; exact release evidence is attached to PR #13.

## Operator commands

```bash
python -m autogenesis --home habitat run --no-coding --cognitive --knowledge --generalized-invention --max-experiments 40 --cycles 500
python -m autogenesis general-invention replay --json '{"version":1,"domain":3,"seed":17,"effort":4}'
python -m autogenesis --home habitat general-invention catalog --limit 8
python -m autogenesis --home habitat audit
```

For software, pre-pull the reviewed local sandbox image and omit --no-coding. Stop the engine before exporting or reusing. Use general-invention show/export with --goal ID; reuse/replay-artifact with --id HASH --domain DOMAIN. Software replay also requires --image-id EXACT_ID and --seed FRESH_SEED; never import exported candidate code into the host. No automatic deployment or external repository merge is performed by AUTOGENESIS. For upgrades stop the old owner, archive, verify, restore to a separate habitat, and audit; do not mix writer versions.

## Limits

Registered search templates rather than open-ended arbitrary algorithm generation; one software library contract, four non-software invention domains, finite bounded evidence, no novelty/empirical/theorem/SOTA claim. Globally blinded holdout and live Gemini/target-host endurance remain unverified. Campaign K governs proposing new laboratories and cannot be inferred as granted authority by J.
