# Campaign G — expansion work in progress

Baseline: v1.0.0, main 1a58579d6bc2389fdf697edd4e072e4819c70291.
This branch is not a v1.1 release. All previous acceptance gates remain in force.

## First implementation batch
Trusted immutable registry, versioned integer parameter bounds, graph
invariants and weighted paths, four structure traces and three bounded integer
optimization families. New graph inputs use canonical undirected simple edges
generated from size, seed and shape. A graph with more than eight vertices does
not claim exact chromatic number. Weighted unreachable distances are null.
Optimization effort counts DFS nodes; unfinished search is explicitly unknown.
The verifier independently enumerates the bounded optimum and checks feasibility.
Trace operation counts are semantic operation counts, not measured speedup.

## Requirement ledger
- G1: registry and typed bounds implemented; engine/CLI opt-in, cognitive selection, independent verification and knowledge projection wired; hosted evidence pending.
- G2: computational kernels and independent oracles implemented; tests pending CI.
- G3: four trace kernels and simple reference semantics implemented; persistent
  invention lifecycle, detailed representation metrics and counterexample export open.
- G4: bounded exact/partial DFS and enumeration implemented; additional search
  variants, infeasibility cases and persistent candidate comparisons open.
- G5: migration, endurance, crash, archive/restore and packaging not yet verified.

No scientific novelty, general proof, comparative performance, or production
readiness claim is made. Do not merge this intermediate batch as Campaign G complete.

## Operator interface (candidate; hosted CI pending)

```sh
python -m autogenesis labs list
python -m autogenesis labs describe graph_invariants
python -m autogenesis --home ./g-habitat run --no-coding --cognitive --knowledge --all-expansion-labs --cycles 200
```

Use repeatable `--lab FAMILY` for narrower opt-in. Omitting these flags retains
legacy admission behavior; already-admitted deterministic tasks can finish even
when their family is no longer enabled. New records include version=1 in their
parameter fingerprints. Legacy parameters and historical fingerprints are not
rewritten. Equal-count selection is used only for expanded portfolios.

Hosted gates added: 100-goal mixed-domain coverage in the existing Python
matrix; a separate 1,000-goal/five-process run with prefix, audit, snapshot and
restore checks; a real v1.0 worktree migration. These are acceptance mechanisms,
not observed results until CI completes. Telemetry includes selected families and
bounded counts. The version remains 1.0.0 pending completion of all G gates.

Second adversarial pass adds shortest-path certificates, odd-cycle reductions
and typed finite assessments for the deliberately falsifiable connected-implies-
bipartite predicate; priority-queue baseline and sorted variant comparisons on
disjoint discovery/replication seed namespaces; greedy, beam and branch-and-bound
search variants under explicit expansion caps; quota-reservation migration fixture;
model plan per-family admission enforcement. All candidate comparison outcomes
are preserved in the sealed goal records, including losses. No novelty or speed
claim is inferred. Hosted re-verification required on this revision.

Third pass: explicit forbidden-edge assignment constraints, all-tie fixtures,
unknown vs proved infeasible outcomes, independent reference gaps, weighted edge
validation, a global abstract pending-cost cap, bounded JSON replay export and
real new-lab subprocess interruption. Added five-repeat timing and separate
Python heap measurements in hosted CI. Search expansions are comparable work
units, not constant-cost CPU instructions. The greedy and beam strategies never
claim optimality; exact instance optima come from independent finite enumeration.
