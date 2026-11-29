# AUTOGENESIS v0.2 — Hybrid Intelligence Router: Technical Contract

## Objective

Preserve unconditional local autonomy while allowing limited external inference only when useful. No single model provider is part of the autonomy contract: the core `CandidateGenerator` always remains operational independently of model availability.

## Routing policy

1. When an Ollama model is configured and its short cooldown permits, request a single structured idea from the local model.
2. If the local response validates, use it as a candidate in the intrinsic scoring frontier. The external cloud is not called.
3. If local inference fails or is absent, evaluate whether a Gemini probe is due. When local is unconfigured, start with one initial probe and repeat at `gemini_probe_every` cycle intervals. On local transport failure, allow a cloud fallback subject to its quota and cooldown.
4. Check the durable SQLite reservation record against: requests per Pacific calendar day, requests per rolling 60 seconds, estimated token reservations in the Pacific day, estimated token reservations in the previous 60 seconds.
5. Commit the reservation **before** any request. If interrupted or uncertain, the attempted call remains counted. That is intentional fail-closed behavior.
6. Send only recent experiment summaries; never include arbitrary workspace files, account credentials, or a shell command.
7. Parse the returned JSON strictly. Only `affine_period`, `modular_permutation`, `prime_gaps`, or `sort_benchmark` are allowed, with bounded integer fields. Failed, invalid, or duplicate proposals do not bypass the heuristic generator.
8. The exact same independent lab validation and verification procedure applies to model-generated and heuristic-generated goals.

## Model transport

**Ollama:** `http://127.0.0.1:11434/api/chat` or another verified loopback origin; JSON format; no redirect; no injected tool APIs.

**Gemini:** `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent`, HTTPS with Python's certificate verification, header `x-goog-api-key`, JSON `generationConfig.responseMimeType=application/json`, maximum output tokens 320, no tools, and bounded response size. Model IDs are strictly validated to prevent path/hostname injection.

API reference: https://ai.google.dev/api/generate-content
Rate-limit documentation: https://ai.google.dev/gemini-api/docs/rate-limits

## The important distinction about costs

The router **cannot** query a reliable Google API billing flag or prove the project is on the free tier. Two opt-ins are required: model ID plus `--gemini-confirmed-free-tier`. The operator must also provide `GEMINI_API_KEY` through an environment variable. These checks reduce accidental calls, but **they are not a guarantee of zero third-party charges**. Where zero external charges are essential, disable Gemini and use Ollama/offline mode.

The stored token counters are **conservative estimates**, not API-account authoritative token usage. Google's actual RPM/TPM/RPD are tier- and model-dependent. The default local caps (40 RPD, 5 RPM, 50k estimated TPD, 10k estimated TPM) are ceilings selected for a cautious prototype, not statements about any Google account's granted quotas.

## Audit trail and failure behavior

`inference_attempts` records: provider, model, request UTC epoch, Pacific-day bucket, preflight reserved token estimate, outcome `reserved`, `success`, or `failed`, and sanitized exception *class*. No keys, response text, or raw prompts are stored in this table. Model accepted/unavailable events are also represented in the hash-linked event ledger, but the inference attempts table is **not itself cryptographically linked**; it is operational quota evidence, not tamper-proof proof of no spending.

A timeout is treated as an attempted call and is not immediately retried. After a failed Gemini request, a cycle-based cooldown reduces repeated failures. The program uses one SQLite writer in one process; multiple simultaneous orchestrators targeting the same habitat are not a supported deployment pattern.

## Requirements to leave the research sandbox

Future autonomous code generation must operate only inside a disposable isolated runtime with hard CPU/memory/time/filesystem/network budgets, reproducible test artifacts, separate reviews, and explicit promotion permissions. Nothing in this release authorizes unrestricted tool execution.
