# Campaign I — v1.3 research director (candidate)
Baseline: v1.2 main 08ceabf799a72bd9a5759a5e0d44e60ad87d5d93.
## Contract ledger
| ID | Hard acceptance | Implementation |
|---|---|---|
| I1 | Typed versioned candidates, scope, units, immutable revisions, supports/counterexample/unknown, source replay; retain legacy six | director_types, director ledger |
| I2 | Namespaced concepts, typed provenance, bounded retrieval, stale and forged source detection | director ledger and graph |
| I3 | Two actual cross-domain projects with trusted data adapters and scheduler dependencies | director engine integration |
| I4 | Fair/adaptive policy, allocation modes, failure evidence, fixed-work heldout comparison | opportunity, director, benchmark |
| I5 | Explicit licensed local corpus, immutable IDs, content hash and locators, evidence packets | director_corpus, director |
| I6 | Replay, mutation, interruption, migration, restoration, CI | tests and scripts |

Assumptions: single-owner SQLite, opt-in director, no added runtime packages.
No model-provided imports, code, network targets or corpus paths. Operator
supplies licensed local sources explicitly. Cross-domain adapters are bounded
synthetic transformations, not logical implication or empirical validation.
The first two registered DAGs have depth 2 and fanout 1; downstream admission
is delayed until predecessor verification, and costs are charged separately.
