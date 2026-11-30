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

| 347 inherited tests preserved; 360 in v2.0 | 3 Python versions in CI | 1,000-goal finite endurance trial | 0 third-party runtime packages |
| :---: | :---: | :---: | :---: |
| Original 94 preserved | 3.11, 3.12, 3.13 | 2,000 successful tasks across 7 processes | Standard-library Python + SQLite |

These are recorded acceptance results, not live service statistics. Campaign H adds fifteen scientific families to the sixteen inherited families, with independent checks and method-specific uncertainty. [Evidence, CI logs and limitations →](docs/VERIFICATION.md)

## How it works

![Architecture: supervised research loop, optional model fleet, trusted scheduler, labs, independent verification and durable memory](docs/assets/architecture.svg)

| Capability | What the engine actually does |
| --- | --- |
| Self-directed experimentation | Selects typed questions in affine dynamics, modular permutations, prime gaps and sorting. |
| Cognitive collaboration | Optional planner and critic agree on bounded connected experiment graphs; a trusted controller validates and admits them. |
| Coding laboratory | Creates candidates for six programming challenges, runs them only in a restricted Docker container and checks separate holdouts. |
| Evidence research | Builds dossiers with citation identifiers and local source provenance; optional OpenAlex metadata lookup is explicitly enabled. |
| Knowledge accumulation | Recalls sealed finite observations, counterexamples and experiment lineage; proposes bounded follow-ups. |
| Autonomous invention | Establishes a baseline, searches for shorter comparator networks, replicates results and exports software; optional isolated source holdouts. |
| Continuous operations | Durable task recovery, quota and storage pauses, graceful signals, telemetry, local dashboard and verified restoration. |

## Current exploration scope

AUTOGENESIS v1.5 explores bounded, verification-friendly research domains. The three G expansion domains and five H scientific domains are separately opt-in.

| Domain | What it explores |
|---|---|
| Number theory | Prime gaps, modular behavior, bijections, counterexamples |
| Discrete mathematics | Modular permutations, finite conjecture testing |
| Dynamical systems | Affine recurrences, cycle structure, periodicity |
| Algorithms | Sorting behavior, exact correctness, reproducibility |
| Algorithm invention | Comparator-network search and optimization |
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

Run the complete bounded research pipeline continuously:

```bash
python3 -m autogenesis --home habitat run \
  --managed --forever --interval 60 --daily-limit 100 \
  --cognitive --knowledge --invention --no-coding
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

The first invention domain is bounded sorting-network search. A measured comparator-count reduction is relative to the implemented baseline, not a claim of novelty or global optimality. Research cannot grant itself new execution privileges, alter the trusted orchestrator, install arbitrary tools or publish/deploy automatically.

## Engineering journey

![Regression suite from 94 tests in v0.4 to 269 in v1.0](docs/assets/campaigns.svg)

| Campaign | Version | Delivered | Evidence |
| --- | --- | --- | --- |
| A | 0.5 | Core repair, transactional evidence, strict checks | [Report](docs/CAMPAIGN_A.md) · [PR #1](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/1) |
| B | 0.6 | Durable scheduling and recovery | [Report](docs/CAMPAIGN_B.md) · [PR #2](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/2) |
| C | 0.7 | Cognitive planner/critic and adaptive routing | [Report](docs/CAMPAIGN_C.md) · [PR #3](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/3) |
| D | 0.8 | Knowledge graph, hypotheses and recall | [Report](docs/CAMPAIGN_D.md) · [PR #4](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/4) |
| E | 0.9 | Bounded algorithm invention and replication | [Report](docs/CAMPAIGN_E.md) · [PR #5](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/5) |
| F | 1.0 | Managed operation, monitoring and recovery | [Report](docs/CAMPAIGN_F.md) · [PR #6](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/6) |
| G | 1.1 | Extensible typed registry and three bounded computational domains | [Report](docs/CAMPAIGN_G.md) · [PR #9](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/9) |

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
| [Master specification](docs/MASTER_SPEC.md) / [Roadmap](docs/ROADMAP.md) | Historical design vision and remaining research objectives. |
| [Engineering archive](docs/README_v100_ENGINEERING_ARCHIVE.md) | Previous detailed README retained for reference. |

## Verification and release status

v1.1 is a **bounded computational research expansion**, not production-proven infrastructure or general intelligence. Campaign G adds a separately verified mixed-domain migration/endurance gate; see its [acceptance record](docs/CAMPAIGN_G.md). The inherited v1.0 baseline remains: Hosted CI passed 269 tests on each of Python 3.11–3.13, real Docker trusted fixtures, build and clean wheel installation. The finite offline endurance and restore trials passed; the target machine, live Gemini credentials and weeks-long uptime are separate operator acceptance gates. [Detailed acceptance record](docs/VERIFICATION.md).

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
