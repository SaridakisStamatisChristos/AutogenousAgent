# AUTOGENESIS — Master design specification

> Historical research vision (v0.1). For implemented v1.0 components, see [current architecture](ARCHITECTURE.md), [verification](VERIFICATION.md) and [roadmap](ROADMAP.md). The original proposed goals and historical state labels below are preserved.

**Status:** v0.1 prototype implemented; subsequent capabilities described below are research goals, not existing functionality.  
**Paradigm:** Open-ended, self-directed, evidence-calibrated multi-agent computation.  
**Core premise:** Autonomy means that no human needs to pick the next question. It does **not** mean permissionless access to the host or internet.

## 1. Research hypothesis

A bounded multi-agent computational ecology can sustain nontrivial self-generated questions, experimentally test its ideas, adapt its organization based on results, and accumulate useful verified artifacts over long periods with no task-by-task human direction.

The hypothesis is falsified if, compared with equally budgeted baselines, the ecosystem fails to produce measurable new validated findings, repeatedly exploits trivial metrics, forgets results across restarts, or needs frequent human task prompts to continue.

## 2. Principles

- **Self-direction:** select questions from observations, contradictions, skill gaps, and unresolved previous experiments.
- **Open-endedness:** new questions and capabilities must be constructible rather than drawn forever from a fixed list (future stages).
- **Epistemic separation:** an agent's *claim*, a completed test, independent replication and publication status are separate objects.
- **Reversible change:** all risky modifications live in disposable branches/containers until verified and explicitly permitted.
- **Persistent causal identity:** knowledge, hypotheses, proofs, counterexamples and provenance survive restarts.
- **Measured resource use:** model tokens, CPU seconds, GPU memory, wall clock, disk, API spend and external action count form a bounded resource ledger.
- **Non-self-upgrading permissions:** agent objectives and agent-written code never modify the trusted capability broker.

## 3. Proposed logical layers

### Habitat kernel

A small, independently tested Python orchestrator controls the state database, timekeeping, access policy, per-agent quotas and lifecycle. All permission checks happen outside LLM-generated content. Future process isolation would use a low-privilege Unix user with optional rootless containers and resource quotas.

### Perception and evidence ingestion

Sources may include local read-only corpora, code repositories, experiment telemetry, technical papers, a licensed web retrieval provider, and shared verified agent reports. Each observation is stored with source, collection time, parser version and trust label. An unverified web claim cannot become a scientific conclusion solely by being repeated.

### World / belief model

Knowledge is a graph of claims, support, counterevidence and uncertainty. Unknowns have explicit states: untested, partially corroborated, refuted, verified within a bounded domain, and externally reproduced. No simulated agent's self-description is treated as evidence of actual implementation.

### Motivation subsystem

Proposed signals include Bayesian information gain, minimum-description-length compression, calibrated uncertainty reduction, task utility, validated artifact reuse, and diversity of investigated domains. Candidate projects compete through a constrained portfolio optimizer, with periodic protected exploration to prevent premature convergence. Novelty must be grounded in external evidence, not merely lexical dissimilarity.

### Agent ecology

Agents are bounded roles with declared capabilities, measured performance and distinct research strategies: explorer, theorist, implementer, skeptic, experimentalist, archivist, and critic. An agent can propose a new specialist role **as data**, and the kernel may instantiate it if the proposed capability can be expressed by approved tools. The system may clone or retire agents based on audited results, not rhetorical confidence. This ecology is not a claim of biological life or consciousness.

### Experiment marketplace

Each proposal contains a falsifiable question, an expected information gain, allowed tools, budget estimate, failure criteria, measurement protocol and stopping condition. An independent verifier attempts to reproduce results with a different method. A scheduler resists easy-task farming by penalizing repeats and weakly evidenced success claims.

### Artifact factory

Future agents may produce: software modules, unit tests, datasets, formal conjectures, counterexamples, literature syntheses and mathematical notes. Publication artifacts must contain an evidence manifest and explicit confidence. Software changes are evaluated in isolated worktrees/containers, not imported into the live kernel automatically.

### Civilization archive

An append-only checkpoint chain records agent genealogy, goals and evidence transitions. Periodic database snapshots, reproducible experiment settings, signed manifests and remote GitHub archival protect long-term results. A hash chain without a trusted external anchor is insufficient protection from privileged rewriting.

## 4. Autonomy levels

| Level | Capability | State |
| --- | --- | --- |
| A0 | Execute human-assigned sequences | Not project objective |
| A1 | Choose experiments autonomously from bounded domains | **Implemented** |
| A2 | Adapt research priorities using real outcomes, spawn/retire agent roles | Partial (spawn only) |
| A3 | Propose and instantiate new constrained experiment operators | Planned |
| A4 | Autonomous coding in isolated workspaces with independent verification | Planned |
| A5 | Open-ended agent/ecosystem evolution over months with robust external utility | Long-term experimental goal |

No level is equated with AGI, sentience or unrestricted real-world authority.

## 5. Runtime / hardware strategy

**First node:** one mini PC running the kernel and SQLite. It can do bounded CPU-only research even without an inference model. If hardware supports it, run a modest local Ollama model; model usage should be optional, measured and compared against the procedural baseline.

**Second node (future):** isolated experimental workers and heavier code benchmarks. No durable credentials in containers; deny external network by default.

**Third node (future):** independent verifier/model evaluation node for replication and adversarial testing. This is optional: adding hardware should follow demonstrated workload, not precede it.

Any external model APIs must pass a separate allowance/price verification and secret-management review. Provider quotas are not assumed to be stable. Fail closed on unavailable inference.

## 6. Causal loop (intended mature system)

```
Observe world -> Maintain unresolved unknowns -> Form candidate questions
       ^                                                  |
       |                                                  v
Assimilate independent results <- Reproduce/evaluate <- Fund bounded experiments
       |                                                  |
       v                                                  v
Retire stale assumptions -> Update agent capability graph -> Spawn/merge/retire
       |
       +--------------------------- next observation ---------------+
```

The first implementation approximates this loop with a finite curiosity heuristic and four well-specified experiment tools. It does not yet learn new tool schemas or form unbounded domain models.

## 7. Metrics for a 30-day trial

**Primary:** number of distinct independently replicated, useful findings per unit of compute and cost.

**Secondary:** hypothesis correction rate; contradiction-resolution throughput; externally reproduced artifact rate; issue-to-fix lead time; benchmark performance adjusted for variation; recovery from interrupted work; stability of resource bounds; novelty beyond hand-coded generator baselines.

**Negative controls:** random experiment selection, static human-selected task queue, and a single LLM loop with the same token budget. AUTOGENESIS must outperform a baseline on at least one externally relevant objective, or the claimed advantage is not established.

**Failure modes:** repetitive but low-value novelty; hallucinated claims; overfitting to internal benchmarks; unsupported self-assigned capability claims; resource runaway; shallow specialization; loss of provenance; prompt injection through retrieved documents; branch contamination and irreversible privilege escalation.

## 8. Objective promotion protocol

1. Idea proposed with measured prior uncertainty and clear falsification criterion.
2. Candidate accepted to bounded queue without granting new permissions.
3. Experiment produces concrete observations; record methods and environment.
4. Independent method challenges/reproduces the result.
5. Claims marked *verified within experiment scope*, *partially supported*, or *rejected*.
6. Only independently reviewed and authorized artifacts can be published outside the habitat.
7. Failed experiments enrich future priorities rather than being erased.

## 9. Fixed authority boundary

AUTOGENESIS may autonomously set **research objectives** and work on them within its computational habitat. It must not autonomously widen its privilege set, purchase services, send unsupervised emails, publish misleading science, access personal accounts, merge to protected branches, or deploy agent-generated code to a live system. Those are external authorization boundaries, not limits on what questions it may investigate.

## 10. Next engineering milestone

Implement evidence-conditioned curiosity rather than family-visit novelty alone, with a world-model table for hypotheses, counterexamples, reusable subquestions and predicted outcomes. Measure against uniform-random experiment choice. Only then add a container-isolated software research worker.
