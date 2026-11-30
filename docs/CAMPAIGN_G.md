# Campaign G — v1.1 bounded laboratory expansion

Baseline: v1.0.0, main `1a58579d6bc2389fdf697edd4e072e4819c70291`.
[PR #9](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/9) contains the implementation and exact-head release gates.

## Scope and trust boundary

Nine new families are opt-in. The registry owns parameter bounds, schema version,
domain, evidence kind, capability, deterministic sampling and follow-ups, cost,
knowledge projection and trusted hooks. All 269 inherited tests and original
legacy fingerprints are retained. The existing specialized legacy adapters
remain intact. No model-selected imports or arbitrary executable extensions.
Per-family pending limits are eight tasks and the aggregate expansion cost cap
is 128 abstract units. Existing quota, task, storage and sandbox gates apply.

| Domain | Families | Bounds and evidence |
|---|---|---|
| Graph theory | graph_invariants, weighted_paths | n=0..16, exact coloring through n=8; canonical simple undirected graphs; independent witnesses and finite counterexamples |
| Data structures | priority_queue, disjoint_set, trie_prefix, interval_query | traces 0..128; key universe 0..15; reference semantics; paired queue comparison and replication |
| Optimization | knapsack, assignment, subset_search | n=0..8, 1..4096 effort per search; independent exact reference, feasible certificates, gaps and explicit unknown/infeasible states |

Optimization search expansions are deterministic work units, not equal-duration
CPU instructions. The exhaustive reference is separate from the candidate's
budget. A greedy or beam result does not establish optimality. The graph
conjecture is a fixed typed finite predicate, not open-ended theorem discovery.
The queue project records baseline/variant outcomes with disjoint discovery and
replication seed namespaces per project; these are not globally blinded datasets
or a claim of novel data structures. Exact comparisons and peak items apply to
the queue variants, while other structure kernels report trace operation counts.
Timing and memory are measured separately in CI; no general speedup claim.

## Recorded acceptance (pre-release implementation head)

[Run 46417914366](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46417914366),
head `4499dd32186a8df4b83f55856a3879d023b4d7e5`: all five jobs passed, including
285 tests on Python 3.11, 3.12 and 3.13, real Docker trusted fixtures, build and
installation, actual v1.0 migration and mixed-domain endurance. The 1,100 labeled
simple graphs through n=5 were enumerated; sampled n=16 graphs, independent
shortest-path certificates, odd-cycle reductions, exhaustive small structure
traces, held-out optimization instances and mutation checks passed.

| Offline endurance | Observed |
|---|---:|
| Completed goals | 1,000 |
| Successful tasks | 2,000 |
| Separate processes | 5 |
| Finite verified | 941 |
| Structurally checked dossiers | 59 |
| Rejected, blocked, pending verification | 0 |
| Journal events | 19,707 |

All nine new families and legacy coverage were required by the gate. Audit,
archive/restore and prefix reconciliation passed. Migration used a genuine
v1.0 checkout and preserved 40 old goals, 809 historical events, a simulated
failed provider reservation and expanded to 100 goals. Final release checks
also require explicit original dependency rows, artifact hashes and seven
legacy candidate/fingerprint signatures, plus interrupted admission/indexing
and family-budget enforcement. The final exact-head run supersedes these
pre-release figures if different; inspect PR checks and uploaded artifacts.

Queue scan-to-sorted candidate comparison counts for three seeded benchmark
traces were 790→171, 24→16 and 58→40. This measures the implemented comparison
baseline only. Each timing uses five repeats; Python heap probes are separate
from process RSS. The full machine-readable results are CI artifacts.

## Operator commands

```sh
python -m autogenesis labs list
python -m autogenesis labs describe graph_invariants
python -m autogenesis labs replay graph_invariants --parameters '{"version":1,"size":5,"seed":19,"shape":6}'
python -m autogenesis --home ./g-habitat run --no-coding --cognitive --knowledge --all-expansion-labs --cycles 500 --max-experiments 100
python -m autogenesis --home ./g-habitat audit
python -m scripts.operation_endurance --root /tmp/g-endurance --goals 1000 --rounds 5 --expansion
python -m scripts.campaign_g_benchmark --output /tmp/g-benchmark.json
```

Use repeatable `--lab FAMILY` for narrower opt-in. Omit expansion flags for
legacy defaults; existing admitted deterministic work can finish after opt-out.
Stop the engine before archive/restore; preserve an untouched v1.0 backup for
rollback. Do not open a v1.1 habitat containing new-family records with v1.0.

## Release limits

Bounded finite evidence is not universal proof, scientific novelty or validated
physical science. Provider credentials, live Gemini operation, target hardware,
long-duration deployment, multidisciplinary science and controlled synthesis of
new laboratories remain separate gates. Campaign H–L are not included.
