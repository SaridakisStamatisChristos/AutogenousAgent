# Campaign M — durable open-ended research frontier

Status: implementation candidate, pending exact-head CI evidence. The experimental
integration target is `experimental/v3-open-ended-research`; never main. This
is a finite computational research mechanism, not a discovery, uptime or AGI claim.

## Contract and design

| Requirement | Implementation | Required evidence |
|---|---|---|
| M1 finite versioned strata | frontier_spaces.py, frontier.py | independently enumerated small grammar, large finite workloads, canonical malformed inputs |
| M2 fair allocation | Frontier.claim, frontier_worker.py | deterministic trace, continuous admissions, bounded loop and noncooperative worker termination |
| M3 durable progress | m_meta, m_nodes, m_receipts and existing journal | stale leases, duplicate attempts, process crash, tamper, reserve and snapshot tests |
| M4 capability inventory | hardware.py | CPU-only CI, absent Docker fixture, local read-only image inspection; CUDA unauthorized |
| M5 integration | Config, CLI, Autogenesis, Store budget APIs | old defaults, profiles, managed mode, shared quota and journal |
| M6 finite acceptance | test_campaign_m.py, campaign_m_acceptance.py, CI | 1,000 slices across five processes, actual v2.0 migration, all inherited gates |

The four reviewed families enumerate path graph sizes, affine recurrence lengths,
all length-first unary symbolic expressions over +1 and *2, and ordered odd
integer lower-bound scan sizes. These are deliberately narrow contract domains,
not all graphs/programs or universal mathematics. Independent reference paths
are closed-form degree sums, modular exponentiation, reverse affine composition,
and count formulas. Larger sizes do not change historical G/H/J validators.
A singleton nonterminating control is admitted by test instrumentation only.

Each candidate uses full canonical JSON (space/generator/oracle versions and
rank), SHA-256 identity, parent rank, and an independently validated checkpoint.
Full canonical content is unique; hash equality alone does not deduplicate.
Each slice reserves 32 positive abstract fuel units; the committed cost counts
accepted completion receipts including unknowns/timeouts, not CPU seconds.
Dispatch attempts include recovered or interrupted attempts. SQLite integer
storage capacity is a physical bound, not a configured terminal stratum.
There is no claim of unbounded physical storage or counter representation.

### Fairness argument (conditional)

Three of every four durable dispatches use the fair lane. The fourth uses
the heuristic lane: source-family rejection follow-up and near-completion
priority, with deterministic ties. At most one new candidate is admitted per
four dispatches while eligible work is present. Fair selection chooses the
least recent dispatch sequence, then immutable ID. For an eligible node with
last-service ticket s, only finitely many nodes with older/equal tickets
exist at that moment. New arrivals can introduce at most one older ticket
per four dispatches. Each fair dispatch removes one older ticket by advancing
it (or completing the node), so the finite backlog decreases under sustained
service. Therefore every continuously eligible finite node receives another
slice eventually. A node requiring finitely many slices completes if all its
worker attempts and independent checks eventually succeed. Round-robin admission
across space ranks similarly gives every finite rank an admission opportunity.
This assumes continued resource availability, positive service, no permanent
capability outage, no excluded profile rule, no permanent repeated crash, no
operator pause, quotas eventually reset or permit admission, and remaining
physical encoding capacity. It is not unconditional completeness. A loop
never becomes verified and cannot monopolize the fair lane.

### Ownership and recovery

The existing habitat lock provides exclusive controller ownership.
A leased node carries a monotonic fencing ticket and a bounded expiry.
A new exclusive owner reclaims interrupted leases. A completion must match
its exact sealed dispatch. Checkpoint, receipt, state and evidence journal
commit atomically; duplicate exact payloads are idempotent and conflicting
or stale completions fail. Historical evidence is preserved in the same DB
and archive; no deletion/rotation. A bounded page and constant-sized indexed
selection avoid loading the cold frontier into memory. Disk reserve includes
an extra 1 MiB per-slice margin; observed memory below 32 MiB defers dispatch.
Cold records grow with actual admitted work and receipts, not an infinite
materialized queue. Storage exhaustion pauses new work; old state remains
available. No physical guarantee against disk failure or unrelated writers.

Only reviewed CPU kernels run natively or in the supervised local child.
The production supervisor uses a fixed isolated Python entry point, a minimal
child environment (no provider credentials), a timeout/kill/wait path and a
bounded trusted JSON result. The injected test-worker path independently tests
noncooperative termination. Temporary capability/resource failures remain
eligible for retry once resource checks pass; physical integer exhaustion does not. It is not a security sandbox for generated code. All
existing candidate code remains on the original Docker path; M does not add
generated-code execution, tools or provider calls.

### Integration and operator commands

```sh
python -m autogenesis hardware inspect --json
python -m autogenesis --home ./habitat run --open-ended --managed --no-coding --cycles 50
python -m autogenesis --home ./habitat run --open-ended --managed --no-coding --forever
python -m autogenesis --home ./habitat frontier status --limit 20
python -m autogenesis --home ./habitat frontier evidence --limit 20
python -m autogenesis --home ./habitat director frontier --limit 20
python -m autogenesis --home ./habitat frontier pause
python -m autogenesis --home ./habitat frontier resume
python -m autogenesis --home ./habitat audit
python -m autogenesis --home ./habitat archive --destination ./frontier-snapshot
```

Open-ended mode is opt-in. The existing scheduler first drains admitted
legacy work and independently verifies its results; new frontier jobs have
separate typed identities and never enter the fixed-family registry. The
existing day/lifetime budget counts both admissions; previous provider
reservations are never reset. The same operator pause file and portfolio
family allowances apply. Profile mappings: graph → graph_invariants,
recurrence → affine_period, expression → general_invention,
algorithm → sort_benchmark. Existing per-family budget counts include
mapped frontier admissions. Changing a profile restricts future admissions
and does not revoke previously admitted deterministic work. Existing
knowledge/director findings provide optional source-goal provenance and
heuristic priority. The director and frontier CLI share a paged typed evidence view including source-goal provenance. M evidence is separately typed and does not masquerade
as historical director conclusions or scientific novelty. Direct M evidence
consumption for synthesis/proof/novelty is deferred to later campaigns.

### Verification commands

```sh
python -m unittest discover -s tests -v
python -m scripts.campaign_m_acceptance --root /tmp/ag-m-endurance
python -m scripts.campaign_m_acceptance --migration --root /tmp/ag-m-migration
```

The acceptance runner records actual observations (not pre-filled claims):
unique work, dispatch and completion counts, duplicate attempts, throughput,
peak RSS, hot frontier peak, coverage, audit time, database and snapshot
sizes. Five processes reuse one habitat; crash tests kill an actual process
after lease commit and during a transaction. The original v2.0 checkout creates
the migration fixture and separate rollback; neither the original database
nor its immutable snapshot is modified. Exact CI results are the evidence
authority. Hardware/OS portability, real GPU, external providers and multiple
physical hosts are not claimed. No merge to main or release is authorized.
