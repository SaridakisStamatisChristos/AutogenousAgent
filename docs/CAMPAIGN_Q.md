# Campaign Q — controlled laboratory evolution (v2.5)

Status: implementation candidate; actual exact-head CI and merge-tree evidence
are required for closure. No main-branch promotion, deployment or release.

| Requirement | Implementation | Evidence gate |
|---|---|---|
| Q1 typed DAG | lab_evolution_dsl.py, lab_evolution_ops.py | typed ports/units, exact local data contracts, four domains, bounded resource estimates |
| Q2 construction and falsification | lab_evolution_dsl.py, lab_evolution_verify.py | backward typed search, earlier evidence links, independent per-stage and end-to-end references, minimized witnesses, mutation/poison tests |
| Q3 operator lifecycle | lab_evolution.py, lab_evolution_worker.py, lab_evolution_cli.py | immutable proposal/review/environment-bound approval, revocation, actual isolated trusted canary, separate activation and dependent runs, quarantine/disable/retire |
| Q4 portfolio and compatibility | lab_evolution.py, store.py, engine.py | measured coverage and resource reports, explicit revision lineage, separate active registry, shared quotas, historical replay |
| Q5 acceptance | tests/test_campaign_q.py, scripts/campaign_q_acceptance.py, CI | four real multi-operator labs, actual operator CLI, crash and ownership attacks, actual P migration with K replay, archive/restore and inherited gates |

## Reviewed declarative DSL

The v1 proposal contains a domain, explicit input/output type and unit,
objective and candidate representation, synthetic local dataset requirements,
bounded size/case count, typed DAG nodes with versioned operator identifiers
and ordered inputs, sink, oracle/verifier identifiers, capability set,
termination and abstract resource allocation, and optional earlier parent
digest. The normalizer rejects unknown fields, malformed IDs, non-integer
sizes, unknown data sources, type/unit mismatch, wrong operator versions,
cycles, dangling edges, dead branches and circular oracles. Canonical
topological order makes node list reordering identity-preserving. Exact
content is hashed, not equated by speculative semantic equivalence.

The immutable registry is finite and versioned. Backward type-directed
enumeration matches the requested output type/unit to registered operator
signatures, recursively resolves inputs, shares identical sub-DAGs, and
bounds depth, alternatives and node count. Unknown identifiers remain
inert specifications with a missing review result; they cannot be executed
or approved. Registry extension is normal engineering work, not a model
permission. There is no shell, arbitrary path, endpoint, import, executable
code or credential field.

| Composition | Reviewed stages | Independent verification |
|---|---|---|
| Graph to optimization | weighted graph → adjacency masks + weights → exact independent-set search | enumerate all masks; check optimum and canonical smallest tied mask |
| Symbolic to proof | P rank → canonical typed statement → P bounded proof/counterexample search | P independent record and certificate checking |
| Algorithm to benchmark | N rank → actual typed sorting program search → held-out interpreter benchmark | N project replay and separate exact sorting reference on Q inputs |
| Simulation to statistics | modular recurrence → finite trajectory → frequencies → exact mean and variance | closed-form modular trajectory and independent rational moments |

Graph sizes 1..8, positive bounded weights; deterministic symbolic/synthesis
ranks; simulation up to 132 steps. Native reviewed producers only; the N
composition interprets the typed IR and does not compile generated source on
the host. A lab result can be independently verified while the contained P
conjecture is refuted or N search yields unknown: verification of research
work is not a theorem, novelty or candidate-correctness assertion.

Each node emits a digest, independently bound to its expected intermediate
or checked downstream evidence. Discovery and hidden actual inputs are
disjoint within each run; partitions are coordinator-owned deterministic
namespaces, not secret from someone with repository access. Q algorithm
cases use values outside the N training range and are checked against N
partitions. A review includes independent small fixtures, semantic-output
mutation even with a recomputed hash, and a bounded strictly reducing
counterexample search. A greedy graph tactic deliberately demonstrates
rejection and a corrected immutable revision, not a shortcut to approval.

Maximum eight nodes, four cases per partition, 32 historical proposals,
eight runs per approval (including canary), one in-flight Q dispatch per
habitat. Each case executes through a fixed installed Python subprocess
with isolated imports, sanitized environment, no habitat path or provider
keys, a 30-second wall timeout, 60 KiB output bound, and POSIX process
memory/CPU limits where supported. This is process isolation for trusted
reviewed operations, not a security sandbox for generated/untrusted code;
J/N generated software remains in the existing Docker path. The per-stage
work estimates are conservative reviewed allocation units, not measured
CPU instructions or wall-clock guarantees; P/N retain their own evaluator
and proof limits. Per-partition cap is 2 billion abstract work units.
Environment fingerprint binds exact registry and operator/checker source
hashes (including lifecycle and worker transport), Python implementation/version,
platform and capability set. The actual child observes its environment before
and after execution; the coordinator checks the pinned scope before dispatch,
at result collection, at commit and at activation. Drift quarantines the
run even if the mathematical observations agree. No GPU, network or external
tools are granted.

## Lifecycle and operator commands

```sh
python -m autogenesis --home ./habitat run --open-ended --laboratory-evolution --managed --no-coding --cycles 2 --interval 0
python -m autogenesis --home ./habitat lab-evolution list
python -m autogenesis --home ./habitat lab-evolution show --id ACTUAL_DIGEST
python -m autogenesis --home ./habitat lab-evolution approve --id ACTUAL_DIGEST --runs 2
python -m autogenesis --home ./habitat run --open-ended --laboratory-evolution --managed --no-coding --cycles 1 --interval 0
python -m autogenesis --home ./habitat lab-evolution activate --id ACTUAL_DIGEST
python -m autogenesis --home ./habitat run --open-ended --laboratory-evolution --managed --no-coding --cycles 1 --interval 0
python -m autogenesis --home ./habitat lab-evolution disable --id ACTUAL_DIGEST
python -m autogenesis --home ./habitat lab-evolution retire --id ACTUAL_DIGEST
python -m autogenesis --home ./habitat lab-evolution replay --id ACTUAL_DIGEST --run 1
python -m autogenesis --home ./habitat audit
```

All approval/control CLI calls require the stopped exclusive owner. Replace
ACTUAL_DIGEST with the exact catalog entry. For operator-created proposals:

```sh
python -m autogenesis lab-evolution schema --domain simulation_statistics > plan.json
python -m autogenesis --home ./habitat lab-evolution submit --source plan.json
python -m autogenesis --home ./habitat lab-evolution review --id ACTUAL_DIGEST
```

`revoke` is allowed before dispatch consumes approval; a different plan or
changed code/runtime environment cannot reuse the approval. Submit a
revision with the earlier same-domain digest in parent, review it and
approve separately. A verified canary is not an active laboratory until a
separate explicit activation. Active registry is derived from lifecycle
history, distinct from candidate catalog. Dependent runs require the exact
prior successful result sequence and remaining scope. Failed/unknown or
interrupted canary/dependent runs quarantine the plan and cancel future
admission; no automatic retry or promotion. Disable is drained-only,
retirement preserves all evidence. An exhausted active plan is disabled
before retirement. The journal atomically commits activation, and every
dispatch has a unique event sequence; interrupted work remains charged.
Recovery under the exclusive owner quarantines a pending dispatch, never
resumes old authority. No arbitrary executable plugin loading.

## Portfolio and evidence

Running Q generates inert typed proposals, optionally using exact earlier
verified/refuted P research, verified N projects or verified O modular work
as method-transfer evidence. Earlier event hashes are pinned and checked;
the source does not confer proof or execution rights. Domain selection
uses previous coverage, proposal counts, negative results and resource
allocation, and revisions have new exact digests. Catalog reports actual
worker wall time, checked cases, counterexamples, charged abstract work,
and domain-specific findings. Recommendations remain advisory; the operator
owns portfolio changes and capability settings. Q dispatches count in
shared lifetime/daily/family experiment budgets under composed_lab; old K
admissions and M/N/O/P budgets retain their semantics. Existing K commands
and historical goal/task evidence are not rewritten. Q remains opt-in.
All journal replay uses the v1 checker; future incompatible operator changes
must retain the old version or explicitly fail closed, not reinterpret proof.

Acceptance runs four actual stopped-owner CLI promotions, independent
hidden canaries, dependent research and retirement, restored replays,
negative greedy/revision cases, process-kill recovery and exclusive-owner
conflict, actual historical P checkout migration including K canary and
dependent research, and inherited J software isolation/quota gates.
No assertion of general scientific novelty, unrestricted autonomous
laboratory generation, measured superiority, or physical GPU qualification.
