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
- G1: registry and typed bounds implemented; engine/CLI integration pending.
- G2: computational kernels and independent oracles implemented; tests pending CI.
- G3: four trace kernels and simple reference semantics implemented; persistent
  invention lifecycle, detailed representation metrics and counterexample export open.
- G4: bounded exact/partial DFS and enumeration implemented; additional search
  variants, infeasibility cases and persistent candidate comparisons open.
- G5: migration, endurance, crash, archive/restore and packaging not yet verified.

No scientific novelty, general proof, comparative performance, or production
readiness claim is made. Do not merge this intermediate batch as Campaign G complete.
