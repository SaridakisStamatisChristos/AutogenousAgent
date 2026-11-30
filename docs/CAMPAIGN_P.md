# Campaign P — open-ended mathematics and checked evidence (v2.4)

Contract ledger (candidate; actual CI evidence required):

| ID | Hard contract | Acceptance |
|---|---|---|
| P1 | Versioned universal typed statements, exact semantics, capture avoidance, lazy rank identity | Independent evaluator, malformed AST, binding, literal/degree limits |
| P2 | Finite search, modular filtering, exact minimized counterexamples | Independent witness replay and exhaustive small-domain comparison |
| P3 | Proof-producing route with trusted checker | Explicit polynomial, induction and finite certificates; hostile mutations, resource limits |
| P4 | Checked lemma reuse and proof strategy search | Strict earlier dependency DAG, context/type matching, no cycles, durable fair frontier |
| P5 | Evidence closure | matched finite budgets, outcomes by class, actual O migration/restore/rollback, inherited gates |

Assumptions: a narrow exact fragment is sufficient for the first proof route; general
SMT/SAT/Lean are optional, not provisioned by this campaign. No external
solver assertion is accepted as proof. No provider, network, generated executable,
arbitrary axiom or deployment authority is added. Existing J symbolic research
remains unchanged; P extends the expression syntax under a new versioned contract.

## Mathematical contract

Statements are canonical JSON objects:

```json
{"version":1,"quantifier":"forall","binders":[{"kind":"int"}],"assumptions":[],"conclusion":{"op":"eq","args":[{"op":"var","index":0},{"op":"var","index":0}]}}
```

All variables are de Bruijn slots, most recently bound first. The list of
outer binders is in slot order (slot 0 first); introducing the local sum
binder shifts every outer slot by one. Substitution shifts replacement
free variables under binders; it never captures them. The quantified
statement means the conjunction of assumptions implies its conclusion.
False premises are recorded as vacuous, not counterexamples. Evaluation
resource exhaustion is unknown, not false or vacuous truth.

Domains: integers, rationals (canonical reduced numerator/denominator),
naturals including zero, finite integer intervals, finite rational grids
of numerator intervals over a positive fixed denominator, all subsets of
a finite labeled universe, all simple labeled undirected graphs on a fixed
vertex set. Sets/graphs use nonnegative bitmasks; graph edges are ordered
lexicographically (a,b), a<b. Types cannot coerce a set/graph/bool to a
number. Numeric operators are exact add/sub/mul, division only by a
nonzero rational literal, bounded nonnegative integer powers, and finite
sum from i=1 to max(0,n). The zero-th power is 1. Relations are eq/le/lt.
Set card/complement and graph edge/degree sum are reviewed metrics.

Literal reduction and premise ordering are semantics-preserving; operand
order is preserved, rather than deduplicating by unproved equivalence.
Binding and field validation reject unknown operators, executable data,
invalid scope and variable divisors. No floating-point proof arithmetic.
Default limits: 160 AST nodes, depth 24, 3 outer binders, 4 premises,
128-bit literals, 4096-bit evaluation results, exponent/degree 64,
64 assignment cases, 32768 evaluator operations, 256 sum iterations,
4096 polynomial terms and 40000 algebraic work units per normalization.
All limits are physical execution constraints, not restrictions on the
mathematical universe of an unbounded checked statement.

## Search and certificates

The rank family generates 12 conjecture shapes per stratum with increasing
integer coefficient magnitude and increasing polynomial degree. It includes
true and false algebraic identities, rational identities, natural sums,
finite graph and set questions, inequalities outside the proof fragment,
larger finite domains and resource-limited controls. Physical rank is a
bounded SQLite integer; no artificial terminal stratum before that bound.
The grammar is deliberately narrow; it is not an enumeration of all mathematics.

Finite evaluation uses a deterministic diagonal ordering of domain
assignments, up to 64 per candidate; no random seeds are needed. Integer
polynomial equality is screened modulo 101,103,107; mismatching residues
select the independent exact witness path, while matching residues never
establish equality. The witness is the first exact false assignment in the
ordered prefix, marked minimized only if no earlier case was unknown.
For finite graphs the numeric mask order is not claimed to minimize edge
count. For unbounded domains this is a bounded counterexample search, not
a global minimum over all assignments.

The inert certificate schema binds the exact statement digest, checker
version, reviewed rule, dependencies and payload. The producer uses sparse
polynomial convolution; the checker independently expands signed
monomials and aggregates exact coefficients. Each check is bounded and
rejects malformed or incomplete proof. Five checked rules:

- **ring:** both polynomial sides reduce to the same exact monomial form;
  valid over all numeric quantified domains where the certificate is used.
- **induction:** for naturals, sum(i=1..n,f(i))=g(n), where f depends only
  on the local index and is polynomial. Check g(0)=0 and
  g(n+1)-g(n)=f(n+1) independently over Q. Ordinary induction proves the
  full unbounded natural-number statement.
- **premise:** exact conclusion occurs in the normalized assumptions.
- **finite:** enumerate the complete explicit finite domain (only when
  within the assignment budget), independently evaluate every implication
  and check the exact count and digest of all rows.
- **bridge:** reuse a previously checked equality with identical binders,
  premises and left-hand side, independently prove its right-hand side
  equals the new right-hand side, then apply transitivity.

No axiom/admit/placeholder rule, no variable division, no arbitrary code,
no external solver claims. The checker recursively validates an acyclic
bounded dependency closure with exact statement and certificate digests.
The durable v1 strategy reuses only earlier committed root theorems with
identical context and matching left-hand side, at most eight candidates.
A bridge proof depends on one such root; no cyclic, forward or self
dependency. The standalone proof bundle includes exactly the used root
dependency. A proof artifact is mathematical data, not a proof script.
Optional Lean/SMT/SAT are not provisioned (not required by the handoff);
there is no path that executes arbitrary proof code on the host.

| Research state | Meaning |
|---|---|
| refuted | independently validated exact counterexample |
| finite_surviving | tested prefix contains no refutation; no checked proof |
| finite_verified | full explicit finite domain checked by finite certificate |
| proved | unbounded statement checked using an applicable exact rule |
| unknown | evaluation or checker resource exhaustion or rejected candidate certificate |

A frontier node marked verified means the research *work* completed; its
mathematical outcome remains separately typed. No conversion of previous
J finite evidence or N/O task verification into theorem status.

## Durable operation and verification

The p_conjecture space shares the general_invention experiment quota.
Campaign M's 75% fair / 25% heuristic lanes and existing lease protocol
remain intact. A plan seals rank, exact canonical statement, obligations,
policy and earlier lemma references at admission; its outcome, proof and
receipt are committed atomically. Audit replays plan identity, independent
witnesses, proof checker, tactic outcomes, dependency provenance and
receipt fence, and rejects detached or duplicate rows. Statement identity
is uniquely indexed, no queue proportional to a theoretical infinite
space. Existing M/N/O behavior remains unchanged when P is disabled.
Journal growth is proportional to actual research records, with bounded
page reads. Historical audit replays all records; this is not constant-time.

```sh
python -m autogenesis math investigate --rank 4
python -m autogenesis --home ./habitat run --open-ended --mathematical-discovery --managed --no-coding --cycles 100 --interval 0
python -m autogenesis --home ./habitat math records --limit 20
python -m autogenesis --home ./habitat math records --state proved
python -m autogenesis --home ./habitat math show --node ACTUAL_NODE
python -m autogenesis --home ./habitat math certificate --node ACTUAL_NODE > proof.json
python -m autogenesis math check --source proof.json
python -m autogenesis --home ./habitat audit
```

For the fixed policy add `--proof-policy fixed_v1` (ring for unbounded,
finite exhaustion for finite domains). Adaptive policy tries checked
premise, compatible earlier lemma, induction and ring tactics in a
deterministic order, within the same three-attempt ceiling. Matched
comparison uses 36 generated statements and identical assignment and
tactic ceilings; report actual consumed work, not assumed equal consumption.
No claim of speedup or general superiority. Raw evidence includes exact
statement IDs, tested inputs, observations, proof attempts, certificates,
checker version and timing. No famous open problem or novelty is claimed.

P acceptance also runs actual process restarts, SIGTERM lease interruption,
SIGKILL during proof journal commit, standalone certificate checking and
tamper rejection, archive/restore, actual old O checkout migration with
N/O artifacts and an actual historical J symbolic goal, separate-path old
runtime rollback, installed-wheel CLI and all inherited CI gates. No
promotion to main, deployment or release authority.

## Inherited readiness repair

The recurring N/O CI failures were localized by failure-only Docker diagnostics
and retained unsuccessful benchmark records to a cold toolchain version-probe
timeout. The bounded probe allowance is 20 seconds rather than 8; generated
program execution and actual compiled kernel timeouts, resource and isolation
limits, and exact acceptance checks are unchanged. This is a startup tolerance
change, not a proof or performance threshold change. The original failures
remain in CI history; the precise cause of slow container startup is unknown.
