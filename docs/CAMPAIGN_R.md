# Campaign R — literature and novelty assessment (v2.6)

R7 requirement ledger, initially OPEN until exact-head acceptance.

| Contract | Implementation surface | Required evidence |
|---|---|---|
| R1 | literature_corpus, literature ledger | strict licensed ingestion, DOI aliases, revision/retraction, exact citation replay |
| R2 | existing reviewed OpenAlex adapter with separate R scope | offline, durable reservation, capped response, malformed/rate-limit tests; live only if provisioned |
| R3 | typed source, assertion, search and novelty records | distinction between citation integrity, computational correctness and external semantic review; stale evidence rejection |
| R4 | evidence-driven deterministic follow-ups | verified source and corpus lineage, no automatic executable authority, contradiction/revision handling |
| R5 | test corpus, paired retrieval benchmark, migration and restore | independent relevance labels, exact attribution, old Q and I evidence, all inherited gates |

Decisions: no new external provider, no automatic full-text download, no PDF parser or
model-generated evidence acceptance. Accept operator-provided licensed UTF-8 manifest
content (metadata, abstract or full text), bounded at 64 KiB per revision. License claims
are operator attestations. No claim of scientific novelty is made by lexical matching.
A supported novelty state requires separately attested human prior-art review; the
engine itself cannot establish it from search misses. All data is inert. Network access
is explicitly operator-triggered, never automatic from corpus content or a model.
