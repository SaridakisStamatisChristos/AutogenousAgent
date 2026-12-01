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

## Operator workflow

Use the stopped-owner CLI with an explicitly licensed UTF-8 manifest. The
test corpus at examples/literature/cc0-corpus.json consists of synthetic
documents, not real papers. Each document is a single ingest manifest.
Publication date is null when unknown; edition, retrieval date, author and
license are explicit. Source identity prefers normalized DOI, then OpenAlex
ID, then operator-local ID. Different DOI/OA aliases cannot silently merge
histories. A revision must name the exact latest digest, retain existing
aliases and change edition or retraction state. All older content remains
available for exact historical citation; current retrieval excludes old and
retracted revisions. Source, assertion, search, opportunity and review
events are replayed under the existing sealed journal. Bounded caps: 128
identities, 256 revisions, 256 searches, 256 annotations, 256 opportunities,
256 reviews and 128 network reservations. Maximum 2048 R events.
No automatic deletion or authority expansion.

```sh
python -m autogenesis --home habitat literature ingest --source source.json
python -m autogenesis --home habitat literature import-i --id OLD_I_DIGEST
python -m autogenesis --home habitat literature search --query "polynomial identity"
python -m autogenesis --home habitat literature cite --id SOURCE_DIGEST --first 1 --last 1
python -m autogenesis --home habitat run --open-ended --mathematical-discovery --literature-research --managed --no-coding --cycles 100 --interval 0
python -m autogenesis --home habitat literature list --kind opportunities
python -m autogenesis --home habitat literature assess --seq OPPORTUNITY_SEQ --source review.json
python -m autogenesis --home habitat literature lookup --topic 0 --allow-network
python -m autogenesis --home habitat audit
```

The retrieval baseline is title-only exact token overlap. The new policy
weights title and body overlap and adds bounded, reviewed method equivalence
groups. It is not a semantic search engine. Exact line excerpts are structurally
verified; typed assertion annotations are operator-provided claims with no
semantic validation. Source or annotation changes invalidate current novelty
assessments without rewriting history. Opposing annotations on the same
typed entity produce a conflict-reconciliation opportunity. A result must
be linked to an earlier checked P/N/O/Q record. The proposal pins the checked
record payload and original mathematical or computational contract (statement,
obligations, candidate, workload or reviewed DAG scope as applicable). It
contains a bounded reviewed replication protocol, independent baseline/test,
objective, source citations and explicit preconditions. For O modular results,
the baseline is the identical direct-product oracle, not a fictional empirical
simulation. Follow-up proposals are inert
and never grant execution approval. No search hit is automatically promoted
to prior art or novelty.

The separate novelty states are unchecked, prior_art_found, possibly_novel
and novelty_supported. The last three are local operator attestations, not
engine-certified scientific results. The strongest state additionally requires
at least two distinct documented databases, two queries and two active licensed
text sources, explicit search dates, limitations and assessment; unresolved
contradictory annotations block it. No completeness or expertise claim follows
from this structure. The computational correctness state remains independent.

R reuses the existing fixed OpenAlex metadata endpoint (no new provider).
Explicit local CLI opt-in only, shared provider reservations before I/O, R cap
10/day and 2/minute, one bounded request per reservation; no automatic retry,
credentials or network authority from a model. Historical R reservations and
results bind the exact shared quota reservation identity and its row digest;
interrupted requests are marked interrupted on the next lookup. A crash between
reservation and journal append still consumes quota and cannot cause an automatic retry. Abstracts from the provider are not stored as licensed text; the
metadata result has no semantic validation. Provider rate limits, offline
failure and malformed data are tested via controlled transport. Live provider
qualification is UNVERIFIED unless actual reviewed credentials/connectivity
are available. No credentials were supplied to this campaign.

R5: paired fixed top-3 retrieval with manually labeled synthetic held-out
topics and independent line/hash validation; real checked Q canary followed by
a running R opportunity, snapshot replay, actual Q checkout migration with old
I source import, P/N/O records, Q replay, historical quota/artefact preservation
and separate-path rollback. Because Q approval binds the bytes of store.py,
R audit integration intentionally invalidates the live readiness of old Q
approvals. Old approval payloads and retired replay remain exact; no activation
authority is transferred. The migration gate requires that readiness transition
and exact equality of every other catalog field. Results belong to exact CI artifacts; no claim of
external retrieval quality or scientific novelty follows from the synthetic corpus.
