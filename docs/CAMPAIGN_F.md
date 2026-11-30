# Campaign F — AUTOGENESIS v1.0 continuous operation

Baseline: v0.9.0 merged source tree `ed6501ee7c54c7d5cb6f0b7b0a726efa37363ffe` (GitHub main commit `13fc952aaeeb5f9c48d2cb8a373ea4b7c650dab6`). Preserve all 248 prior tests, laboratory contracts, quota reservations, SQLite seals, scheduler, hypothesis and invention semantics. No new runtime package or provider permission. This is a bounded autonomous research system, not an unrestricted inventor or a claim of AGI.

## Requirements and acceptance

| ID | Contract | Implementation / gate |
|---|---|---|
| F01 | Continuous supervised execution; stop between cycles on SIGTERM/SIGINT; retain bounded state | `operations.supervise`, explicit `run --managed`; real subprocess signal tests, SIGKILL and restart, finite limits and inherited task recovery |
| F02 | Preserve all hard research/provider budgets; pause rather than spin at UTC daily budget or low disk; resume when possible | `pause_for`, interruptible monotonic waits, existing durable quota APIs, retry deadline polling; fake-clock day reset, real storage gate, charged reservations, fleet and legacy telemetry |
| F03 | Bounded monitoring, resource metrics, separate liveness/readiness | Atomic private heartbeat JSON, read-only `health`, stale/unknown/failed/paused distinctions, CPU and peak RSS; no model content, keys or config paths; malformed/special file tests |
| F04 | Functional operator dashboard without a new execution/control surface | Standalone escaped HTML or loopback-only read-only HTTP, fixed paths, Host validation, bounded status reads, no cache; actual HTTP integration with GET/HEAD/POST/traversal guards |
| F05 | Non-destructive verified recovery and deployment | `restore` verifies a staged archive and publishes a new working directory on Linux; existing source unchanged; systemd templates, actual v0.9 upgrade and archive/restore tests, separate real-Docker managed fixture |
| F06 | Release and reproducible finite endurance assurance | All old and new tests, Python matrix, actual Docker gate, source manifest, systemd static verification, wheel build + installed-wheel smoke, four-process CI endurance, larger local run and full restored ledger comparison |

No cloud billing verification, deployment to user-owned hardware, automatic publication to a package registry, or production-proven guarantee is implied. Distributed workers, remote dashboard authentication and hosted infrastructure are not needed for the single-owner dedicated mini-PC target. This phase introduces no SQLite schema migration: the operational heartbeat is disposable, not part of the evidence ledger.

## Architecture

```mermaid
flowchart TD
  A[Systemd or operator] --> B[Managed supervisor]
  B --> C[Existing engine cycle]
  C --> D[Durable scheduler and laboratories]
  D --> E[Independent verification]
  E --> F[SQLite sealed knowledge and evidence]
  C --> G[Daily, capability, retry or storage pause]
  G --> B
  C --> H[Atomic advisory heartbeat]
  G --> H
  H --> I[Health CLI / loopback dashboard]
  F --> J[Stopped-owner verified archive]
  J --> K[New restored habitat]
```

### Supervision and resource contract

`--managed` is opt-in on the existing CLI. The v1.0 sample systemd units opt in explicitly, retain the previous daily goal cap (100) and resource ceilings (1 GiB RAM, 50% CPU quota, 32 tasks), remove their explicit lifetime cap, and disable coding by default so a systemd service does not silently gain Docker permissions. Existing installed unit files are **not** modified by the project. Enabling cognitive/knowledge/invention or cloud mode is an explicit operator choice. The legacy unmanaged `run` path remains compatible.

The supervisor invokes exactly the existing engine cycle. An explicit lifetime cap or finite cycle count terminates normally. A continuous run drains permitted admitted work at daily boundaries, then sleeps until the next UTC day; no extra inference or dispatch runs during the pause. The process polls the stop event in slices of at most 15 seconds, refreshes the advisory heartbeat during waits, and retries storage/capability pauses no sooner than 30 seconds. When idle on a retry deadline, it uses a bounded delay (up to 30 seconds in addition to the configured interval policy). A zero-interval forever run has at least 0.1 seconds delay between productive cycles; finite zero-interval runs retain fast execution. Timeouts inside inference and Docker remain those of the existing adapters. SIGTERM/SIGINT requests stop between cycles, never asynchronously tears down a SQLite transaction. A hard kill or failure remains recoverable through the existing single-owner scheduler and journal. The systemd timeout is 600 seconds; this is a grace period, not proof every I/O call will terminate before it.

Cloud quota accounting is unchanged: hard per-project/per-model local reservations and cooldowns govern actual requests, including failures and unknown completions. UTC experiment limits and Pacific provider-day limits are distinct; the heartbeat reports both reset instants (Pacific reset for fleet mode), effective fleet caps, reserved attempts, estimated input/output counts, and per-model cooldowns. Offline fallback continues when the model fleet is unavailable. Counts are local estimates/reservations, not Google billing or actual usage metadata. Never bypass these limits by restoring an earlier copy and running it against the same cloud project: keep exactly one authoritative quota ledger per project and reconcile outstanding reservations before any rollback with cloud access. Restored snapshots default to offline when no provider is configured.

### Health and dashboard

`operation-status.json` is private, atomically replaced, bounded to 64 KiB, and updated at startup, terminal states, pauses and periodically during processing. It is an advisory observation, not an independently authenticated process identity or evidence certificate. A killed process may retain a fresh-looking heartbeat until its staleness threshold; long provider/sandbox cycles may legitimately exceed the threshold. Compare with systemd process status; use the existing `audit` for full evidence integrity. Monitoring reads only the heartbeat and does not open or migrate SQLite. A missing, malformed, oversized, future-dated, duplicate-key, symlink or special-file heartbeat is unknown; JSON nonfinite values are rejected. `health` exits 0 for a fresh active heartbeat and 2 otherwise; `--require-ready` also returns 2 when research admission is paused or blocked by reported limits. Readiness is an advisory local research capacity estimate, not live provider readiness or scientific assurance.

The dashboard shows goal and task counts, daily/lifetime capacity, cycle time, peak process RSS (Linux), CPU time, storage, sandbox readiness and model reservations. It can render a self-contained HTML snapshot or serve the exact two read-only resources `/` and `/status.json` on `127.0.0.1` with a periodic page refresh. It never serves arbitrary files or accepts research/control commands. It has no authentication and is intended for a trusted local user on a dedicated host; do not expose it to LAN or Internet. If needed, use an authenticated SSH local tunnel. The same account that owns the habitat can read its private metrics. There is no independent dashboard daemon by default.

### Recovery and deployment

Stop the old engine. Archive and verify its habitat before upgrading. Keep the immutable archive and original provider ledger; restore to a new directory, never overwrite a live or existing habitat. The restore implementation stages and verifies copied bytes, accepts the defined archive file layout, and uses a same-filesystem directory rename into a reserved new path (Linux deployment target). It intentionally omits the archive manifest from the mutable restored working copy. Archive/restore assume a trusted operator-owned filesystem; they do not authenticate a privileged attacker who rewrites all state and hashes. No automatic evidence deletion or archive rotation. A low-disk pause is not a substitute for capacity planning; a completely full filesystem may prevent heartbeat publication and trigger a failure/restart.

```bash
# Bounded offline release smoke (no Docker or model needed)
python -m autogenesis --home habitat run --managed --cognitive --knowledge --invention --no-coding --cycles 50 --interval 0 --max-experiments 20
python -m autogenesis --home habitat audit
python -m autogenesis --home habitat dashboard > dashboard.html
# Long-running mode: use separate terminal for health and dashboard
python -m autogenesis --home habitat run --managed --forever --interval 60 --daily-limit 100 --cognitive --knowledge --invention --no-coding
python -m autogenesis --home habitat health
python -m autogenesis --home habitat dashboard --serve --port 8765
# Stop the engine before archive; use a new path for restore
python -m autogenesis --home habitat archive --destination habitat-backup
python -m autogenesis check-archive --source habitat-backup
python -m autogenesis --home habitat-restored restore --source habitat-backup
python -m autogenesis --home habitat-restored audit
```

For cloud mode add the reviewed `--gemini-config config/models.user.json` and use the same authoritative habitat/project ledger. Enable only after verifying the project billing tier, model eligibility and API key environment; see [Campaign C](CAMPAIGN_C.md). For code execution remove `--no-coding` only after independently reviewing rootless Docker and trusted image access on the intended host. The engine cannot execute generated code on the host as a fallback. See [DEPLOYMENT.md](DEPLOYMENT.md).

## Executed local evidence

Linux x86_64, CPython 3.13.5. The 248 inherited tests passed before modifications. The new operational suite exercises real process signals, filesystem and socket boundaries, mocked quota/capability timing, exact reservation counts, verified restoration, and the same managed Docker fixture using mocked transport. All 269 tests are required on the final candidate. The existing live Docker matrix is retained and extended by `managed_operations_smoke`; local Docker unavailable, so real execution is a hosted acceptance gate.

The fresh local five-process 1,000-goal run reached 1,000 completed goals, 2,000 successful tasks, 967 finite verified observations, 33 evidence-checked dossiers, no rejected/blocked/pending goals, 470 cognitive rounds, 32 invention projects and 19,787 ledger events. Each completed process boundary passed full audit and historical prefix comparison. The combined command timed out in the archive stage; archive creation, snapshot verification, restore and restored audit were then independently rerun successfully on the same habitat. Exact original/restored ledger prefix digest `7a621fcf40477780169ba37daf0c79e327bf4c325855ac0c036184d4405799ad` matched. The final process reported peak RSS 104,656,896 bytes, CPU time 5.12 seconds (only its own process); full audit wall time 2.72 s, archive 3.82 s, verification 2.33 s, restore 3.38 s in this local environment. These are finite observations, not months-long endurance or peak memory bounds. The separate complete 100-goal four-process endurance command (the hosted gate) passed with 200 successful tasks, 2,001 ledger events, 93 finite verified observations, seven evidence-checked dossiers and exact snapshot restore. Its process wall samples were 2.274, 2.6102, 1.9715 and 1.9625 seconds.

Actual old v0.9 habitat with 40 goals, four agents, 80 tasks, 60 dependencies, 803 ledger events and three existing provider reservations (including an outstanding reservation) upgraded without changing any of those historical rows. It continued to 60 goals and 1,203 events, passed audit, snapshot verification and restore. The reservations were deliberately simulated via the old real reservation API, not actual external requests.

No live Gemini calls were made; no deployment onto the intended mini-PC occurred. Systemd static verification is not a running systemd deployment. Actual target-host rootless Docker, account/billing verification and long-horizon thermal, power, storage and network behavior remain operator acceptance gates. A v1.0 source and wheel can be verified without making those claims. The earlier finite-pause heartbeat defect (reporting an active pause after a finite process had exited) was corrected; a regression now requires terminal completion, and the full suite must be rerun. No automatic release publication to PyPI or external deployment.
