# AUTOGENESIS v0.3.3 — Model Output Token Capacity Audit

**Audited:** 2026-11-09. **Status:** Published capacities checked; no real-key API calls run.

| Model ID | Published/API-metadata output ceiling | Source |
|---|---:|---|
| `gemini-3.1-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite |
| `gemini-3.5-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite |
| `gemini-2.5-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash |
| `gemini-2.5-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash-lite |
| `gemini-3-flash-preview` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3-flash-preview |
| `gemini-3.6-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash |
| `gemini-3.8-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash |
| `gemma-4-26b-a4b-it` | 32,768 | Gemini API `models.list` metadata sample: https://discuss.ai.google.dev/t/gemma-3-api-not-working/143737 |
| `gemma-4-31b-it` | 32,768 | Gemini API `models.list` metadata sample: https://discuss.ai.google.dev/t/gemma-3-api-not-working/143737 |

Provider `outputTokenLimit` can be checked from your account via a read-only GET to `models/{id}`. Output model ceilings **are not requests/day (RPD), input tokens/minute (TPM), or requests/minute (RPM)**. Your AI Studio quota values may differ from supplied examples. Models with a high output ceiling may still be unavailable or chargeable in your project.

## Operator JSON configuration

- `models[].max_output_tokens`: hard configured output-token ceiling; checked against the published/model-family maximum.
- `models[].tpm`: **input** tokens/minute, supplied by you, with local conservative input token estimation.
- `models[].rpm` and `models[].rpd`: request rate/cap, supplied by you.
- `project_tpm`: local shared **input** TPM cap, not automatically obtained from Google.
- `project_output_tpm`: separate **local output-token reservation budget** per rolling minute (defaults 262,144); not a Google API quota.
- `task_output_tokens`: ideation 4096; complex_ideation 8192; coding 32768; deep_research 65536.
- `safety_fraction`: 0.9 by default; limits application to a fraction of configured RPM/RPD/input TPM/output reservation.

For a task, the router first checks daily/minute request headroom and input TPM using a conservative prompt estimate, then chooses:

`requested_output_tokens = min(task_budget, model.max_output_tokens, remaining_local_project_output_budget)`

The request is skipped if no reasonable output allocation (minimum 256) remains. The `model-plan` command prints each model's ceiling, actual potential request and blocking reason without sending a generation request. **High task budgets do not activate unimplemented coding or deep-research laboratories.**

## API example

```
python -m autogenesis --home habitat model-plan --gemini-config config/models.user.json --task deep_research
python -m autogenesis model-limits --gemini-config config/models.user.json
python -m autogenesis model-limits --gemini-config config/models.user.json --sync
```

The metadata check requires `GEMINI_API_KEY`; `--sync` creates a `.bak` backup first and requires complete valid metadata. It does not modify RPM, RPD, TPM, quality or task allocations. It does not confirm free-tier billing or make any `generateContent` call.

## SQLite upgrade

`fleet_initialize()` detects old `fleet_requests` rows with only `reserved_tokens`. It adds `input_reserved_tokens` and `output_reserved_tokens` columns, charging historical combined reservations to the **input** bucket. This intentionally errs toward preserving quota limits. New generations reserve both separately in one transaction before external HTTP I/O. On interrupt or failure the reservation is not silently refunded.

## Caveats

- Google documents quota dimensions at https://ai.google.dev/gemini-api/docs/rate-limits; authoritative enforcement remains server-side, across all your project's clients.
- The estimated input token count (UTF-8 prompt byte size + margin) is a heuristic, not Google `countTokens`. Real usage should eventually be reconciled against `usageMetadata` or a model tokenizer.
- Google output budgets may include model reasoning/thinking; 65,536 is an *upper supported output-token count*, not a guaranteed visible response length.
- Gemini 3.8's latest guide recommends omitting deprecated sampling fields: https://ai.google.dev/gemini-api/docs/latest-model
- Local controls cannot prove a billed project won't incur charges. Free-tier attestation and your provider settings must be checked independently.
- The current bounded autonomous engine still generates structured research objectives and experiments from four validated labs; full coding and deep-research workflows remain future work.
