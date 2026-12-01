# Operator handbook

[Home](../README.md) · [Architecture](ARCHITECTURE.md) · [Linux deployment](DEPLOYMENT.md) · [Verification](VERIFICATION.md)

AUTOGENESIS v2.0 operates on a dedicated Linux host, with one authoritative writer for each habitat. This guide separates everyday monitoring from stopped-owner maintenance. Running a model is optional; the offline path is the safest first deployment.

## 1. Operating modes

| Mode | Flags (add to `run`) | Requirements |
| --- | --- | --- |
| Procedural research | `--no-coding` | Python 3.11+ |
| Collaborative research | `--cognitive --no-coding` | Same; model optional |
| Knowledge reuse | `--cognitive --knowledge --no-coding` | Same; historical finite observations |
| Invention projects | `--cognitive --knowledge --invention --no-coding` | Same; deterministic search |
| Unified offline portfolio (v2.0) | `--profile portfolio.json --managed --no-coding` | Reviewed v1 profile, explicit limits; no cloud or Docker required |
| Managed continuous mode | `--managed --forever --interval 60 --daily-limit 100` | Add desired research flags and `--no-coding` unless Docker approved |
| Gemini | `--gemini-config config/models.user.json` | Reviewed free-only project, key, networking and account-specific limits |
| Ollama | `--ollama-model MODEL` | Running local model endpoint; no remote API necessary |
| Coding enabled | Omit `--no-coding` | Reviewed rootless Docker, trusted pre-pulled image and restricted host |

`--knowledge` requires `--cognitive`; `--invention` requires both. Defaults are conservative, not a promise of free cloud use. The example systemd units enable managed operation but leave these research modes opt-in. The offline unit also disables network access.

## 2. First run, then continuous mode

For the unified v2.0 pipeline, start with the [portfolio quick start](../README.md#recommended-v20-offline-portfolio). The original narrower smoke below remains supported. From the repository root, using a fresh `habitat` directory:

```bash
python3 -m autogenesis --home habitat run --managed --cognitive --knowledge --invention --no-coding --cycles 50 --interval 0 --max-experiments 20
python3 -m autogenesis --home habitat audit
python3 -m autogenesis --home habitat dashboard > dashboard.html
```

Open `dashboard.html` locally. For continuous operation (with no implicit lifetime goal cap):

```bash
python3 -m autogenesis --home habitat run --managed --forever --interval 60 --daily-limit 100 --cognitive --knowledge --invention --no-coding
```

Use `Ctrl+C` or systemd's `stop` to request cooperative shutdown between cycles. Already admitted tasks remain recoverable if interrupted. An explicit lifetime cap applies to all goals in that habitat, not per launch. Finite cycle counts count engine cycles, not guaranteed experiments. Daily limits reset at UTC midnight; Gemini fleet accounting uses Pacific day boundaries. Offline fallback may continue after provider quotas are exhausted.

## 3. Monitoring

These two commands read only the heartbeat and may run alongside the engine:

```bash
python3 -m autogenesis --home habitat health
python3 -m autogenesis --home habitat dashboard --serve --port 8765
```

![Actual v1.0 offline dashboard captured from a finite smoke run](assets/dashboard.jpg)

*Actual dashboard from a completed finite offline run in the documentation test environment, not a mockup or a live deployment. A completed heartbeat is not an active-service readiness result.*

| Status / signal | Meaning | Operator action |
| --- | --- | --- |
| Fresh active heartbeat | Recent supervisor observation | Compare with actual process/service state. |
| Daily pause | Daily experiment allowance reached | Wait for UTC reset; do not reset ledger or raise quotas automatically. |
| Storage pause | Configured free-space reserve crossed | Add capacity or move verified archives; preserve evidence. |
| Capability pause | Required sandbox unavailable | Review daemon/image access; never execute candidates on host. |
| Idle | No eligible work or retry delay | Inspect after a controlled stop; allow backoff. |
| Completed / stopped | Finite completion or cooperative stop | Expected when requested; not active. |
| Stale / unknown / failed | Missing, outdated, invalid or failed telemetry | Check service logs and process state, then stop and audit. |

`health` returns 0 for fresh active telemetry, 2 otherwise. `health --require-ready` also returns 2 during reported operational pauses. A fresh heartbeat does not authenticate a process or prove live-provider readiness. A long legitimate cycle may exceed the default 120-second staleness threshold; a killed process may briefly appear fresh. Compare with systemd. The dashboard binds only to `127.0.0.1`; it has no authentication and exposes only `/` and `/status.json`. Use a trusted dedicated host or authenticated SSH tunnel, never a public bind or reverse proxy.

## 4. CLI reference

All commands use `python3 -m autogenesis --home HABITAT COMMAND ...`. The global `--home` precedes the command. The help flag is authoritative: `python3 -m autogenesis run --help`.

| Command | Purpose |
| --- | --- |
| `run` | Launch autonomous research; finite or continuous. |
| `health [--require-ready]` | Read-only heartbeat, safe alongside engine. |
| `dashboard [--serve --port 8765]` | Render local HTML or serve read-only telemetry. |
| `status` / `report` / `audit` | Inspect state, write a digest, verify durable evidence. |
| `queue --all --limit 50 --after 0` | Bounded task history and dependencies. |
| `cognitive-history --limit 20` | Bounded planner/critic journal. |
| `knowledge-search 'modular counterexamples' --limit 10` | Indexed finite evidence. |
| `hypotheses [--id ID]` | Registry and bounded assessments. |
| `knowledge-lineage GOAL_ID` / `knowledge-failures` | Provenance and durable failure history. |
| `invention-projects` / `invention-extensions` | Inspect project and proposed extension records. |
| `invention-approve PROJECT_ID` | Explicit one-use approval of a bounded extension. |
| `invention-export PROJECT_ID` | Export replicated software to stdout. |
| `invention-check-source PROJECT_ID` | Verify rendered source using isolated holdouts (Docker required). |
| `models --gemini-config PATH` | Local reservations, limits and cooldowns. |
| `model-plan --gemini-config PATH --task coding` | Offline preview of request ceilings. |
| `model-limits --gemini-config PATH` | Opt-in provider metadata; `--sync` updates only after validated results and makes backup. |
| `lab-check` | Check required sandbox capabilities without running untrusted source. |
| `archive --destination NEW_PATH` | Create verified stopped-owner snapshot. |
| `check-archive --source SNAPSHOT` | Validate snapshot. |
| `restore --source SNAPSHOT` | Restore into the new path supplied as global `--home`. |

Conservative rule: stop the engine before all database-opening commands other than the two heartbeat-only monitors. Inspection can initialize compatible schema or run an integrity audit. `model-plan` and `models` inspect local state; `model-limits` contacts the provider and is not an offline check.

### Important controls

| Control | Default / contract |
| --- | --- |
| `--daily-limit` | 100 experiments per UTC day. |
| `--max-experiments` | Finite default 500; no implicit cap with `--forever`. |
| `--max-pending-tasks` | 64; allowed 2–4096. |
| `--task-max-attempts` | 3; allowed 1–10. |
| `--min-free-mib` | 128 MiB reserve, not a hard filesystem quota. |
| `--max-agents` | 6 logical roles, not worker processes. |
| `--cognitive-max-steps` | 3, allowed 1–4. |
| `--cognitive-call-budget` | 2, allowed 2–8, further capped by fleet. |
| `--research-daily-lookups` | 20, only with `--research-network`. |
| `--interval` | 0 seconds in CLI; managed forever adds a minimum delay; use a deliberate interval (e.g. 60). |

## 5. Backup, recovery and upgrade

![Backup and recovery workflow](assets/recovery.svg)

Use unique destinations outside the active habitat. Stop the service and keep the original immutable backup and configuration separately; archives omit API keys and external model configuration.

```bash
python3 -m autogenesis --home habitat audit
python3 -m autogenesis --home habitat archive --destination habitat-backup
python3 -m autogenesis check-archive --source habitat-backup
python3 -m autogenesis --home habitat-restored restore --source habitat-backup
python3 -m autogenesis --home habitat-restored audit
```

Verify the restored copy offline before using it. Never overwrite an existing habitat or run an old restored reservation ledger against the same cloud project without reconciliation. Restore is a Linux-targeted, non-destructive operation; a snapshot is not the active database. Keep one authoritative quota ledger, do not mix writer versions, and never delete SQLite WAL or lock files while the engine is running. No automatic retention or evidence deletion is introduced. Use separate storage backups and an OS-level quota if needed.

## 6. Routine checklist

Before enabling continuous service: check power and cooling, target Python version, available disk, service identity and source permissions, then execute the offline smoke and audit. For cloud mode, confirm actual provider billing/model eligibility and run the [live-provider gate](CAMPAIGN_C.md); for coding mode, independently test rootless Docker on the target machine. Review daily limits and service CPU/memory constraints. Record the first week of storage growth and operational incidents rather than assuming a short trial proves long uptime.

If a process fails, capture the logs, stop it, verify the existing habitat, and restart only if evidence integrity holds. If the audit fails, preserve the affected habitat and restore a verified snapshot into a separate directory; do not edit the evidence ledger to make it pass.

[Deployment and service templates](DEPLOYMENT.md) · [Operational contracts](CAMPAIGN_F.md) · [Security limitations](THREAT_MODEL.md)

## Scientific portfolios (v1.2)

Use `--all-expansion-labs` for the original nine G families; add `--all-science-labs` for the fifteen H families, or repeat `--lab FAMILY` for a selected subset. Use `labs list`, `labs describe FAMILY` and `labs replay FAMILY --parameters JSON` for bounded registered experiments. Scientific method and uncertainty metadata appear in new evidence records and reports. All results remain synthetic computational evidence. [Campaign H](CAMPAIGN_H.md).

## Research director (v1.3)

Enable `--research-director` alongside `--knowledge --cognitive` and explicitly selected laboratories. Choose `--director-policy fair_v1` or `adaptive_v1`. Existing G/H opt-in flags retain their meanings. Use `director projects`, `director hypotheses`, `director assessments`, `director opportunities`, `director retrieve`, `director graph`, `director sources`, and `director packets` on a stopped habitat. Operator-only ingestion and typed proposals are documented in [Campaign I](CAMPAIGN_I.md). Corpus and director records live in SQLite and are included in verified snapshots. The dashboard shows advisory record counts, not scientific validation.

## Generalized invention (v1.4)

Opt in with `--generalized-invention --cognitive --knowledge`; optionally combine with existing G/H/I flags. A ready local Docker image is required for autonomous software projects; `--no-coding` restricts J to algorithm/symbolic work. Use the `general-invention` catalog, show, replay, export, reuse and replay-artifact operations on a stopped habitat. The new artifact bundles are included in verified snapshots and reconciled with sealed export events. See [Campaign J](CAMPAIGN_J.md).

## Controlled laboratory synthesis (v1.5)

Opt in with `--lab-synthesis --cognitive --knowledge`; `--lab-synthesis-model` is a separate quota-routed opt-in. The engine can propose but never approve or activate. Stop the owner before `lab-synthesis` CLI operations; inspect the digest and review, approve the explicit run scope, run the canary, and activate only after independent verification. Revocation before dispatch and drained disable/retirement preserve all evidence. See [Campaign K](CAMPAIGN_K.md).

## v2.0 operator portfolios

Generate and validate the example via `python -m autogenesis portfolio schema > portfolio.json` and `python -m autogenesis portfolio validate --file portfolio.json`. Run with `--profile portfolio.json --no-coding --managed`. The schema is version 1; each family has a name, integer weight (1–100), and optional lifetime `max_goals` (1–1,000,000 or null). Caps count prior goals, including those created before the profile. Relative weights express preference, not guaranteed percentages. Whole projects and operator-approved compositions retain their admission rules. A new profile applies at restart; the profile file remains an operator-managed configuration outside the snapshot, so preserve it alongside the archive and record its digest.

Use `python -m autogenesis --home habitat portfolio pause`, `portfolio resume`, and `portfolio status` while the managed owner is active. Pause prevents new admissions and drains previously admitted work. The bounded local control file is archived; malformed control fails closed. A disabled coding capability can leave previously admitted code waiting; resume under an explicitly compatible reviewed configuration rather than overriding evidence or dropping tasks. Neither pause nor profile changes reset quotas. Status is read-only and advisory; use audit for evidence assurance. For archives, stop the owner and copy to a new destination; never prune the live ledger. Recover interrupted archive staging directories only after verifying no writer is using them. Restore into a new directory, validate, and explicitly choose the profile before restarting. No automatic archival deletion or rotation is enabled.

### Recommended operator cycle

1. Generate, validate and retain a normalized profile; choose a fresh habitat for trial runs.
2. Start a bounded managed run without coding or external networking. Inspect advisory status, method counts and quota/storage readiness.
3. Pause admissions if necessary; previously admitted work drains. Stop the owner before database-backed inspection, audit or approval.
4. Review inert composition proposals and approve only an exact digest and bounded budget; activate only after successful canary. Do not treat profile membership as approval.
5. Archive a stopped habitat, verify the archive, retain the profile separately and restore into a new directory when needed.

[Final hosted resource and migration evidence](CAMPAIGN_L.md) informs sizing but does not establish a hardware minimum or target-host uptime.

## v3.0 experimental operator workflow

Use a fresh habitat for first qualification:
```bash
python -m autogenesis --home ./research inspect
python -m autogenesis --home ./research run --research-profile cpu-offline --managed --cycles 100 --daily-limit 1000
python -m autogenesis --home ./research frontier status
python -m autogenesis --home ./research evidence --limit 20
python -m autogenesis --home ./research transfers --limit 10
python -m autogenesis --home ./research lab-evolution list
python -m autogenesis --home ./research audit
```
During a running managed service, use inspect/ready, pause/resume and heartbeat dashboards; stop the owner before database-backed approval, transfers or archive. Ready is a heartbeat/admission check, not hardware detection. The proof profile narrows the reviewed research focus; distributed defaults to two local workers, not an external network. For a CUDA profile, set explicit device and pinned image with --allow-cuda after checking actual capabilities. Inspect does not confer authority.

For a reviewed digest from lab-evolution list, a local operator may approve a bounded two-run plan, start a finite run until the canary is checked, stop, explicitly activate, and run again. Inspect dependent result and replay before retirement. Never activate on the basis of an unverified proposal. Preserve the original archive and restore to a fresh directory, rather than downgrading an upgraded habitat in place. See [T](CAMPAIGN_T.md) and [S](CAMPAIGN_S.md).
