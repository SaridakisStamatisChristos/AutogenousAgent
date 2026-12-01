# Verification — v2.0 acceptance and historical evidence

[Home](../README.md) · [Architecture](ARCHITECTURE.md) · [Operations](OPERATIONS.md)

**Current disposition:** v2.0 implementation passed all 11 hosted acceptance jobs. The exact candidate `fda66952f917f187b96f5efb5ca87851e54b8abb` and merge `a613fcd596d11268ce4df69e1a599bb2b584f8e4` share tree `afcea83a005cae91a1b85f0b6838a4095058f4dd`. [PR #15](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/15) · [Exact-head CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464173326) · [Post-merge CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940) · [Endurance & policy data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399094841) · [Migration data](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940/artifacts/15399573540)

| Current gate | Final hosted evidence |
| --- | --- |
| Python 3.11, 3.12, 3.13 | 360 tests per interpreter; clean installed v2.0 wheels |
| Docker | Real hosted integration, including J source replication |
| Unified research | 1,000 verified goals, 2,000 tasks, 31 offline families, 69 cross-domain projects, 6 restarts |
| Migration | Direct v1.0–v1.5 upgrades and old-runtime rollback on separate copies |
| Inherited campaigns | All G–K jobs passed; earlier tests retained |

![Final v2.0 evidence](assets/v2-results.svg)

See [Campaign L](CAMPAIGN_L.md) for precise final measurements, limitations and the full contract ledger. Live Gemini, target-host deployment and long-duration service observation remain unverified.

## Historical v1.0 baseline (preserved)

**Disposition:** v1.0 implementation and finite CI assurance passed. Controlled deployment is appropriate after operator-specific checks. Production-proven operation, live Gemini interoperability and scientific novelty are not established by this record.

**Evidence anchor:** [Campaign F PR #6](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/6), tested head `6d45514c97cd7b8d7b10f6e7a684080bcdfac603`, merged commit [`8e0ab6d`](https://github.com/SaridakisStamatisChristos/AutogenousAgent/commit/8e0ab6def8f90e365002337e916a2588a53a0468). The v1.0 post-merge comparison found no content differences from the tested head. These results refer to the implementation release, not to an arbitrary later revision.

![Regression suite growth](assets/campaigns.svg)

## 1. Hosted acceptance matrix

[CI run 46403145149](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46403145149) completed successfully on 30 November 2026. All four jobs passed.

| Gate | Recorded evidence |
| --- | --- |
| Python 3.11 | 269/269 regression tests; full CLI, audit, restore, wheel and installed-wheel checks |
| Python 3.12 | 269/269; same checks |
| Python 3.13 | 269/269; same checks |
| Real Docker | 410 trusted-seed oracle cases in 12 original containers; type confusion and output flooding rejected; scheduler, cognitive, knowledge, invention and managed restart fixtures |
| Invention source | 96 isolated source holdouts in the Docker job |
| Multi-process endurance | 100 goals / 200 tasks per Python job; verified snapshot restore |
| Distribution | Three wheel artifacts uploaded; installed package executed and audited |
| Source / systemd | SHA-256 manifest, compilation, static unit verification |

807 hosted regression executions are the same 269-test suite on three interpreters, not 807 distinct tests. Docker trusted fixtures are not a proof of containment of arbitrary malicious code. Static systemd verification is not a running systemd deployment.

## 2. Local finite endurance

The release candidate completed a five-process 1,000-goal offline run, with no live model calls. All 2,000 scheduler tasks succeeded; 967 finite observations were independently verified and 33 dossiers were structurally evidence-checked. No rejected, blocked or pending goals remained. The run produced 470 cognitive rounds, 32 invention projects and 19,787 ledger events.

![Finite endurance outcome and recovery](assets/endurance.svg)

The combined command timed out during archive creation. The archive, verification, restore and restored-ledger comparison were executed separately and passed; this distinction is retained in the evidence record. The original/restored ledger prefix digest matched exactly. Final process peak RSS was 104,656,896 bytes (99.81 MiB), not a bound for every host or workload. See [Campaign F](CAMPAIGN_F.md) for precise timings, environment, digest and migration counts.

The separate four-process 100-goal run passed end to end; the same repeatable gate is executed in CI. Actual v0.9 migration preserved all 40 goals, 80 tasks, 60 dependencies, 803 events and three historical simulated provider reservations, then continued to 60 goals and 1,203 events with verified restoration.

## 3. Reproduce

From a source checkout, using Python 3.11–3.13 on Linux:

```bash
sha256sum -c CHECKSUMS.sha256
python3 -m compileall -q autogenesis scripts tests
python3 -m unittest discover -s tests -v
python3 -m scripts.operation_endurance --root /tmp/autogenesis-endurance-new --goals 100 --rounds 4
python3 -m pip wheel --no-deps . --wheel-dir dist
```

Choose a new writable endurance root for every run. The endurance script exercises offline managed operation and snapshot restoration; it does not use Gemini or execute generated source. For the real Docker gate, review and pre-pull the trusted image on the isolated target, run `python3 -m autogenesis lab-check`, then `python3 -m scripts.docker_smoke`. The test script is intended for trusted fixture execution only. No API credentials are required by the CI workflow.

## 4. Claim ledger

| Claim | Evidence state | Scope |
| --- | --- | --- |
| Bounded offline autonomous research | Verified | Regression and finite endurance workloads |
| Persistent task and evidence recovery | Verified | Process interruptions, restart, migration, snapshot replay |
| Strict model contracts and local reservation accounting | Verified with mocked provider | Actual request adapter exercised with mocked transport; no live Gemini |
| Comparator-network improvements | Verified relative to baseline | Finite exact comparator cost; no global optimality or novelty claim |
| Isolated fixture verification | Verified in hosted Docker | Trusted fixtures; target rootless Docker and full threat containment not established |
| Linux service configuration | Static verification | Actual target systemd start/stop and physical operation unverified |
| Weeks-long uptime and billing eligibility | Unverified | Requires dedicated host, reviewed account and observation |
| Scientific fact-checking, AGI or SOTA | Not claimed | Structural citations and bounded computations do not establish these claims |

## 5. Evidence archive

The historical records are retained rather than rewritten: [v0.3](VERIFICATION_v030.md), [v0.3.3](VERIFICATION_v033.md), [v0.4](VERIFICATION_v040.md). Campaign reports retain detailed contracts, acceptance criteria and failure/repair evidence: [A](CAMPAIGN_A.md), [B](CAMPAIGN_B.md), [C](CAMPAIGN_C.md), [D](CAMPAIGN_D.md), [E](CAMPAIGN_E.md), [F](CAMPAIGN_F.md). See the [CI workflow](../.github/workflows/ci.yml) and [threat model](THREAT_MODEL.md).

## Campaign G expansion evidence

The inherited assurance jobs remain mandatory. Campaign G adds the expansion suite, 100-goal mixed-domain matrix gate, real v1.0 worktree migration, 1,000-goal/five-process endurance, artifact-preserving restoration and bounded repeated benchmarks. See [Campaign G](CAMPAIGN_G.md) and [PR #9](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/9) for exact-head checks. These are bounded offline results, not live deployment acceptance.

## Campaign H scientific evidence

[Campaign H](CAMPAIGN_H.md) records method-specific acceptance, adversarial repairs, 307 tests and real v1.1 migration plus 1,000-goal multidisciplinary endurance. The pre-release green run is [46423021115](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46423021115); exact release and merge checks are attached to [PR #11](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/11). Empirical validation is not claimed.

## Campaign I director evidence

[Campaign I](CAMPAIGN_I.md) maps typed hypotheses, source integrity, genuine cross-domain dataflow, paired policy comparisons and migration to tests. [PR #12](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/12) contains hosted exact-head verification and machine-readable artifacts. Policy outcomes are bounded comparisons, not general intelligence uplift.

## Campaign J invention evidence

[Campaign J](CAMPAIGN_J.md) maps discovery/holdout/replication, independent finite oracles, symbolic counterexamples, actual isolated software verification, artifact restoration and migration to gates. [PR #13](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/13) contains exact-head CI and raw benchmark/isolated library artifacts. Correct finite observations are not proof, novelty or general performance superiority.

## Campaign K evidence

[Campaign K](CAMPAIGN_K.md) maps typed schema, independent fixture and mutation review, digest-bound authorization, isolated canary and hidden checks, quarantine, owner-lock/crash recovery, actual v1.4 migration and benchmark to acceptance gates. [PR #14](https://github.com/SaridakisStamatisChristos/AutogenousAgent/pull/14) contains exact-head CI and raw evidence. The K worker executes trusted code only; no untrusted host execution or novel operator installation.

## v2.0 unified acceptance

The authoritative final v2.0 results and earlier trial provenance are in [Campaign L](CAMPAIGN_L.md). The sections above preserve historical evidence. The latest implementation acceptance is the post-merge run linked at the top.

## Experimental v3.0 assurance

All 19 inherited A–S jobs remain mandatory; T adds three jobs for actual integrated research, predeclared 10,000-slice endurance/matched comparisons, and direct v2/M–S migration/installed CLI. [Campaign T report](CAMPAIGN_T.md) links the raw artifacts and preserves failures. The 477-test matrix (Python 3.11–3.13) checks legacy and T contracts. A passed finite workload is not a guarantee of general correctness, unbounded uptime, novel science, or physical GPU/remote qualification. Any red job blocks release until repaired or independently demonstrated transient and rerun successfully on the exact candidate. Keep pre-merge and post-merge evidence separate.
