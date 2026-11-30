# Campaign N — v2.2 evolutionary and enumerative program synthesis

Status: implementation candidate; evidence closure requires the exact-head CI
and merge tree. Experimental branch only. No deployment or main merge.

## Contract matrix

| Requirement | Implementation | Acceptance evidence |
|---|---|---|
| N1 typed, pure, versioned IR | synthesis_ir.py, synthesis_search.py | generic exact rational/map functions; strict typing, overflow, finite recursion and independent grammar exhaustion |
| N2 size-first and evolutionary synthesis | synthesis_search.py | independently enumerated small grammar, actual composed candidates, ancestry/operator versions, reserved fair enumeration |
| N3 independent task validation | synthesis_verify.py | independent sorted/interval/BFS/DP references; disjoint partitions; all failing cases and minimized witnesses; frozen selection and replay |
| N4 isolated compilation and reusable source | synthesis_lower.py, synthesis_backend.py, synthesis_artifacts.py | actual pinned Python and C++17 Docker outputs, absent/failed compiler, fresh replay, tamper and snapshot tests |
| N5 persistent learning and archive | synthesis_store.py, frontier.py, synthesis_cli.py | sealed prior, same-domain discovery reuse, exact nondominance per descriptor, shared quota and policy restart |
| N6 evidence closure | test_campaign_n.py, campaign_n_acceptance.py, CI | at least three synthesized domains, matched policy comparison, real crashes, actual M migration and rollback, all inherited gates |

## Semantics

Version 1 has a closed typed expression language: integer, exact rational,
boolean, immutable integer array, integer pair, finite sorted integer map,
binary adjacency matrix; explicit lexical slots; lazy conditional; local
binding; structural fold and decreasing-count recursion (trampolined);
checked arithmetic, indexing and collection bounds. No candidate text is
executed. Unknown operators, invalid scopes, malformed graphs, type confusion
(including booleans impersonating integers), noncanonical fractions, invalid
divisors and overflow fail closed. Evaluation limits include AST nodes/depth,
integer magnitude, collection length, output encoding, loop count and
positive fuel per evaluated node and iteration. Finite bounded exact results
are not general proofs. Resource exhaustion is unknown, not refutation.

The initial task signatures are sorting, inclusive range count, undirected
graph shortest path (unreachable = -1), and 0/1 knapsack. Generic versioned
functions additionally expose rational and map IR semantics. The compiled
subset intentionally covers integer task programs, not arbitrary rational
or map lowerings; unsupported operators are explicit errors. Rust is not
required or claimed.

The size-first grammar enumerates finite predicate trees with comparison
leaves (slot pairs or a declared signed literal alphabet), unary NOT and
binary AND/OR. Larger strata increase both possible AST sizes and literal bit
length. Within a stratum, rank unranking uses exact combinatorial cardinality;
fold versus structural recursion variants remain distinct. The finite
physical 63-bit frontier rank and reviewed IR limits are explicit. This is
not an enumeration of every possible program or general recursion language.

Each program is constructed by placing a typed synthesized predicate into a
structural task scaffold; the nested loops, lexical bindings and accumulator
types are explicit IR, not executable templates selected from J. Graph
relaxation is structurally distinct from J's BFS. The evolutionary policy
constructs new boolean subtrees by typed crossover and structural fold
mutation, ranking them using discovery-only failing inputs and local truth
obligations. Each project evaluates its own fair rank and a total of 12
distinct complete program candidates. Digest collisions fail closed on
different full canonical encodings. Every project records all discovery
results, validation for survivors, parent candidate IDs, operator version,
structural descriptor and regime hypothesis.

Training and validation use fixed separate deterministic cases, allowing
comparable abstract-fuel costs in the persistent archive. Selection is frozen
by a digest before holdout/replication cases are constructed; those phases
have independently derived seeds and full-content disjointness within a
project. No holdout result is used to update the next discovery policy.
Counterexamples carry original input, expected and actual output, state,
reason and deterministic minimized witness. The independent oracles are
Python sorted, direct range membership count, BFS, and capacity DP.
J binary bounds, BFS and subset enumeration run on identical compatible
cases; J operation units and IR fuel differ and are never divided into a
fabricated speedup. Measured wall time is separately labeled.

## Persistent integration

`--program-synthesis` requires `--open-ended`. The four new N search spaces
are additional to M; M defaults and serialized v1 contracts remain unchanged.
Each admitted N node is a finite 12-candidate project, sharing M's daily,
lifetime, profile and pending-task limits. A plan event seals its rank, policy,
and most recent compatible discovery-only training winner before work.
The M receipt is a scheduling-completion token, not a proof of candidate
correctness. The N record contains the actual independent outcome; it is
committed atomically with the M receipt and audited for exact replay.
Interrupted plans recover through M's fenced leases. New admissions can use
either reviewed policy without rewriting a previously admitted plan.

Archive pages derive exact nondominance over comparable training/validation
fuel and AST size within domain and structural descriptor. All negative and
dominated evidence remains in the journal. A typed motif records the
operator set, predicate, input types and scoped finite oracle agreement.
No motif or learned priority changes authority, proof rules or verifiers.
Full audit deterministically replays N projects; its cost grows with
history and is not a constant-time guarantee. Profile mappings are
n_sort → sort_benchmark, n_range → general_invention,
n_graph → graph_invariants, n_knapsack → knapsack. Optional model proposals
are not enabled by N; procedural synthesis requires no model or new quotas.

## Isolation and artifact authority

Only reviewed IR interpretation runs in the coordinator. Generated source is
never executed natively. An explicit operator export supplies two exact
locally pre-provisioned immutable Docker image IDs. Both images are inspected
locally, never pulled by the adapter. Python and C++ compile/run in a
read-only, network-disabled, non-root container with dropped capabilities,
bounded process count, CPU, memory, writable temporary filesystem and
compiler/runtime timeout. Only fixed source and public cases are mounted,
not the oracle, database, provider credentials or other hidden cases.
Toolchain version, immutable image ID, exact flags, source and input digests,
observed outputs, independent oracle evidence, and measured coordinator wall
time are sealed. Candidate outputs cannot supply timing or authority.
Compiler absence/failure cannot become verified or fall back to host.
The real CI job provisions reviewed Python/GCC images, resolves exact local
IDs, and executes using those IDs with pull disabled.

Successful backend evidence commits before atomic publication of a complete
content-addressed source bundle. Repeat export adopts a complete orphan only
if every byte matches the sealed evidence. Source, IR, completed regression
inputs/expected outputs, versioned contract, checksums and resource limits
are retained. The artifact has no deployment authority; replay requires
explicit fresh seed and the exact original local backend IDs. Archive/restore
checks all sealed artifacts. No claim of actual GPU, Rust, universal
correctness, scientific novelty, SOTA or speed superiority.

## Operator commands

```sh
python -m autogenesis --home ./habitat run --open-ended --program-synthesis --managed --no-coding --cycles 12
python -m autogenesis --home ./habitat synthesis records --limit 20
python -m autogenesis --home ./habitat synthesis archive --domain range
python -m autogenesis --home ./habitat synthesis show --node 6
python -m autogenesis --home ./habitat synthesis replay --node 6
# Select a verified node from records; supply actual locally pre-pulled IDs.
python -m autogenesis --home ./habitat synthesis export --node 6 --python-image sha256:PYTHON_ID --cpp-image sha256:CPP_ID
python -m autogenesis --home ./habitat synthesis artifact --address CONTENT_ADDRESS
python -m autogenesis --home ./habitat synthesis replay-artifact --address CONTENT_ADDRESS --seed 987654321
python -m autogenesis --home ./habitat audit
```

The node and address placeholders are examples, not assumed available
artifacts. A stopped-owner lock guards inspection, export and replay.

## Evidence commands

```sh
python -m unittest discover -s tests -v
python -m scripts.campaign_n_acceptance --mode comparison --root /tmp/n-comparison
python -m scripts.campaign_n_acceptance --mode crash --root /tmp/n-crash
python -m scripts.campaign_n_acceptance --mode migration --root /tmp/n-migration
python -m scripts.campaign_n_acceptance --mode docker --root /tmp/n-docker --python-image LOCAL_ID --cpp-image LOCAL_ID
```

The acceptance runner produces measured project states, candidate state
counts, diversity, counterexamples, matched-budget comparison, backend
observations, compiler metadata, process RSS, actual SIGTERM/SIGKILL recovery,
and migration from the pinned M executable. Finite benchmarks do not prove
unbounded physical operation. Exact CI/job/artifact links, rather than
pre-filled numbers, govern closure.
