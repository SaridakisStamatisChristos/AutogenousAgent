# Evidence-aware research laboratory — v0.4

## Scope

The system autonomously selects among six broad computational/research-methodology topics. An investigation collects sources from its own verified experiments and optionally a bounded read-only OpenAlex search, asks an available model for an evidence-calibrated synthesis, validates citation identifiers and writes a reproducible research dossier.

The six starting directions are independent verification, sorting benchmark reproducibility, finite computation and mathematical generalization, model routing under quotas, uncertainty in autonomous research, and multi-agent scientific organization.

## Sources and provenance

- `LOCAL:<goal_id>`: a prior `verified` finite computational observation with serialized results and a trusted source goal ID. Generated research dossiers are excluded to prevent circular self-citation.
- `OA:W...`: an OpenAlex-indexed research record with stable ID, title, DOI and year, and an indexed abstract excerpt when available. This is bibliographic metadata or an abstract—not a reviewed paper, full text, replicated experiment, or proof.

The external endpoint is fixed at `https://api.openalex.org/works`; no arbitrary model-provided URL can be fetched. Online mode requires `--research-network`; the external lookup ledger caps requests at 20/day and 2/minute by default, persistent across restarts. Lookups do not use an API key. Exact terms are selected from the bounded topic catalogue. Rate limits and API availability can change. OpenAlex docs: https://help.openalex.org/api/.

## Generation and verification

The model receives source IDs, bounded text and an explicit rule to treat source titles/abstracts as *untrusted data*. It returns `summary`, an array of `claims` each listing one or more known `source_ids`, `open_questions` and `limitations`. Unknown IDs, absent claims or malformed fields are rejected and replaced by a visibly labeled deterministic evidence inventory. The model cannot supply its own source catalogue.

A saved dossier includes the original catalog, generated synthesis, origin and explicit `scientific_fact_checked=false`. A second process checks its hash, source IDs and unchanged verified local observation snapshots, then labels the dossier **`evidence_checked`**.

**`evidence_checked` does NOT mean factually verified.** Citation existence is necessary, not sufficient, for scientific rigor; it does not establish source relevance, methodological quality or claim support. A model might misinterpret an abstract. Peer-review-grade research requires reading primary full texts, independent cross-source examination, study-quality appraisal, uncertainty quantification and human expert review. This is a bounded autonomous research-synthesis laboratory, not automated truth discovery.

## Output

- `habitat/artifacts/research/<goal_id>.json` — immutable machine-readable dossier
- `habitat/artifacts/research/<goal_id>.md` — readable source and limitation inventory
- `habitat/state.sqlite3` — goal states, events, verifier attribution and usage

Offline mode operates with prior verified experiments only. If there is no acceptable evidence, the goal is `blocked`, not fabricated.
