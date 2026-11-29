> **Newest release, 9 November 2026:** v0.3.3 separates Google input TPM from local output reservations, includes a validated capacity map for nine models, makes 65,536-token deep-research budgets configurable, and adds an offline `model-plan` command. See [docs/OUTPUT_LIMITS_v033.md](docs/OUTPUT_LIMITS_v033.md). The coding/deep-research workflows remain planned, not executed in the current four-lab engine.

# AUTOGENESIS v0.3.3 — Verified Gemini & Gemma Output Ceilings

A **runnable, self-directed but bounded** AI research prototype with an autonomous **Gemini model fleet**. It automatically selects a model for each research decision using estimated task difficulty, model quality, available request/token budgets, cooldowns, and configured routing policy. The proposed research objective is validated against four safe computational laboratories; actual experiments and independent verification run locally. No model-generated shell commands are executed.

## Quick start

Python **3.11+**; standard library only. From the extracted project directory:

```bash
python -m unittest discover -s tests -v
cp config/models.example.json config/models.user.json
```

Edit `config/models.user.json`:

1. Set the nine `models[]` entries' `rpm`, `tpm`, `rpd` to **your current AI Studio limits** (the example was transcribed from the November 8, 2026 conversation; Google can change them).
2. Set `project` to a **stable identifier of your Gemini API project**, which acts as the local quota scope. Leave the same value after restarts. Do not put credentials here.
3. Check that the API project is **not billable** and each enabled model is available on the free API tier. Only then change `free_tier_confirmed` to `true`. This program **cannot verify account billing status or prevent charges on a billable Google project**.
4. Optionally tune `policy`, `routing`, `safety_fraction`, `project_rpm`, `project_tpm`, `project_rpd`, `project_output_tpm` (local output throttle), per-model `quality` (1–5), `priority` (-2..2), `enabled`, and `max_output_tokens`.

Set your API key privately in the terminal (NEVER commit it):

```bash
export GEMINI_API_KEY='YOUR_PRIVATE_KEY'
python -m autogenesis --home habitat model-plan --gemini-config config/models.user.json --task deep_research
python -m autogenesis --home habitat models --gemini-config config/models.user.json
python -m autogenesis --home habitat run --gemini-config config/models.user.json --cycles 15 --interval 60
python -m autogenesis --home habitat status
python -m autogenesis --home habitat audit
```

For continuous independent operation after testing:

```bash
python -m autogenesis --home habitat run \
  --gemini-config config/models.user.json \
  --forever --interval 60 --max-experiments 1000000 \
  --daily-limit 1000
```

**Windows PowerShell:** `$env:GEMINI_API_KEY="YOUR_PRIVATE_KEY"`; replace `cp` with `Copy-Item`. `--home` precedes the command. The program does not require a new human-assigned objective per cycle.

**Gemini + Ollama:** add `--ollama-model YOUR_INSTALLED_MODEL`. `routing: gemini_first` gives Gemini priority and falls back to local model; `routing: local_first` uses local first, with Gemini if unavailable. If neither model works, procedural objective generation continues.

## Per-model configuration (editable JSON)

| Field | Example | Description |
|---|---:|---|
| `rpm` | 15 | Maximum requests per **rolling** minute for that model |
| `tpm` | 250000 | Provider **input** tokens per minute (estimated locally, not an output ceiling) |
| `rpd` | 500 | Requests per Pacific calendar day |
| `quality` | 2 | User-tunable model capability rating, 1–5 |
| `priority` | 0 | Routing bias between -2 and +2 (optional) |
| `enabled` | true | Participate in automatic model selection |
| `max_output_tokens` | 65,536 (Gemini), 32,768 (Gemma 4) | Maximum tokens requested from generation |

Model IDs are actual API endpoint identifiers, not AI Studio display labels. The file includes nine model profiles recovered from the user's screenshot conversation. You can append more model profiles if your account provides access to them. **Gemma 3 is intentionally not preconfigured because the exact account-specific API model ID and limits were not established.**

The example sets `safety_fraction: 0.9`: the router locally uses only 90% of each specified RPM, TPM, and RPD limit. Set to `1.0` if you explicitly prefer full configured limits. `project_*` settings impose an additional shared budget across every model; these are operator-set local limits and are NOT claimed to be your exact Google limits.

Default routing policy is `balanced`: use abundant smaller models for routine work; use higher-quality models for harder or adversarial cases. `quality` favors stronger models, while `conserve` avoids expensive scarce-model decisions. Selection is automatic and makes no additional model call itself.

## Reliability and accounting

- Before **every** Gemini generation the selected model and the project must pass RPD/RPM/TPM checks in a **single SQLite transaction**. All reserved attempts, even failures and interrupted requests, remain charged to local caps.
- Each model has its own persistent cooldown. A `429` triggers 90 seconds of cooldown, while unsupported models can be cooled down longer. Another model is tried within `max_attempts_per_cycle` (default 2). Exhaustion safely falls back to Ollama/procedural generation.
- **RPD resets at midnight `America/Los_Angeles`** (as documented by Google). RPM and TPM are rolling 60-second local caps. The TPM check reserves conservative **input-token estimates only**. A separate optional local `project_output_tpm` reserves requested outputs. Neither is Google’s exact tokenizer or authoritative quota meter.
- Rate limits apply per Google **project**, not API key. This deployment uses one local SQLite store as the quota authority. If you run AUTOGENESIS on multiple computers under one Google project, use one shared coordinator or configure lower caps per machine; separate SQLite databases cannot enforce shared project budgets.
- No credential material is logged, no model output is executed as code, and no automatic paid-tier upgrade occurs. However, local quota limits alone **cannot guarantee $0 charges** if you configured a billed Google API project. To ensure no external billing risk, use an unbilled project or run locally without Gemini.
- The example can be loaded and inspected without a key via the `models` command. Cloud inference requires `GEMINI_API_KEY` and `free_tier_confirmed: true`. **Live API traffic has not been tested** because no key was supplied to this session; integration tests simulate Google responses.

## Scope and limitations

AUTOGENESIS v0.3.3 generates its own goals (within four validated problem families), chooses its model, runs finite experiments, verifies results, records persistent state and creates preprogrammed specialist roles. It is **not** an unrestricted self-improving coding civilization yet. Its offline tests verify program control logic, not model scientific creativity or real API availability. The next phase is a sandboxed coding lab and more general research agenda.

## Files

- `autogenesis/fleet.py`: automatic Gemini model selection and profile parsing.
- `autogenesis/inference.py`: fixed-origin Google REST client, Gemini/Gemma response handling and legacy v0.2 router.
- `autogenesis/store.py`: SQLite event ledger and atomic per-model/per-project quota reservations.
- `autogenesis/engine.py`: continuous autonomous cycles and independent verification.
- `autogenesis/cli.py`: `run`, `models`, `status`, `audit`, `report` commands.
- `config/models.example.json`: complete editable nine-model profile.
- `tests/test_fleet.py`: independent model selection and quota tests.
- `docs/GEMINI_FLEET.md`: technical decision and API reference links.


## v0.3.1 Output Token Correction (historical)

`max_output_tokens` is a **per-model ceiling**, not the requested output size for each call.
`task_output_tokens` sets the allocation for each task category. The current engine executes
`ideation` (4,096) and `complex_ideation` (8,192) calls, automatically selecting the latter for
complexity ≥4. `coding` (32,768) and `deep_research` (65,536) are reserved for planned
future laboratories and are **not presently implemented**. The router takes the minimum of
the per-model ceiling and the current task budget; it then reserves token headroom under
its local quota counters.

`max_output_tokens` for Gemini models may be set up to 65,536, and for hosted
Gemma 4 up to 32,768 (verify via provider model metadata). Requesting the maximum
for every call is usually counterproductive. Larger ceilings can significantly reduce
available per-minute throughput, especially the 16,000-TPM Gemma profiles.

**Note:** Local quota reservation is conservative and not authoritative billing or
provider-side accounting; Google's published TPM usually refers to input tokens,
and this release keeps input TPM and local output reservations separate.

This version fixes two hidden code limits from v0.3: model-profile validation
formerly rejected >4,096 tokens, and GeminiBrain rejected >1,024. It also
raises the bounded HTTP response size to 2MB to allow long model responses.

## v0.3.2 — Provider-verified output limits (9 November 2026)

All seven Gemini fleet model entries have their per-model `max_output_tokens` set to
**65,536**, consistent with Google's official model specifications. Both hosted
Gemma 4 profiles are set to **32,768**, consistent with the Gemini API model
metadata published in a Google AI Developers forum response. These values
represent **model capacity ceilings**, not the output size requested on each call.
The current engine still selects 4,096 or 8,192 for hypothesis generation;
future coding and research tasks retain the configurable 16,384 and 32,768
allocations. The router always uses the minimum of the task allocation and the
model ceiling, and rejects a call if it exceeds local quota reservations.

To verify the actual metadata exposed to *your* API key and project, run:

```bash
export GEMINI_API_KEY='YOUR_PRIVATE_KEY'
python -m autogenesis model-limits --gemini-config config/models.user.json
```

This command performs **one read-only GET request per configured model**,
without generating content. It requires network access and a valid API key.
To rewrite only the local per-model ceilings based on successfully checked
metadata, explicitly append `--sync`. That command writes a `.bak` backup
first and refuses to change the file if any model check fails. It never
changes RPM, TPM, RPD, priorities or task budgets. The output is capped at
family limits supported by this version of AUTOGENESIS. If Google raises
its limits, the software needs its validation guard updated separately.

**Sources:**
- https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite
- https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite
- https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash
- https://ai.google.dev/gemini-api/docs/models/gemini-2.5-flash-lite
- https://ai.google.dev/gemini-api/docs/models/gemini-3-flash-preview
- https://ai.google.dev/gemini-api/docs/models/gemini-3.6-flash
- https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash
- https://discuss.ai.google.dev/t/gemma-3-api-not-working/143737 (Gemma `outputTokenLimit` fields from model metadata)
- https://ai.google.dev/gemini-api/docs/tokens

**Limitations:** Live API metadata checks were not run during packaging
because no Google API credentials were available. Provider metadata checks
do not validate free-tier billing, model availability over time, or actual
completion quality.

## v0.3.3 output-limit architecture (current)

The current official model output ceilings are 65,536 for each of seven configured Gemini models, and the observed Google Gemini API metadata reports 32,768 for each of two Gemma 4 models. `max_output_tokens` is the configured per-model ceiling, never automatically requested for short ideas. The task allocations are `ideation:4096`, `complex_ideation:8192`, `coding:32768`, `deep_research:65536`. The final request is the minimum of the task allocation, configured model ceiling and remaining **local output safety budget**, and is sent as `generationConfig.maxOutputTokens`. The existing autonomous runtime invokes the two ideation budgets only.

Google's model `tpm` rate limit normally counts **input** tokens. The fleet now separately persists `input_reserved_tokens` and `output_reserved_tokens`. `project_output_tpm` is a configurable local throttle, NOT a Google-imposed output TPM. The ledger migrates old v0.3.2 combined reservations to input conservatively; do not delete your habitat DB to force quota resets. The input estimate is derived from prompt UTF-8 bytes plus overhead and might differ from Google's tokenizer. Keep headroom for other clients and provider enforcement.

Run `python -m autogenesis --home habitat model-plan --gemini-config config/models.user.json --task deep_research` to inspect all nine current output allocations without an API key or a live generation call. Run `python -m autogenesis model-limits --gemini-config config/models.user.json` to query model metadata with your API key and `--sync` to update ceilings after valid responses from all configured models (a backup is written). Metadata GET is read-only. Neither command confirms project billing or live inference.

**Important:** Output ceiling and visible text length differ: internal model thinking can consume output budget; generation may end early; and large outputs may need substantially longer timeouts. The Gemini client now auto-scales request timeout up to 240 seconds by requested output ceiling. Gemini 3.8 request parameters omit deprecated sampling controls.

**systemd deployments:** `deploy/autogenesis.service` is an offline-only sandbox with `PrivateNetwork=true`. Use the separately provided `deploy/autogenesis-gemini.service` for outbound Gemini HTTPS, with a protected `/etc/autogenesis/gemini.env` environment file. See `docs/DEPLOYMENT.md`; do not put API keys in the JSON or commit them.
