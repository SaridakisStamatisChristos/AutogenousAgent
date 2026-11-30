# Campaign G — computational laboratory expansion (v1.1 candidate)

This campaign extends the existing v1.0 architecture without replacing the scheduler, store, provider routing, sandbox or historic evidence contracts. The release gate is successful CI for the exact candidate head. This document describes the candidate and executable acceptance commands; it does not assert that hosted evidence has already passed.

## Architecture decision

Use one immutable descriptor catalog in registry.py for bounds, domain, capability, schema, concepts, bounded summaries, trusted experiment and independent verifier hooks for new families, and deterministic sampling/follow-up. Legacy execution paths remain in their original modules, including special sandbox/dossier/invention dispatch. New capabilities are explicit opt-in, not dynamic model-selected imports. No SQL schema change: new families have a version field in their parameters, old fingerprints remain byte-identical, and new graph fingerprints use canonical edges plus vertex count (and source/weights for shortest paths). Opting out stops new admissions but drains already admitted work. The old v1.0 application must not write an expanded habitat.

| Requirement | Implementation | Acceptance gate |
|---|---|---|
| G1 | registry, labs, brains, config, cognition, engine, CLI | legacy sampling/fingerprint differential; strict bounds; model bypass and duplicate checks; pending caps |
| G2 | graph_lab | exhaustive 1,100 simple graphs n=0..5, weighted distance oracle, witness mutation, larger fixed samples |
| G3 | structure_lab | list/partition/set reference; exhaustive small traces; discovery→holdout→replication dependencies; cost mutation |
| G4 | optimization_lab | bounded greedy/beam/branch-and-bound, exact DP reference, separate exhaustive oracle; feasibility, gaps, budgets, ties, unknown/infeasible |
| G5 | knowledge, store, scheduler integration, operations, CI | old test suite, subprocess crashes, actual v1.0 snapshot upgrade, 100/1,000-goal mixed trials, wheel, Docker |

## Laboratory contracts

- graph_topology: simple undirected graphs on 0..12 labeled vertices. Pattern 0 is an edge bitmask for n<=6 and seeded random edges otherwise; patterns 1..6 generate paths, cycles, complete, bipartite, disconnected paths and grid-like graphs. Empty graph: zero components, disconnected, bipartite, chromatic 0. Exact coloring for n<=6; -1 means unknown for larger graphs. BFS versus transitive closure, independent parity and exhaustive color assignments. Finite versioned implications are not theorems. Counterexamples to the edge-threshold implication retain exactly n-1 edges, minimal under edge deletion with fixed vertex count.
- graph_shortest_paths: 1..16 vertices, nonnegative integer edge weights 0..9, source within the graph. Dijkstra versus Floyd-Warshall; null represents unreachable distance/path. Explicit simple path certificates. Canonical graph identity includes weights and source.
- data_structure_trace: four representations (heap, disjoint set, two-symbol prefix trie, closed integer interval index), 1..64 operations, keys 0..15, phase 0 discovery, phase 1 independently seeded holdout, phase 2 ordered adversarial replication. Each later phase requires the same parameters and predecessor verify-task dependency. Fixed trusted candidate; no model-generated executable or claim of algorithm novelty. Cost model specifies comparison/traversal/index operations and logical peak entries, not memory bytes or comparable timing. Semantic oracles use list/labels/set scans. Candidate instrumentation is deterministic replay, not an independent hardware-performance oracle.
- combinatorial_optimization: 0..7 items/vertices/assignments; effort 1..128 expanded search states per variant. Knapsack and independent set maximize; assignment minimizes with -1 forbidden entries. Fixed greedy, width-four beam and bounded branch-and-bound. Separate exact reference (capacity DP, assignment bitmask DP, independent-set recurrence), and independent enumeration verifies objective and certificates. Search completion is distinct from a known exact reference; budget exhaustion does not claim optimality. Gaps are nonnegative objective units or null when no feasible certificate/reference exists. Split 0 discovery and split 1 holdout use disjoint seed namespaces; no tuning on holdouts.

New admissions are capped at eight active tasks per family in addition to global limits. Estimated cost units are conservative selection weights, not wall-time guarantees. Expanded procedural selection prefers least-visited families among available candidates, and every fourth expanded cognitive round is reserved for procedural fairness. Bounded candidate exhaustion remains explicit. Legacy selection behavior is unchanged when expansion is off.

## Reproduce

    python -m autogenesis labs list
    python -m autogenesis labs describe graph_topology
    python -m autogenesis --home ./g-habitat run --no-coding --cognitive --knowledge --enable-new-labs --max-experiments 50 --cycles 200
    python -m autogenesis --home ./g-habitat audit
    python -m unittest discover -s tests -v
    python -m scripts.campaign_g_benchmark --output /tmp/campaign-g-benchmark.json
    python -m scripts.operation_endurance --root /tmp/g-100 --goals 100 --rounds 4 --expanded
    python -m scripts.operation_endurance --root /tmp/g-1000 --goals 1000 --rounds 4 --expanded

Migration: archive with the stopped v1.0 application, restore to a new habitat with v1.1, then enable new labs. Keep the old archive and never run old and new writers against one database. Quota reservations remain authoritative; reconcile restored live quotas before any credentialed use. The genuine prior-source test is scripts.campaign_g_migration and CI checks out the exact recovery SHA.

## Release boundary

This is bounded computational exploration, not general science. Live Gemini, target rootless Docker, physical operation, arbitrary lab loading, scientific novelty and generalized invention are not established by this campaign. No historical A–F tests or CI gates were removed. Hosted evidence (including timings) is emitted by the CI job, not fabricated here. Main and current-scope documentation remain subject to the merge gate.
