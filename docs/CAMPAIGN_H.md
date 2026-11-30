# Campaign H — v1.2 multidisciplinary computational science

Baseline: v1.1 main fd145badc01a49eb3652c6d7c85cafc0130cd8fd. [PR #11](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/11). Scope: H1–H6, fifteen new families, no external runtime dependencies.

## Implemented contracts

| Stage | Laboratory families | Verification and limitations |
| --- | --- | --- |
| H1 Numerical physics | harmonic_oscillator, conservative_fall | Rational Euler/velocity Verlet updates; independent affine matrix recurrence and high-precision analytic references; refinement, error, invariant drift. Bounded idealized systems, not experiments. |
| H2 Probability and statistics | random_walk, occupancy, sampling_estimator | Exact finite distributions, independently computed DP, fixed domain-separated SHA-256 discovery/holdout streams, effect estimates and conservative Hoeffding/Bonferroni intervals. Nominal simultaneous 95% confidence for two primary estimates under IID assumptions, not a campaign-wide guarantee. Exact binomial coverage and descriptive replicate coverage are distinguished. |
| H3 Ecology | predator_prey, population_growth, cellular_automaton | Bounded integer flow models, independent finite references, conservation/capacity checks, refinement or perturbation. Synthetic models, not biological predictions. |
| H4 Economics | resource_allocation, market_clearing, network_diffusion | Exact accounting, maximal feasible common-price quantity then surplus, independent small matching oracle and deterministic threshold diffusion. No real-person data or financial action. |
| H5 Language/information | finite_automata, grammar_acceptance, edit_distance, corpus_information | Finite-state and grammar references, independent shortest-path edit distance, explicit UTF-8/ASCII subset and tokenization, high-precision entropy. Synthetic corpora only. |
| H6 Integration | all fifteen families | Shared registry, bounded scheduler, typed method/uncertainty metadata, independent verification, domain-aware recall and admission, ledger audit, archive/restore, CLI, wheel and CI. |

Optional heat equation and licensed corpus ingestion are deferred, as allowed by the handoff. No lab grants external actions or arbitrary code execution. Legacy G flag semantics, sixteen original registry identities, quotas, sandbox and historical evidence shapes remain unchanged. The G test's fixed registry-size assertion now explicitly checks the exact original portfolio rather than forbidding growth of the registry. H families are separately opt-in. With science enabled, least-admitted eligible families constrain the first step; recall reserves domain coverage. This is not a fairness guarantee under unavailable capabilities, invalid proposals or exhausted budgets.

## Evidence semantics

The registry distinguishes exact_finite, numerical_approximation, stochastic_estimate, simulation and structural_source_check. Existing verified and evidence_checked statuses retain their integrity meanings. New scientific records also preserve method and uncertainty metadata; a verified simulation does not establish empirical truth. Historical evidence is not rewritten.

## Verification and release gates

Pre-release implementation head e07e6f090e12675c5d2653d3132eec103a6c48a1, [run 46423021115](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46423021115): six jobs succeeded. 307 tests on each supported Python version; real Docker fixture; inherited G migration/endurance and new H migration/benchmark/endurance.

H offline mixed-domain endurance: 1,000 goals, 2,000 successful scheduled tasks, five processes and four restarts, 19,694 events; 969 computationally verified, 31 structural dossiers, no rejected, blocked or pending goals. Every H family received 30–32 goals. 467 new-science goals: 94 numerical approximations, 95 stochastic estimates, 188 simulations and 90 exact finite results. Code execution was intentionally excluded from this offline workload and tested separately in Docker. Snapshot restoration verified. No live provider configured.

Actual v1.1 migration: 80 to 180 goals; preserved 160 old tasks, 117 dependencies, 1,604 events, four agents, 80 knowledge records, 1,562 terms, six hypotheses, 29 assessments, two simulated historical inference reservations, ten original artifacts and sixteen family signatures. Restored copy verified. Historic prefix hash is recorded in migration.json. Fifteen science kernels benchmarked with five repeats plus separate tracemalloc heap probes; no speedup claim. CI artifacts contain machine-readable evidence. Release metadata changes require a new exact-head CI run and merge gate.

## Repair ledger

- F-H4-1: [run 46422537047](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46422537047) exposed a market oracle mismatch. With bids [2,1] and asks [1,2], bilateral matching permits two trades but a common price permits only one. Independent uniform-price enumeration and exhaustive participant-subset tests repaired the mismatch without relaxing the acceptance gate.
- F-H6-2: [run 46422835162](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46422835162) exposed a Python 3.11 diagnostic f-string grammar incompatibility. Extracted the SQL statement; assertions unchanged. Reverification passed on all supported versions.

## Operator commands

From a clean source checkout, use a separate writable habitat:
```bash
python -m autogenesis labs list
python -m autogenesis labs describe harmonic_oscillator
python -m autogenesis labs replay harmonic_oscillator --parameters '{"version":1,"position":1,"velocity":0,"coefficient":2,"steps":8}'
python -m autogenesis --home habitat run --no-coding --cognitive --knowledge --all-expansion-labs --all-science-labs --max-experiments 100 --cycles 500
python -m autogenesis --home habitat audit
```
For upgrades stop the v1.1 owner, archive, check and restore to a new habitat; audit before running. Keep the original snapshot and quota reconciliation. Do not mix writer versions. Live Gemini, target-host operational verification, long-term uptime and empirical scientific validation remain separate gates.
