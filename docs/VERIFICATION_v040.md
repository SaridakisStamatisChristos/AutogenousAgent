# AUTOGENESIS v0.4 verification and release gates

**Release state:** implementation and offline tests complete; model/provider and Docker live execution not tested here.

- Legacy tests from v0.3.3 retained, including model output ceilings, selection, quota exhaustion, Google response handling, SQLite migration and event ledger.
- New tests cover six coding challenges, hidden deterministic oracles, source hashes/immutability, untrusted-source syntax rejection, Docker failure-closed behavior and command construction, model completion task budgets, 429 fallover, local and abstract-based bibliographies, citation spoof rejection, dossier tampering, offline end-to-end research, coding lifecycle via mock sandbox, and persistent OpenAlex request budgets.
- A 24-cycle offline smoke test in a fresh SQLite habitat produced 19 independently verified computational experiments, three citation/provenance-checked research dossiers, two experiments awaiting verification, no fabricated scientific verification, and a valid hash-linked event ledger. Coding was disabled for that smoke because Docker is not installed in the build environment.
- Integration tests of the coding life-cycle use a **fake sandbox adapter** to test orchestration, recording and verification decisions. This does NOT establish live Docker runtime safety or correctness.
- No authenticated Gemini model calls occurred in this environment. Quota reservations and model selection were tested with simulated provider clients only. API model availability and free-tier billing status still require verification by the operator.

## Acceptance criteria

| Property | Status | Evidence |
|---|---|---|
| Coding candidate is saved with hash and source | PASS (offline) | Source tests and mock engine lifecycle |
| Model-generated Python never executed on host | PASS (code path) | Docker-only adapter; static invocation review |
| Docker sandbox executes on real mini PC | UNVERIFIED | Docker not installed here |
| Independent hidden tests required for verified coding | PASS (mock) | Two batches and verifier state |
| Research dossier source IDs are checked | PASS | Citation spoof tests |
| External bibliography optionally queried from fixed endpoint | PASS (mock) | Metadata transport test |
| Live OpenAlex connectivity | UNVERIFIED | No live request performed |
| Scientific truth of generated research claims | NOT CLAIMED | Separate evidence_checked status |
| Per-model quotas / output token plans | PASS (offline) | Fleet regression tests |
| Live Gemini inference | UNVERIFIED | No API credential present |
| Restart and event integrity | PASS | Migration/restart and hash audit tests |

These are engineering tests of a bounded runtime, not evidence of AGI, scientific novelty, cybersecurity certification or production-grade isolation.
