<div align="center">

<img src="docs/assets/banner.svg" alt="AUTOGENESIS — autonomous research and invention engine" width="100%" />

[![Version](https://img.shields.io/badge/version-2.0.0-2563eb)](docs/CAMPAIGN_L.md)
[![CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-16a34a)](LICENSE)
[![Runtime dependencies](https://img.shields.io/badge/runtime_dependencies-0-0f766e)](pyproject.toml)

**A self-directed, evidence-grounded research and invention engine for a single dedicated computer.**

[Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md) · [Operator handbook](docs/OPERATIONS.md) · [Verification](docs/VERIFICATION.md) · [Roadmap](docs/ROADMAP.md)

</div>

AUTOGENESIS selects its own bounded research questions, executes connected experiments, checks results independently, retains knowledge across restarts, and searches for improved algorithms. Gemini or a local Ollama model can contribute structured ideas, but the trusted Python controller owns admission, budgets, execution and verification. No task prompt or cloud API is needed for offline research.

## At a glance

| 360 regression tests | 34 laboratory families | 11/11 CI jobs | 12/12 campaigns |
| :---: | :---: | :---: | :---: |
| Python 3.11–3.13 | 31 in offline example | Real Docker + wheel builds | A–L complete |

![v2.0 unified research trial and paired policy comparison](docs/assets/v2-results.svg)

**Released implementation:** v2.0.0, merged 30 November 2026. All 1,000 offline research goals and 2,000 tasks completed in the final hosted trial, with 69 completed cross-domain projects and 16 replicated algorithm improvements. These are finite, bounded computational outcomes, not live service statistics or novelty claims. Zero third-party runtime packages; no cloud calls required.

[PR #15](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/15) · [Exact-head CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464173326) · [Post-merge CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940) · [Endurance & policy data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399094841) · [Migration data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399573540)

## How it works

![Architecture: supervised research loop, optional model fleet, trusted scheduler, labs, independent verification and durable memory](docs/assets/architecture.svg)

| Capability | What the engine actually does |
| --- | --- |
| Self-directed experimentation | Selects bounded questions across mathematics, graphs, algorithms, numerical physics, statistics, ecology, economics and language. |
| Cognitive collaboration | Optional planner and critic agree on bounded connected experiment graphs; a trusted controller validates and admits them. |
| Coding laboratory | Creates candidates for six programming challenges, runs them only in a restricted Docker container and checks separate holdouts. |
| Evidence research | Builds dossiers with citation identifiers and local source provenance; optional OpenAlex metadata lookup is explicitly enabled. |
| Knowledge accumulation | Recalls sealed finite observations, counterexamples and experiment lineage; proposes bounded follow-ups. |
| Autonomous invention | Searches comparator networks, graph algorithms, range indexes and knapsack strategies; fits typed symbolic identities; optionally verifies and exports Docker-tested software. |
| Cross-domain director | Uses verified source-dependent adapters, typed hypotheses, contradictions, local corpus evidence and follow-up opportunities. |
| Controlled laboratory synthesis | Proposes inert typed graph compositions; independent preflight, digest-bound approval, canary and explicit activation. |
| Unified portfolios | Operator-owned family weights and caps, admission pause/resume, resource measurements and advisory status. |
| Continuous operations | Durable task recovery, quota and storage pauses, graceful signals, telemetry, local dashboard and verified restoration. |

## Current exploration scope

AUTOGENESIS v2.0 explores bounded, verification-friendly research domains. The 34 registered families include 31 offline example families, with model, network and Docker capabilities separately controlled.

| Domain | What it explores |
|---|---|
| Number theory | Prime gaps, modular behavior, bijections, counterexamples |
| Discrete mathematics | Modular permutations, finite conjecture testing |
| Dynamical systems | Affine recurrences, cycle structure, periodicity |
| Algorithms | Sorting behavior, exact correctness, reproducibility |
| Algorithm invention | Comparator networks; graph shortest paths, range-index strategies and bounded knapsack search with independent holdout and replication |
| Symbolic mathematics | Typed exact integer/rational expressions, recurrence conjectures and finite counterexamples |
| Cross-domain synthesis | Verified graph-to-knapsack and automaton-to-sampling adapters; typed evidence packets |
| Laboratory synthesis | Reachable vertex-pair and finite diameter graph compositions, subject to explicit approval |
| Graph theory | Connectivity, bipartiteness, coloring (exact through 8 vertices), graph invariants, weighted and unweighted shortest-path witnesses |
| Data structures | Heap/priority queue, disjoint sets, trie prefix queries, interval queries, independently checked traces and queue representation comparison |
| Optimization | Bounded knapsack, constrained assignment, subset search, greedy/beam/branch-and-bound variants and exact reference gaps |
| Software engineering | Code generation, sandboxed execution, independent checking |
| Research synthesis | Evidence-based dossiers and source-grounded summaries |
| Numerical physics | Harmonic oscillators and conservative fall; integrator convergence, error and drift |
| Probability and statistics | Random walks, occupancy, sampling estimators; exact distributions and fixed-split uncertainty |
| Ecology | Synthetic predator–prey, population growth and cellular automata |
| Economics | Synthetic allocation, uniform-price market clearing and network diffusion |
| Linguistics and information | Finite automata, grammar acceptance, edit distance, corpus information |
| Knowledge accumulation | Hypothesis support, contradiction, recall, follow-up work |

## Quick start

**Requirements:** Python 3.11 or newer, Git (for a source checkout), writable habitat directory. Linux is the deployment target. Docker and Gemini are optional; the example below uses neither.

```bash
git clone https://github.com/SaridakisStamatisChristos/AutogenousAgent.git
cd AutogenousAgent
python3 -m unittest discover -s tests -q
python3 -m autogenesis --home habitat run --managed --cognitive --knowledge --invention --no-coding --cycles 50 --interval 0 --max-experiments 20
python3 -m autogenesis --home habitat audit
```

### Recommended v2.0 offline portfolio

```bash
python3 -m autogenesis portfolio schema > portfolio.json
python3 -m autogenesis portfolio validate --file portfolio.json
python3 -m autogenesis --home research-v2 run --profile portfolio.json --managed --no-coding --max-experiments 100 --cycles 2000 --interval 0
python3 -m autogenesis --home research-v2 audit
python3 -m autogenesis --home research-v2 portfolio status
```

The example selects 31 registered families, including independently gated compositions. A new composition will remain inert until approved and activated; eligible ordinary research can continue without approval. Use a fresh habitat for this finite smoke test.

Run the unified portfolio continuously:

```bash
python3 -m autogenesis --home research-v2 run \
  --profile portfolio.json --managed --forever --interval 60 \
  --daily-limit 100 --no-coding
```

`--forever` removes the implicit lifetime limit, **not** daily, provider, queue or storage constraints. Use `Ctrl+C` for a cooperative stop between cycles. An explicit `--max-experiments` is a lifetime goal cap for the habitat, not an additional allowance for every launch.

### Enable the new computational laboratories

```bash
python3 -m autogenesis labs list
python3 -m autogenesis labs describe graph_invariants
python3 -m autogenesis --home habitat run --no-coding --cognitive --knowledge --all-expansion-labs --max-experiments 100 --cycles 500
```

Use repeatable `--lab FAMILY` for a smaller portfolio. Omit these flags to retain the legacy default. Already admitted tasks remain recoverable after opt-out. [Campaign G contracts and evidence](docs/CAMPAIGN_G.md).

### Monitor the research habitat

In another terminal, from the same checkout and with the same home:

```bash
python3 -m autogenesis --home habitat health
python3 -m autogenesis --home habitat dashboard --serve --port 8765
```

Open <http://127.0.0.1:8765/> on the host. The dashboard reads advisory telemetry only and cannot execute commands. Use an authenticated SSH tunnel for remote viewing; never expose this unauthenticated dashboard to a network. Stop the engine before commands that open the evidence database, including `audit`, `queue`, `status`, and invention inspection/export. [Operations handbook →](docs/OPERATIONS.md) · [Actual dashboard screenshot](docs/assets/dashboard.jpg)

### Optional Gemini fleet

Copy `config/models.example.json` to `config/models.user.json`. Review actual model IDs, availability, per-model and project limits, confirm the project is unbilled and free-tier eligible, and set `free_tier_confirmed` only after that confirmation. Supply `GEMINI_API_KEY` through a private environment or service file, never Git. Preview the local routing plan:

```bash
python3 -m autogenesis --home habitat model-plan --gemini-config config/models.user.json --task coding
```

Add `--gemini-config config/models.user.json` to the managed run above. The existing durable quota ledger accounts for failed and uncertain calls too; local counts are not Google billing meters. Do not share one project across independent habitats without a central quota coordinator. [Fleet configuration →](docs/GEMINI_FLEET.md) · [Live-provider acceptance gate →](docs/CAMPAIGN_C.md)

### Optional coding laboratory

Review a trusted image and rootless Docker on an isolated Linux host. The default image is `python:3.11-alpine`; it must already be present (the engine never pulls it). After configuring Docker and confirming its isolation:

```bash
python3 -m autogenesis --home habitat lab-check
```

Only then remove `--no-coding` from the reviewed run. Generated source is never executed on the host. An unavailable sandbox blocks execution rather than disabling isolation. [Coding lab →](docs/CODING_LAB.md) · [Threat model →](docs/THREAT_MODEL.md)

## Evidence, not just output

| Outcome | Interpretation |
| --- | --- |
| `verified` | Method-specific computational check or independent coding tests passed; not a universal proof or empirical validation. |
| `evidence_checked` | Dossier citations, local snapshots and artifact digest passed structural checks; not scientific fact-checking. |
| `needs_verification` | Work awaits independent verification. |
| `blocked` | Required capability or evidence unavailable. |
| `rejected` | Verification failed, proposal invalid, or recovery could not safely resume. |

The original invention domain was bounded sorting-network search; v2.0 also includes the J algorithm, symbolic and software invention contracts. A measured comparator-count reduction is relative to the implemented baseline, not a claim of novelty or global optimality. Research cannot grant itself new execution privileges, alter the trusted orchestrator, install arbitrary tools or publish/deploy automatically.

## Engineering journey

![Regression suite from 94 tests in v0.4 to 360 in v2.0](docs/assets/campaigns.svg)

| Campaign | Version | Delivered | Evidence |
| --- | --- | --- | --- |
| A | 0.5 | Core repair, transactional evidence, strict checks | [Report](docs/CAMPAIGN_A.md) · [PR #1](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/1) |
| B | 0.6 | Durable scheduling and recovery | [Report](docs/CAMPAIGN_B.md) · [PR #2](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/2) |
| C | 0.7 | Cognitive planner/critic and adaptive routing | [Report](docs/CAMPAIGN_C.md) · [PR #3](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/3) |
| D | 0.8 | Knowledge graph, hypotheses and recall | [Report](docs/CAMPAIGN_D.md) · [PR #4](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/4) |
| E | 0.9 | Bounded algorithm invention and replication | [Report](docs/CAMPAIGN_E.md) · [PR #5](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/5) |
| F | 1.0 | Managed operation, monitoring and recovery | [Report](docs/CAMPAIGN_F.md) · [PR #6](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/6) |
| G | 1.1 | Extensible typed registry and three bounded computational domains | [Report](docs/CAMPAIGN_G.md) · [PR #9](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/9) |
| H | 1.2 | Multidisciplinary science, uncertainty and independent checks | [Report](docs/CAMPAIGN_H.md) · [PR #11](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/11) |
| I | 1.3 | Cross-domain director, typed hypotheses and evidence graph | [Report](docs/CAMPAIGN_I.md) · [PR #12](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/12) |
| J | 1.4 | Generalized algorithm, symbolic and software invention | [Report](docs/CAMPAIGN_J.md) · [PR #13](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/13) |
| K | 1.5 | Controlled laboratory synthesis and approval lifecycle | [Report](docs/CAMPAIGN_K.md) · [PR #14](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/14) |
| L | 2.0 | Unified portfolios, resource assurance, migration and rollback | [Report](docs/CAMPAIGN_L.md) · [PR #15](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/15) |

## Documentation map

| Guide | Purpose |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Runtime components, trust boundaries, data flow and state machine. |
| [Operations handbook](docs/OPERATIONS.md) | Daily use, CLI reference, service monitoring, backups and troubleshooting. |
| [Deployment](docs/DEPLOYMENT.md) | Linux mini-PC and systemd configuration, upgrades and rollback. |
| [Gemini fleet](docs/GEMINI_FLEET.md) | Model profiles, routing, provider budgets and accounting. |
| [Coding](docs/CODING_LAB.md) / [Research](docs/RESEARCH_LAB.md) | Laboratory contracts and evidence limits. |
| [Knowledge](docs/CAMPAIGN_D.md) / [Invention](docs/CAMPAIGN_E.md) | Hypotheses, recall, research projects and approval gates. |
| [Verification](docs/VERIFICATION.md) / [Threat model](docs/THREAT_MODEL.md) | Reproducible checks, observed results and known risks. |
| [Master specification](docs/MASTER_SPEC.md) / [Roadmap](docs/ROADMAP.md) | Historical design vision, completed A–L roadmap and separate future objectives. |
| [Engineering archive](docs/README_v100_ENGINEERING_ARCHIVE.md) | Previous detailed README retained for reference. |

## Verification and release status

v2.0 is a **verified bounded research engine**, not general intelligence or a production-uptime guarantee. The final tested and merged trees match. All 11 hosted jobs passed, including 360 distinct regression tests on each of Python 3.11–3.13, real Docker integration, installed wheels, all inherited gates, six direct historical upgrades and rollback tests, and unified 1,000-goal endurance. Live Gemini, target-host Docker/systemd and multi-week uptime remain separate operational acceptance gates. [Detailed acceptance record](docs/VERIFICATION.md).

Source is released under the [MIT license](LICENSE). Keep `habitat/`, model keys, user configuration, snapshots and generated sensitive research outside Git.

## Campaign H — multidisciplinary science (v1.2)

[Implementation and evidence](docs/CAMPAIGN_H.md) · [PR #11](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/11).

Enable both optional portfolios with `--all-expansion-labs --all-science-labs`, or select individual families with repeated `--lab FAMILY`. The G flag retains its original nine-family meaning. Neither portfolio is enabled by default. Inspect `python -m autogenesis labs list` and `python -m autogenesis labs describe harmonic_oscillator` before selection. Scientific records distinguish exact finite computations, numerical approximations, stochastic estimates, simulations and structural source checks; none asserts empirical validation of physical or social systems.

## Campaign I — cross-domain research director (v1.3)

[Implementation and evidence](docs/CAMPAIGN_I.md) · [PR #12](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/12).

Enable `--research-director` together with `--cognitive --knowledge --all-expansion-labs --all-science-labs` to run a cumulative program. The director proposes typed hypotheses, records counterexamples and revisions, schedules verified-source-dependent cross-domain projects, and allocates exploration, exploitation, independent-seed replication and negative-result follow-up. It does not merge unrelated concepts or treat analogy as implication. `--director-policy fair_v1` selects the fixed fairness baseline. The director is opt-in. The local corpus is operator-supplied only; citation checks are structural, not scientific fact-checking.

## Campaign J — generalized invention (v1.4)

[Implementation and evidence](docs/CAMPAIGN_J.md) · [PR #13](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/13).

Enable `--generalized-invention --cognitive --knowledge` for bounded autonomous invention. The existing G/H portfolios and I director remain separately opt-in. Graph shortest paths, range-index strategies and bounded knapsack use discovery-only selection and independent holdout/replication; symbolic research fits exact typed expressions from discovery values and checks separate finite domains. With ready Docker, the engine also admits isolated software library projects and verifies replicated source. Use `general-invention catalog`, `show`, `export`, `reuse` and `replay-artifact` to inspect and reuse sealed local artifacts. No source is auto-deployed or executed on the host. Finite survival is not proof; operation counts and microbenchmarks do not establish SOTA or novelty.

## Campaign K — controlled laboratory synthesis (v1.5)

[Implementation and evidence](docs/CAMPAIGN_K.md) · [PR #14](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/14).

Enable `--lab-synthesis --cognitive --knowledge` for inert declarative proposals. The system proposes bounded graph compositions, validates typed units and operator identities, and runs an independent preflight; it cannot approve or activate a laboratory. Use the stopped-owner `lab-synthesis` CLI to inspect, export, approve a digest and run budget, activate only after an independently checked canary, disable or retire, and replay historical runs. Unknown operators remain inert development specifications. `--lab-synthesis-model` is optional and uses the existing quota router; the default is procedural. No unrestricted code installation, shell execution from model text or automatic privilege expansion.

## v2.0 — Unified research orchestration

Campaign L connects the existing research, invention and approved-composition workflows through an operator-owned portfolio. Start offline with the versioned profile:

```bash
python -m autogenesis portfolio schema > portfolio.json
python -m autogenesis portfolio validate --file portfolio.json
python -m autogenesis --home habitat run --profile portfolio.json --managed --no-coding --max-experiments 100 --cycles 2000 --interval 0
python -m autogenesis --home habitat portfolio status
```

Profiles configure family eligibility, relative weights and lifetime per-family caps without changing authority or provider quotas. Composition runs still need explicit approvals. See the [v2.0 release record](docs/CAMPAIGN_L.md) for measured results, migration, rollback and limitations.

## Experimental open-ended research (Campaign M)

The experimental v2.1 branch adds an opt-in persistent frontier without replacing the verified v2.0 scheduler. See [Campaign M](docs/CAMPAIGN_M.md) for the narrow initial search contracts, operational commands and acceptance conditions. This branch is not a main release.

## Experimental typed program synthesis (Campaign N)

The v2.2 experimental branch adds a versioned pure program IR, size-first grammar search, typed mutation/crossover, discovery-only learned priorities, disjoint independent validation and content-addressed Python/C++ source artifacts qualified only through explicit isolated execution. See [Campaign N](docs/CAMPAIGN_N.md) for scope, operator commands, acceptance and limits. M and v2.0 remain the verified predecessor contracts; no main release is implied.

## Experimental hardware-adaptive execution (Campaign O)

v2.3 adds a local machine/capability profile, deterministic CPU/CUDA policy, exact reviewed modular predicate workloads, resource-adaptive CPU worker fan-out, pinned isolated C++/optional CUDA, and durable backend evidence. CPU is the default and no CUDA device or toolchain is required. CUDA requires explicit device and image authorization plus actual isolated computation; physical qualification remains **UNVERIFIED** without real device evidence. See [Campaign O](docs/CAMPAIGN_O.md) for commands, boundaries, and measured acceptance.

## Experimental open-ended mathematics (Campaign P)

v2.4 adds typed quantified conjectures, exact counterexample search, polynomial/induction/finite certificates and checked earlier-lemma reuse. Enable with `--open-ended --mathematical-discovery`; inspect results with `math records`, export a self-contained certificate using `math certificate --node ID`, and independently check it using `math check --source FILE`. Finite survival is never proof. See [Campaign P](docs/CAMPAIGN_P.md) for precise supported domains, proof rules, budgets and acceptance evidence.

## Experimental laboratory evolution (Campaign Q)

v2.5 introduces a typed declarative DAG search over reviewed operators, four new composition families, independent fixture and hidden checks, exact digest/environment/run-scoped approvals, explicit canary activation, immutable revisions and replayable retired research. The running engine can propose and review but never approve its own laboratory. Existing K commands are unchanged. See [Campaign Q](docs/CAMPAIGN_Q.md) for the contract and operator workflow.

## Experimental literature and novelty assessment (Campaign R)

v2.6 adds a bounded, versioned licensed corpus with DOI/OpenAlex aliases, retractions, exact line citations, separate operator annotations, auditable local retrieval, checked N–Q evidence-linked research opportunities and explicit operator novelty assessments. It remains offline by default; optional bibliographic lookup is explicitly invoked and shares the existing provider quota. The engine cannot assert scientific novelty from search misses. See [Campaign R](docs/CAMPAIGN_R.md) for precise contracts and acceptance scope.

### Experimental Campaign S

The opt-in v2.7 candidate adds bounded local and certificate-pinned remote workers while preserving the authoritative coordinator. See [Campaign S](docs/CAMPAIGN_S.md) and [distributed operations](docs/DISTRIBUTED_OPERATIONS.md). The released v2.0 baseline above is unchanged; physical multi-host and CUDA qualification remain separate evidence requirements.

### Experimental v3.0 integrated research candidate (Campaign T)

Campaign T integrates reviewed M–S capabilities behind explicit opt-in profiles. Existing v2 commands and the main-branch release remain unchanged. See [Campaign T acceptance contract](docs/CAMPAIGN_T.md) for precise evidence boundaries and operator procedures.

```bash
python -m autogenesis --home ./research inspect
python -m autogenesis --home ./research run --research-profile cpu-offline --managed --cycles 100 --daily-limit 1000
python -m autogenesis --home ./research transfers
python -m autogenesis --home ./research audit
```

All proposed laboratories still require explicit stopped-owner approval and activation after a checked canary. Neither hardware detection nor an evidence transfer grants permission to use a GPU, network, remote host or generated code outside the existing isolation boundary.
