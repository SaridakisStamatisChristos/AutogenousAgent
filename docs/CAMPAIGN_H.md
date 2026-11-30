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
