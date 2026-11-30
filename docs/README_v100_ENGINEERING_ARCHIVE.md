# AUTOGENESIS v1.0.0 — Autonomous coding and evidence research

> Historical engineering README retained for reference. See the [current README](../README.md) and [operator handbook](OPERATIONS.md) for authoritative v1.0 instructions. The chronological sections below retain their original wording.

AUTOGENESIS is a **runnable, self-directed but bounded** agent ecosystem. It generates its own research questions, selects a Gemini model from your configurable fleet, executes authorized experiments, retains an evidence ledger, and creates specialist agents. v0.4 adds two operational laboratory types to the four existing numerical labs:

- **Autonomous coding**: chooses one of six self-generated programming challenges, asks a model to author a candidate implementation, stores the source with a SHA-256 provenance record, executes its tests **only inside a hardened, network-disabled Docker container**, and independently verifies another hidden test batch. With no model, it can use a clearly identified seed implementation. With no sandbox, it cannot run untrusted code and will not label it verified.
- **Deep research**: creates evidence catalogues from existing, independently verified computational experiments; optionally performs limited read-only OpenAlex searches for bibliographic records and indexed abstracts; requests a model-generated synthesis; validates citation identifiers, stores the dossier, and checks local source snapshots and hashes. The final status is **`evidence_checked`**, *not* scientific fact-checked.

Both labs use the existing Gemini routing and per-model quotas. This is not unrestricted AGI or unrestricted software evolution: research topic families and coding challenges are deliberately bounded, and there is **no automatic modification of the trusted orchestrator** or unattended publishing/deployment.

## v1.0 continuous operation

Run the complete bounded research pipeline offline on a dedicated Linux machine:

```bash
python -m autogenesis --home habitat run --managed --forever --interval 60 --daily-limit 100 --cognitive --knowledge --invention --no-coding
```

In another terminal, inspect `python -m autogenesis --home habitat health` or start the read-only local dashboard with `python -m autogenesis --home habitat dashboard --serve --port 8765` and open `http://127.0.0.1:8765/`. The heartbeat reports advisory phase, goals, tasks, quotas and resource metrics. The managed supervisor pauses at daily limits, preserves durable evidence, and stops between cycles on SIGINT/SIGTERM. Add the reviewed Gemini config for cloud inference; the free-tier/account and target Docker checks are operator-owned. `--forever` does not bypass quotas or storage limits. The sample systemd units are in `deploy/`. See [Campaign F](CAMPAIGN_F.md) and [deployment](DEPLOYMENT.md) for archive, restore, verification, limitations and service setup.

## What is included

- Python 3.11+; standard library only; no cloud service required to run the four original labs and offline research.
- Nine editable Gemini/Gemma model profiles under `config/models.example.json`, each with individual RPM, input TPM, RPD, quality and model output ceiling.
- Quota-aware `GeminiFleetRouter.complete()` for `coding` and `deep_research`, retaining the existing ideation router. Complex task ceilings remain 32,768 (coding) and 65,536 (research); **actual short-task requests default to 6,144 and 8,192 tokens** respectively, capped again by each model's ceiling and safety budgets.
- Persistent SQLite goals, roles, experiments, per-model usage, optional external reference-lookup quotas, hash-linked events, test and dossier artifacts.
- Optional Ollama reasoning; on missing/unavailable AI, deterministic code seeds and a clearly labeled research inventory allow bounded offline operation.

## v0.6 durable execution kernel

Every newly admitted goal has a persistent execution task and an independent verification task. Verification depends on successful execution; optional cross-goal dependencies require successful verification of older goals. The single habitat owner dispatches eligible tasks, not blocked ones. Interrupted tasks recover with bounded attempts and persisted backoff. Sealed coding source checkpoints prevent unnecessary regeneration; incomplete unsealed artifacts are retained and rejected rather than overwritten. New work is limited by the existing daily/lifetime quotas and `--max-pending-tasks` (default 64); `--task-max-attempts` defaults to 3. See [Campaign B](CAMPAIGN_B.md) for precise contracts and migration/rollback.

Inspect active tasks with `python -m autogenesis --home habitat queue`; use `--all --limit 50 --after 0` for bounded historical pages. Existing evidence and provider reservations are preserved. Back up the habitat before upgrading and never mix old and new writers.

## v0.7 cognitive runtime

Enable `--cognitive` for bounded specialist collaboration: a planner proposes a typed connected experiment graph, a critic reviews it, and the trusted controller atomically admits only validated work into the durable scheduler. The two roles share a projection of up to eight sealed, independently verified observations. A failed, unavailable or rejecting model review falls back to procedural research, never to unverified evidence. Role-specific validated-response history adjusts Gemini selection within unchanged hard quotas. No provider is required for offline cognitive mode.

```bash
python -m autogenesis --home habitat run --cognitive --no-coding --cycles 50 --interval 0 --max-experiments 30
python -m autogenesis --home habitat cognitive-history --limit 10
python -m autogenesis --home habitat audit
```

For continuous Gemini collaboration, add `--cognitive` to the existing reviewed `--gemini-config ... --forever` command. Plan size defaults to three (`--cognitive-max-steps 1..4`); the shared attempt budget defaults to two (`--cognitive-call-budget 2..8`, further limited by the fleet's existing attempt setting). Existing services are unchanged unless explicitly enabled. See [Campaign C](CAMPAIGN_C.md) for role, recovery, quota and upgrade contracts, observed verification and the optional live-provider smoke gate.

## v0.8 knowledge accumulation

Every completed or blocked goal now has a transactional, provenance-checked knowledge projection. Numerical observations are replayed against the existing independent oracle before entering finite evidence memory; coding results retain their finite test scope, and structural research dossiers remain explicitly non-fact-checked. A fixed, versioned registry tracks six falsifiable affine/modular hypotheses, counterexamples and narrower revision candidates. Operational failure history survives successful retries. Experiment dependencies, context recall and explicit procedural follow-up links remain separate edge types.

Use `--cognitive --knowledge` to opt in to historical recall and bounded counterexample-driven follow-ups. The planner and critic still share at most eight finite observations, and no new provider calls, quotas, tools or execution permissions are introduced. Historical context may be sent to the configured model only when cloud inference is already enabled.

```bash
python -m autogenesis --home habitat run --cognitive --knowledge --no-coding --cycles 80 --interval 0 --max-experiments 50
python -m autogenesis --home habitat knowledge-search 'modular counterexamples' --limit 10
python -m autogenesis --home habitat hypotheses
python -m autogenesis --home habitat hypotheses --id modular.all_bijective --limit 10
python -m autogenesis --home habitat knowledge-lineage 1
python -m autogenesis --home habitat knowledge-failures
python -m autogenesis --home habitat audit
```

Retrieval uses controlled concept aliases and indexed conjunctions, not neural embeddings or arbitrary document ingestion. Hypothesis support is finite and never labeled a general proof. See [Campaign D](CAMPAIGN_D.md) for precise evidence, migration, retrieval and recall contracts.

## v0.9 autonomous invention

Use `--cognitive --knowledge --invention` to enable persistent three-stage algorithm research projects alongside the existing cognitive runtime. The first typed invention laboratory searches for fixed-width comparator networks, compares exact comparator counts against an adjacent-comparator baseline, independently verifies finite ternary inputs, and replicates the same search before allowing source export. An optional Gemini seed proposal uses at most one existing quota-reserved call per project. The trusted controller, not the model, owns the search and verification boundaries.

```bash
python -m autogenesis --home habitat run --cognitive --knowledge --invention --no-coding --cycles 30 --interval 0 --max-experiments 3
python -m autogenesis --home habitat invention-projects
python -m autogenesis --home habitat invention-extensions
python -m autogenesis --home habitat invention-export 1 > solve.py
```

The fresh example produces project 1. Stop the service before using the inspection/export/approval commands; approve a pending typed extension using `invention-approve PROJECT_ID`. Approved extensions are consumed once; models cannot install tools or change privileges. Automatic software holdout checks run only with coding enabled and Docker ready; `invention-check-source PROJECT_ID` explicitly runs the same isolated check. See [Campaign E](CAMPAIGN_E.md) for precise contracts, migration, measured evidence and limitations. The existing services remain unchanged until opted in.

## Quick start

```bash
python -m unittest discover -s tests -v
python -m autogenesis --home habitat lab-check
python -m autogenesis --home habitat run --cycles 30 --interval 0
python -m autogenesis --home habitat status
python -m autogenesis --home habitat audit
```

`lab-check` exits with code 2 if Docker or its image is missing. Other labs continue. On a dedicated Linux mini PC, install **Docker or rootless Docker**, pre-pull `python:3.11-alpine` manually and verify the sandbox image is present:

```bash
docker image pull python:3.11-alpine
python -m autogenesis --home habitat lab-check
```

The coding laboratory **never falls back to executing generated Python on the host**. For explicitly collecting source proposals without a sandbox in the original single-goal mode, use `run --propose-code-without-sandbox`: such goals cannot become verified without real sandbox verification. Cognitive plans exclude coding until the sandbox is ready.

## Enable the Gemini fleet

```bash
cp config/models.example.json config/models.user.json
# Edit each model's RPM / TPM / RPD to match your actual AI Studio project.
# Ensure your project is unbilled, verify free-tier model availability,
# then set free_tier_confirmed=true in the USER configuration.
export GEMINI_API_KEY='YOUR_PRIVATE_KEY'
python -m autogenesis --home habitat model-plan --gemini-config config/models.user.json --task coding
python -m autogenesis --home habitat model-limits --gemini-config config/models.user.json
python -m autogenesis --home habitat run --gemini-config config/models.user.json --cycles 25 --interval 5
```

To run continuously on a dedicated mini PC:

```bash
python -m autogenesis --home habitat run --gemini-config config/models.user.json \
  --forever --interval 60 --daily-limit 100
```

In v0.5, `--forever` has no implicit lifetime experiment cap; an explicit `--max-experiments N` is still enforced. Daily limits, model quotas and the configurable free-space reserve (`--min-free-mib`, default 128) remain enforced. The in-memory history is bounded to the last 256 cycles in forever mode.

No API keys belong in JSON, artifacts or Git. **Confirm the Google project is not billed** before enabling the model fleet. The program's quota counters are **not** authoritative Google meters and cannot guarantee zero charges on a billable project. Verify model IDs, access and quotas with AI Studio or the metadata CLI; documented capacities do not imply account access.

For optional literature metadata/abstract retrieval, add `--research-network --research-daily-lookups 20`. Requests go only to the fixed OpenAlex endpoint, with a local persisted quota and no OpenAlex API key. The default is **offline**. Online metadata is not equivalent to reading or independently validating complete papers.

## Commands and controls

```text
run                     autonomous experimentation loop
models                  fleet quotas, model utilization and cooldowns
model-plan              preview actual requested output token budgets
model-limits            read provider maximum output capacities; --sync creates backup
status                  inspect active roles, goals, pending work and ledger
report                  write derived digest in habitat/reports/latest.md
audit                   verify ledger, state, scheduler, cognitive journal and knowledge index
cognitive-history       inspect bounded role/round journal pages
knowledge-search        retrieve indexed concept records with source seals
hypotheses              inspect hypotheses or paginated finite assessments
knowledge-lineage       inspect prerequisite and knowledge reuse edges
knowledge-failures      inspect durable operational failure history
archive                 create an offline verified habitat snapshot
check-archive           verify a snapshot without changing it
lab-check               report container availability; execute no generated code
```

Run flags: `--no-coding`, `--coding-image`, `--propose-code-without-sandbox`, `--research-network`, `--research-daily-lookups`, plus the v0.3.3 fleet, Ollama and experiment-budget flags. Help: `python -m autogenesis run --help`. `--home` is a **global argument** that must precede the subcommand.

## v0.5 core assurance and storage lifecycle

The engine acquires a process-exclusive habitat lock before recovery. Never delete the lock database while an engine is operating. Goal transitions and their ledger events commit atomically; legacy v0.4 habitats migrate in place after their old event chain is checked. Back up the habitat before upgrading. Existing historical state is sealed at migration time; historical corruption that the original ledger could not detect cannot be retroactively disproved.

Stop the engine before making an archive. Choose a new destination outside the habitat:

```bash
python -m autogenesis --home habitat archive --destination backups/habitat-v05
python -m autogenesis check-archive --source backups/habitat-v05
```

The snapshot contains the SQLite database, retained coding/research artifacts and reports, plus a hash manifest. Restore by copying the verified snapshot into a new habitat directory (omit `manifest.json` from the writable copy if desired). Do not reopen the archive itself as a live habitat. Archive operations never prune source evidence; the free-space guard stops new cycles before the configured reserve is crossed, but is not a hard filesystem quota. Use OS quotas and storage monitoring for additional protection. See [Campaign A assurance](CAMPAIGN_A.md).

## Evidence distinctions

| Outcome | Meaning |
|---|---|
| `verified` | Independent finite numerical check or coding hidden test batch passed; no general proof claimed |
| `evidence_checked` | Research dossier's citations, recorded local source snapshots and hash passed structural checks; *no semantic/scientific fact-check* |
| `needs_verification` | Finished work awaiting independently checked evidence |
| `blocked` | Execution not possible under current boundaries (e.g., sandbox/evidence missing) |
| `rejected` | Failed tests, invalid proposal, or interrupted goal |

`evidence_checked` is intentionally separate from `verified` so bibliography consistency is never confused with scientific truth. A generated research claim may remain wrong despite valid citations; independent primary-source review is required for publication-quality conclusions.

## Security and limitations

- Docker is a security-critical dependency: prefer a **disposable dedicated machine with rootless Docker**, a pinned trusted image, and no sensitive credentials accessible to the Docker daemon. Docker socket membership can confer host-level privileges. The orchestrator does not pass API keys or environment secrets into the candidate container.
- Each coding candidate is parsed on the host but **never evaluated or imported there**. It is run with no network, read-only mounts, no additional Linux capabilities, a non-root identity, and CPU, memory, process, time and output limits. The static syntax filter is **not** itself a security sandbox.
- The Docker image must already exist locally (`--pull=never`); the agent does not pull images or install packages. The local regression suite uses a mock execution adapter when Docker is unavailable. Hosted CI separately exercises trusted fixtures in real Docker containers; this is not proof of containment or validation of rootless Docker on your target machine.
- All research network access is opt-in, sourced from an allowlisted endpoint; metadata or abstracts should be treated as untrusted material. Research output is not a replacement for expert review.
- Reusing a single Google project across several machines with separate SQLite habitats requires an external central quota coordinator. This package enforces only limits recorded in its own habitat.
- Autonomous experiments use a bounded list of domain families, not a self-generated unrestricted tool ecosystem. Model-created source never patches the trusted kernel or deploys itself.

## Directory map

| Component | Purpose |
|---|---|
| `autogenesis/coding.py` | Challenge specifications, trusted oracle, static gate, Docker execution, hidden tests |
| `autogenesis/research.py` | Local and optional OpenAlex evidence, synthesis, citation validation, dossier persistence |
| `autogenesis/engine.py` | Self-generated goal selection, lab scheduling, specialist roles, independent verification |
| `autogenesis/fleet.py` | Gemini model selection, task-specific output targets, local quota accounting |
| `autogenesis/inference.py` | Gemini client and legacy routing |
| `autogenesis/store.py` | SQLite state, hash-ledger, cloud and research lookup reservations |
| `config/models.example.json` | Nine customizable per-model profiles |
| `docs/CODING_LAB.md` | Threat model, setup and verification criteria |
| `docs/RESEARCH_LAB.md` | Scope, evidence labels and network behavior |
| `docs/VERIFICATION_v040.md` | Test matrix and exercised limitations |

The `habitat` directory is persistent state and should not be copied into source control. No external deployment, PR creation, or unbounded cloud inference occurs without explicit configuration.
