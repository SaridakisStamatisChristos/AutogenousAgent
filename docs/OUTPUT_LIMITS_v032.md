# AUTOGENESIS v0.3.2 — Model Output Token Limits

Verified on 2026-11-09 using published Google AI for Developers model specifications and the Gemini API model metadata example published in Google's developer forum.

| Model ID | Max `max_output_tokens` | Source |
|---|---:|---|
| `gemini-3.1-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite |
| `gemini-3.5-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite |
| `gemini-2.5-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash |
| `gemini-2.5-flash-lite` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash-lite |
| `gemini-3-flash-preview` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3-flash-preview |
| `gemini-3.6-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash |
| `gemini-3.8-flash` | 65,536 | https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash |
| `gemma-4-26b-a4b-it` | 32,768 | Google Gemini API model list example: https://discuss.ai.google.dev/t/gemma-3-api-not-working/143737 |
| `gemma-4-31b-it` | 32,768 | Same model metadata example |

**Do not conflate** these model ceilings with the per-minute token quota (TPM) or with the requested token budget. Current goal-generation requests are limited by `task_output_tokens` to 4,096 for standard and 8,192 for complex ideation, even though the model supports more. The configured `coding` and `deep_research` budgets are for future laboratories only. Thinking tokens can consume output budget on models with thinking enabled.

**Account-specific verification:** `python -m autogenesis model-limits --gemini-config config/models.user.json` probes the authenticated project's model metadata. Add `--sync` only if you want the verified ceilings written to JSON. A `.bak` of the original file is preserved. A failed or missing model prevents synchronization. Google remains authoritative for both model limits and RPM/TPM/RPD quotas.

The metadata probe does not generate model content and no actual API calls were made during release verification because account credentials were not available. All HTTP behavior was tested with mock transports.
