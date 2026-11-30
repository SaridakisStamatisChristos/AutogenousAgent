# Campaign H — v1.2 multidisciplinary computational science (candidate)

Baseline: Campaign G v1.1 at fd145badc01a49eb3652c6d7c85cafc0130cd8fd.
Source: Expansion Master Handoff, H1–H6. This is a staged implementation,
not a verified release yet.

## Requirement ledger (initial)
| ID | Hard requirement | Acceptance |
|---|---|---|
| H1 | Numerical oscillator and conservative dynamics | Analytic references, independent recurrence, refinement/error/drift, stability and bounds |
| H2 | Walk, occupancy and estimator | Exact distributions, fixed split, uncertainty, effect size, coverage, replay and multiplicity |
| H3 | Predator-prey, population and automata | Positive bounded synthetic models, limiting cases, independent reference, sensitivity |
| H4 | Allocation, market clearing, diffusion | Synthetic agents only; exact accounting, reference and sensitivity |
| H5 | Automata, grammar, edit distance, corpus information | Independent finite references and explicit encoding/tokenization |
| H6 | Registry methods, evidence, integration and assurance | All H families through existing scheduler/knowledge/audit, actual v1.1 migration, recovery, offline endurance, CI and package |

Decisions: no new runtime packages; separate science opt-in flag; existing G flag
remains unchanged. Numerical integration uses one-second synthetic unit-mass
systems, bounded rational step updates and nano-unit reports. Stochastic results
use fixed SHA-256 pseudorandom stream namespaces and simultaneous confidence
policy, not physical randomness. The optional heat equation and optional
licensed dataset ingestion are out of scope, as permitted by the handoff.
No external empirical data or physical operations.

H3 adds bounded integer-flow predator–prey and logistic population simulations
with time-step sensitivity, and elementary binary cellular automata with
one-cell perturbations. H4 adds synthetic token allocation, a bounded unit
auction, and threshold diffusion. H5 adds three finite automata, three grammar
languages, edit-distance alignment, and synthetic corpus frequencies/entropy.
These kernels are not yet registered or verified by CI.

## Falsification and repair ledger

- F-H4-1: run 46422537047, exact head df40472dd2b1ca74063a83d633f8ad3b5b05f0ca.
  All three Python matrix jobs exposed market oracle errors; migration also
  failed the successful-task gate. Root cause: the oracle optimized arbitrary
  bilateral matching, not the declared common-price market. Reproducer:
  bids [2,1], asks [1,2]; bilateral quantity 2 but uniform-price quantity 1.
  The repair independently enumerates common integer prices and feasible
  participant subsets; the exhaustive small test independently enumerates
  subsets with a nonempty common price interval. The contract, scheduler
  and success thresholds are unchanged. Reverification required.

- F-H6-2: Python 3.11 compile and migration jobs in run 46422835162 exposed a diagnostic f-string using a backslash inside its expression. Python 3.12+ permits this grammar, but the supported 3.11 runtime does not. Extract the SQL query into a separate statement; keep the migration completion assertions unchanged. Reverify all jobs.
