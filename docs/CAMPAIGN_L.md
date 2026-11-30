# Campaign L — AUTOGENESIS v2.0
Baseline v1.5: `1fe532128ead076298a47e6b36f4525db8b46f93`. Implementation and exact-head acceptance: [PR #15](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/15).

## Contract and capability matrix

| ID | Implementation | Acceptance evidence |
|---|---|---|
| L1 | Versioned strict operator portfolios; exact rational weighted preference; historical family caps; pause/resume; read-only status | profile admission tests; E/J/K budgets and independent approvals; unified run |
| L2 | Bounded per-stage timing histograms, owner CPU/RSS, queue-boundary peak, disk and archive metrics; non-destructive snapshots | 1,000-goal process restart experiment; low disk; malformed control/heartbeat; inherited provider outage and quota-reset tests; real SIGTERM/SIGKILL; interrupted archive and failed restore |
| L3 | Fixed held-out candidate pools, equal abstract budgets, paired baseline and v2 selector, uncertainty and raw records | 8 paired seeds, 25 families, 1,024 cost units per arm |
| L4 | Actual direct upgrades from v1.0–v1.5, old-runtime rollback on separate restored copies | exact historical prefixes, quotas, artifacts, original/updated/restored audits; inherited sequential upgrades |
| L5 | Full regression matrix, Docker, clean installed wheels, integrated research, systemd static checks | 11 hosted jobs; exact-head result and merge evidence in PR |

The 34 registered families retain their existing verifiers and authority boundaries. The default example enables 31 offline families; code challenge, software invention and externally sourced dossiers are deliberately excluded from this profile. Model-free operation is supported. A profile is a restriction on new admissions, not a way to revoke existing tasks or grant executable/network authority. Operator-approved compositions remain independently gated. Historical family caps are lifetime goal counts, not daily quota overrides. A profile does not itself persist as the current policy in the ledger: archive the normalized operator file separately; its digest is reported by the running owner.

## Final merged implementation acceptance

[PR #15](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/15) · [Exact-head CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464173326) · [Post-merge CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940) · [Endurance & policy data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399094841) · [Migration data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399573540)

- Tested head: `fda66952f917f187b96f5efb5ca87851e54b8abb`; merge: `a613fcd596d11268ce4df69e1a599bb2b584f8e4`; identical tree `afcea83a005cae91a1b85f0b6838a4095058f4dd`.
- All 11 jobs passed before and after merge. All 360 distinct tests passed on Python 3.11–3.13; wheels installed and exercised.
- Final hosted endurance: 1,000 verified goals, 2,000 tasks, 31 visited families, seven process runs and six restarts, 19,703 events; zero rejected, blocked or pending verification. Four evidence classes: 603 exact finite, 197 simulation, 100 numerical approximation, 100 stochastic estimate.
- 69 cross-domain projects, 33 generalized invention goals (9/8/8/8 across four domains), three composed runs, 12 director hypotheses, 73 counterexamples and 16 replicated improvements. Zero offline inference attempts.
- Final sample habitat 18,370,682 bytes; archive 18,351,213 bytes; sampled peak process RSS 34,766,848 bytes (33.16 MiB). Five increment wall times total 81.08 s; final increment audit 5.82 s; archive 12.12 s; verify 6.14 s; restore 6.13 s. Owner CPU excludes child work, queue peaks are boundary samples, and these are hosted measurements, not guarantees.
- Matched-cost policy totals and all six direct migration row counts below were reproduced in the final main run. All six upgrades and separate old-runtime rollbacks verified.

![Final release endurance and policy evidence](assets/v2-results.svg)

## Historical pre-final acceptance (retained for provenance)

[Repair run 46462446093](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46462446093) passed the unified research and all-history migration jobs. Those numbers belong to that revision; the final implementation results above supersede them for release reporting.

- 1,000 verified goals, 2,000 successful tasks; 7 process runs (including two composition preparation runs), 6 restarts, 19,706 ledger events; all 31 offline families visited; zero rejected, blocked or pending verification.
- 603 exact finite, 197 simulation, 100 numerical approximation, 100 stochastic estimate results. The four evidence classes are not interchangeable with scientific proofs.
- 69 completed cross-domain projects across the two trusted adapters; 33 generalized invention goals (four domains); three approved composition runs; 12 director hypotheses, 73 director counterexamples, 16 replicated algorithm improvements. These are bounded contract outcomes, not claims of new scientific discoveries.
- Final habitat 18,321,536 bytes; archive 18,306,157 bytes; peak process RSS 34,840,576 bytes across the sampled runs. Five 200-goal increments took approximately 83.3 seconds in aggregate (owner process wall time); final audit 5.97 s; archive 12.38 s; independent archive verify 6.23 s; restore 6.22 s. CPU excludes child-process consumption; queue peak is sampled at cycle boundaries. No offline inference attempts.
- Raw per-run timing histograms and resource samples are available in the CI endurance artifact. No generalized speed guarantee or target-hardware claim.

### Matched-cost policy study
Eight fixed paired held-out seeds (762810–762817), 25 expansion/invention families, 128 abstract units per arm/seed. Baseline is the procedural fair selector, not a full prior-version end-to-end scheduler. Weighted selection emphasizes graph invariants, sampling, automata and invention (3:1). A cost unit is not wall time.

| Metric (sum over seeds) | Fair | Weighted |
|---|---:|---:|
| Cost units | 1024 | 1024 |
| Verified goals | 288 | 280 |
| Family coverage summed across seeds | 200 | 200 |
| Fixed hypotheses tested | 32 | 32 |
| Valid predicate counterexamples | 16 | 29 |
| Replicated algorithm improvements | 0 | 8 |
| Symbolic unique/refuted candidates | 0/0 | 0/0 |
| Failures / timeout exceptions | 0/0 | 0/0 |

Mean paired verified-goal change −1 per seed (95% percentile bootstrap [−1, −1]); counterexamples +1.625 [0.875, 2.375]; replicated improvements +1 [1, 1]. Coverage unchanged. The weighted policy sacrifices some count throughput for its configured priorities. Fixed predicates, bounded generated identities and finite replicated improvements do not establish novelty. Timeout metric counts raised timeout exceptions; trusted finite kernels have no independent wall deadline. Eight seeds do not establish broad statistical generality.

### Direct migration and rollback

| Source | Old → v2 goals | Historical events preserved | Old artifact files |
|---|---:|---:|---:|
| 1.0 | 41 → 53 | 826 | 8 |
| 1.1 | 41 → 53 | 825 | 6 |
| 1.2 | 41 → 53 | 817 | 2 |
| 1.3 | 41 → 53 | 811 | 2 |
| 1.4 | 41 → 53 | 798 | 6 |
| 1.5 | 42 → 54 | 823 | 6 |

Each path used actual historical checkouts, retained a historical quota reservation, and verified a separate old-runtime rollback. Existing sequential migrations remain in CI. Rollback restores the original archived state, not a downgrade of the newly written database.

## Reproduce

```bash
python -m unittest discover -s tests -v
python -m scripts.campaign_l_policy --output /tmp/l-policy.json
python -m scripts.campaign_l_endurance --root /tmp/l-habitat --goals 1000 --rounds 5
python -m autogenesis portfolio schema > portfolio.json
python -m autogenesis portfolio validate --file portfolio.json
```

CI contains the real checkout migration commands, installed-wheel smoke and Docker tests. Retain the source SHA-256 manifest and exact-head CI artifacts; see [operations](OPERATIONS.md) and [deployment](DEPLOYMENT.md) for safe local deployment and rollback.

## Repair log and limitations

The first run revealed a capped-family dispatch regression (already-admitted work was incorrectly excluded); admission and dispatch were separated. Migration/installed harness parser-name collisions were corrected. A further review identified that invention pacing could prevent progress after all ordinary families exhausted their caps; the pacing rule now permits invention if no ordinary family is eligible. The new cap-exhaustion regression also exposed stalled single-item verification when no new goal advanced the ledger tick; profile-mode verification now drains independently of admission progress. Archive control files are validated before copying. The final candidate subsequently passed the complete exact-head matrix and identical-tree main acceptance; earlier measurements remain historical.

No new executable authority is granted, no automatic deletion or external publication is performed, and neither live Gemini nor target-host rootless Docker/systemd deployment or multi-week uptime is established. Tests and hosted Docker evidence are finite, not proof of arbitrary-code containment or general intelligence.
