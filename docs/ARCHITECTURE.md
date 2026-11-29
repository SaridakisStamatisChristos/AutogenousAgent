# AUTOGENESIS v0.1 — Architecture and acceptance gates

## Mission

Can a persistent process, given *only operating boundaries*, sustain a sequence of useful self-selected computational investigations and create functional specializations based on its own accumulated workload?

Avoid claims of general intelligence, sentience, or novel mathematical discoveries.

## Functional pipeline

```text
Clock / run loop
  |  (no requested task)
  v
Intrinsic opportunity frontier [procedural candidates + optional local LLM suggestion]
  | evaluate novelty + uncertainty + value + cost
  v
Persistent self-selected hypothesis (SQLite, unique fingerprint)
  v
Typed bounded laboratory [no generated source code execution]
  v
Evidence record / verification queue
  |       
  +-- emerging skeptic verifies independently
  +-- emerging archivist writes research digest
  v
Next cycle / new opportunity from evolving evidence counts
```

## State ownership

- The process is the single writer; `Store` is the durable state authority.
- `agents` tracks active roles and parenthood.
- `goals` stores experiment identity, parameters, status and observations.
- `events` records hash-linked decisions, outcomes and lineage. A write to `goals` precedes its corresponding event, so a crash could leave a state transition without a matching log record; **not** an exactly-once transactional event-sourcing implementation.
- Reports are derived, disposable artifacts and not the source of truth.

## Autonomy test

1. From a blank directory, starting `run` with no task produces an explicit research hypothesis.
2. It executes a computational investigation, writes actual observations and records its rationale.
3. It creates a skeptic based on queue length, rather than on a hardcoded number of elapsed cycles.
4. The skeptic checks an existing result independently; acceptance is marked and attributable.
5. It creates an archivist based on verified result count and writes a digest.
6. The process can be interrupted and resumed without losing completed goals.
7. It drains pending checks and halts when its lifetime experiment cap is reached; in always-on mode, daily caps cause a sleep until the next UTC date.
8. An altered ledger record is detected by the audit method.

## Intrinsic utility heuristic

`score = (0.45 / sqrt(1 + family_visits) + 0.35 * estimated_value + 0.2 * random_exploration) / (1 + cost)`

This is **an explicit hand-designed exploration heuristic** — not learned intelligence. Future versions should replace constant values with online Bayesian or bandit estimates grounded in measured outcomes, and separate information gain from reproducible real-world utility.

## No illusory generality

Initial mathematical domains and lab tool families are selected by the software author. AUTOGENESIS may generate goals in this finite tool space but cannot invent new experimental operators in v0.1. This limitation is an engineering milestone, not concealed.

## Verification weakness

Each finite claim has a second check, but shared assumptions may still produce correlated bugs. Benchmark timings are explicitly not verified performance claims. Hash linking alone cannot prevent a privileged adversary from rewriting the entire history. Tests check intended behavior; they do not establish exhaustive correctness.
