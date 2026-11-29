# AUTOGENESIS v0.3.3 — Build and Verification Report

**Date:** 2026-11-09

- Full Python source, JSON model registry, documentation, unit tests and two systemd variants included.
- **68 offline automated tests PASS** (`python -m unittest discover -s tests -q`).
- **24-cycle offline autonomous smoke test PASS**; no Gemini API key or real cloud inference was used.
- Event ledger integrity PASS (see below).
- A read-only `model-plan` run shows `deep_research` task ceiling at 65,536 for all seven Gemini entries and 32,768 for both Gemma 4 entries, under empty local usage.
- Model metadata syncing is implemented and tested using simulated provider responses; **not run against a real Google key**.
- Existing v0.3.2 SQLite quota ledger migration tested with a synthetic historical database.
- Published Gemini caps checked against Google's official model cards; Gemma caps against a published model-list metadata response.

## Smoke-run ledger audit

```
PASS: 102 event records linked and valid
```

## Model plan snapshot (fresh quotas)

```
gemini-3.1-flash-lite       ceiling= 65536 request= 65536 input≈    64 ready
gemini-3.5-flash-lite       ceiling= 65536 request= 65536 input≈    64 ready
gemini-2.5-flash            ceiling= 65536 request= 65536 input≈    64 ready
gemini-2.5-flash-lite       ceiling= 65536 request= 65536 input≈    64 ready
gemini-3-flash-preview      ceiling= 65536 request= 65536 input≈    64 ready
gemini-3.6-flash            ceiling= 65536 request= 65536 input≈    64 ready
gemini-3.8-flash            ceiling= 65536 request= 65536 input≈    64 ready
gemma-4-26b-a4b-it          ceiling= 32768 request= 32768 input≈    64 ready
gemma-4-31b-it              ceiling= 32768 request= 32768 input≈    64 ready
```

## Known boundaries

- The runtime still executes only its four numerical research laboratories; `coding` and `deep_research` are planned task-budget categories, not new implementation modules.
- Actual output generation can be shorter than the model ceiling; thinking tokens may consume output budget.
- Google's project-specific quotas or billing status cannot be confirmed without the user's account; the supplied RPM/TPM/RPD examples are user-configurable, not revalidated here.
- Per-model and project quotas are locally reserved as estimates, not reconciled with Google usage reports. Provider-side enforcement remains authoritative.
- The new model plan is offline; no live Gemini inference or 65k-token response generation was tested.
