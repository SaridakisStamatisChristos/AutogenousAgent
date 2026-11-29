# Gemini Fleet — Technical Specification (v0.3)

## Mission

Implement the user's requirement: the autonomous agent must decide **which Gemini model to invoke for each research idea**, and the operator can set **independent per-model RPM, TPM, RPD**, plus global project limits. Selection is not a static fallback list: it uses a configurable capability estimate, task complexity, remaining budget, cooldown and tie rotation.

## Configuration reconstructed from the November 8, 2026 AI Studio screenshots

| Model ID | RPM | Input TPM | RPD | Autonomous quality rank (editable) |
|---|---:|---:|---:|---:|
| `gemini-3.1-flash-lite` | 15 | 250000 | 500 | 2 |
| `gemini-3.5-flash-lite` | 15 | 250000 | 500 | 2 |
| `gemini-2.5-flash` | 5 | 250000 | 20 | 3 |
| `gemini-2.5-flash-lite` | 10 | 250000 | 20 | 2 |
| `gemini-3-flash-preview` | 5 | 250000 | 20 | 4 |
| `gemini-3.6-flash` | 5 | 250000 | 20 | 4 |
| `gemini-3.8-flash` | 5 | 250000 | 20 | 5 |
| `gemma-4-26b-a4b-it` | 30 | 16000 | 14400 | 2 |
| `gemma-4-31b-it` | 30 | 16000 | 14400 | 3 |

Their summed nominal RPD is **29,900** (this is a mathematical sum, NOT a guaranteed usable throughput or a shared-project allowance). Google's rate limits change and may be lower than the screenshot. Confirm them in AI Studio for the actual project. Particularly, the Gemma models have lower **input TPM** than Gemini. In v0.3.3 output length no longer counts against input TPM; a separate local output budget controls worst-case output reservations.

## Decision algorithm

1. Infer complexity (1–5) from the preceding experiment history, failures and periodic deeper probes. All goals remain self-generated; human input sets budgets, not research objectives.
2. Filter models disabled by the operator, in cooldown, or without adequate RPM/RPD/TPM headroom. Avoid insufficient output capacity.
3. Score each remaining model by how well its quality matches the task, remaining RPD fraction, nominal capacity, optional priority and deterministic tie rotation.
4. Atomically reserve request and estimated tokens under both the model limit and shared project limits, then send HTTPS `generateContent` to Google's fixed hostname.
5. Validate the response using a strict allowlist of four numerical experiment schemas. Invalid/duplicate responses do not authorize side effects.
6. On a provider error, record it, back off the model, and try a different model if `max_attempts_per_cycle` allows; otherwise local or procedural fallback.
7. Persist request status even if no response is received. The next cycle independently generates its own question.

The policy can be `balanced`, `quality`, or `conserve`; no permission changes, model self-modification or paid-tier switching are permitted.

## Security and honest accounting

- Only Gemini's official `generativelanguage.googleapis.com` API is contacted; fixed host, HTTPS, key in request header (not URI), no redirects and capped response bytes.
- Gemma models omit the Gemini-only JSON MIME generation setting and accept a fenced JSON object after strict parsing. No JSON is executed.
- SQLite `BEGIN IMMEDIATE` enforces caps for cooperative processes using the same database. Separate hosts/databases do NOT share quota state. Each request reserves estimated tokens, which is deliberately conservative but is NOT an exact provider token counter.
- RPD follows Pacific day/DST; RPM/TPM follow rolling 60s. The actual API may reject earlier due to other clients, shared project quotas, or provider-side restrictions.
- The software does not inspect the user's billing account or automatically manage Google billing. `free_tier_confirmed` is user attestation, not cost protection.

## Google documentation verified November 9, 2026

- Rate limits and their project scope: https://ai.google.dev/gemini-api/docs/rate-limits
- API model IDs: https://ai.google.dev/gemini-api/docs/models
- Hosted Gemma 4 IDs: https://ai.google.dev/gemma/docs/core/gemma_on_gemini_api
- Gemini API pricing and free tiers: https://ai.google.dev/gemini-api/docs/pricing

## Test coverage

Offline tests cover profile validation, missing credentials, missing billing attestation, simple/complex model routing, per-model RPM/TPM/RPD, shared project RPD, failure counts, `429` fallback, persistent cooldowns, Pacific reset, Gemma JSON behavior, model status, and full autonomous engine integration with a simulated Gemini fleet.


## v0.3.1 token output correction

Per-model `max_output_tokens` represents a ceiling. A separate `task_output_tokens` map
sets `ideation=4096`, `complex_ideation=8192`, `coding=32768`, `deep_research=65536`.
The current ideation-only engine uses the first two budgets. Future coding and research
operations are not yet implemented, and their entries do not activate extra workflows.

Google documentation says `maxOutputTokens` includes thinking tokens. Too-small ceilings
can lead to truncated **or empty** output on thinking models. Prefer controlling
`thinkingLevel` separately if latency is a concern; this prototype does not yet expose that setting.
Refer to https://ai.google.dev/gemini-api/docs/thinking and the model-specific API cards.


## v0.3.2: Output ceilings

All configured Gemini models: 65,536 output tokens. Hosted Gemma 4 26B A4B and 31B: 32,768.
These are provider capacity ceilings. Actual generated output is task-budgeted and subject to the separate local output throttle; input TPM is tracked independently. See README for official documentation and account-specific metadata verification.

## v0.3.3 clarification
Google TPM normally refers to input tokens per minute. `tpm` is now input-only. `project_output_tpm` is an AUTOGENESIS-specific safety reservation, not an API rate-limit field. Model ceilings remain 65,536 Gemini and 32,768 Gemma 4. See `docs/OUTPUT_LIMITS_v033.md`.
