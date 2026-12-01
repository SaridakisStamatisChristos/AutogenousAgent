# Campaign S — distributed heterogeneous research (v2.7 candidate)

## Contract and evidence gate

| ID | Surface | Acceptance |
|---|---|---|
| S1 | distributed_protocol, distributed_worker, Coordinator, M lease/receipt | bounded canonical RPC; version, exact request digest, mutual TLS and both peer pins; real loopback integration |
| S2 | O profiles, explicit operator policy, fair and heuristic slot selection | actual two-slot local process trial; heterogeneous fixture; exact CPU modular result on TLS worker |
| S3 | M receipts, S dispatch/return events and replay audit | independent oracle, duplicate/conflict, late and expired fences, malformed frames, actual worker/coordinator kill, quota contention |
| S4 | opt-in CLI, managed inventory, bounded status, existing pause/owner/snapshot controls | pause/drain, revoke at next batch, separate-path restore and old R rollback |
| S5 | scripts/campaign_s_acceptance.py and CI | equal-budget measured work, actual process IDs, crash boundary tests, inherited CI and R migration |

All gates remain OPEN pending the exact candidate CI. Physical multi-host and CUDA
qualification require actual separately authorized machines/devices; loopback
TLS and heterogeneous fixtures do not establish those claims. No production
distributed-readiness or speedup claim is made from the implementation.

### Architectural choices and trust boundaries

There is still one exclusive habitat owner and one authoritative SQLite journal,
M admission policy, lease fence, receipt and quota ledger. Workers receive only
finite reviewed M work slices (graph, recurrence, expression, algorithm and
loop-control) or the reviewed O modular kernel. N/P scheduling tokens and actual
program/proof research, Q approvals, R corpus and all provider requests remain
on the coordinator. Generated code is never shipped for native execution; the
existing Docker-only path and O pinned compiled/GPU worker policies remain
unchanged. No network is used by S without explicit operator inventory.

The coordinator admits at most the configured 1–8 concurrent slices, also
limited by M pending/experiment quotas, actual CPU affinity/cgroup budget,
memory and disk observations. A remote endpoint is one slot. O work drains
ordinary local/remote work first, and runs alone because its inner worker
pool has its own bounds. Local child process count is capped; coordinator
CPU overhead remains in the same machine budget and is not a real-time
scheduler guarantee. Readiness is an advisory observation, refreshed at most
every ten seconds between bounded batches. Fair lane uses least recently
served eligible workers; heuristic lane uses observed wall cost plus measured
hello round-trip time. No remote inventory can grant a new GPU/toolchain
permission. Hardware dispatch pins the existing exact O policy including
device and image. Only an endpoint explicitly granted hardware work and
configured locally with that same policy is eligible. CUDA-only work is not
sent to an endpoint without the configured visible device. O still requires
actual isolated device smoke, resource plan and independent direct CPU oracle
before verification. A separate GPU UUID requires a separately reviewed
coordinator policy; S does not auto-provision or pool arbitrary GPUs.

TLS binds the configured numeric IP SAN and CA trust, exact pinned server
certificate, exact pinned coordinator client certificate, version, worker ID
and random request nonce via the request hash. There is no unauthenticated
transport, shell, arbitrary file transfer, generated executable, provider
credential, model endpoint or database path in worker messages. Results are
bounded inline content-addressed records; receipt and exact result digest
are sealed in the coordinator journal. O records include existing exact
output and telemetry contracts. Workers are owner-controlled, reviewed code,
not an attested hostile-machine execution environment: reported physical
telemetry cannot prove an untrusted machine actually used hardware. All
mathematical outcomes are checked by the coordinator. O CPU verification
is an independent backend check; S does not claim independent external
laboratory attestation or novel discoveries.

### Local and remote operations

Default fixed and open-ended CLI behavior is unchanged. For opt-in local batches:

    python -m autogenesis --home habitat run --open-ended --distributed-workers 2 --managed --no-coding --cycles 20 --interval 0
    python -m autogenesis --home habitat distributed status --limit 20
    python -m autogenesis --home habitat audit

One cycle in S mode is a bounded batch, not necessarily one slice. For exact
comparisons use the acceptance script's explicit slice budget. Managed heartbeat
adds a bounded worker inventory and measured recent wall cost when S is enabled.
The status command exposes historical sealed routing, outcomes, queue depth,
inflight leases, per-worker aggregate observed wall cost and incomplete/refuted
counts. These are elapsed observations, not measured per-process CPU/GPU
utilization.

Remote use requires operator-provisioned certificates with a reviewed private CA,
a server certificate with the endpoint IP in its subjectAltName, a coordinator
client certificate, and explicit SHA-256 DER certificate pins in both directions.
Keep all TLS keys and operator inventory outside the habitat and its archives.
Run the worker using a dedicated account with no model keys, no access to the
coordinator habitat or provider credentials, and a dedicated scratch directory.
Allow the port only on the owner-controlled network. No remote discovery or
installation is performed. Example on an operator-controlled worker:

    python -m autogenesis.distributed_worker --identity lab-node --bind 192.0.2.20 --port 9443 --scratch /srv/autogenesis-worker --ca /etc/autogenesis/ca.pem --cert /etc/autogenesis/worker.pem --key /etc/autogenesis/worker.key --coordinator-pin COORDINATOR_DER_SHA256

The address is documentation-only; use your actual private network IP.
An optional --hardware-policy points to a locally reviewed JSON object matching
the O Policy fields exactly. Without it, this endpoint is CPU M-only.

Example inventory (operator replaces every placeholder):

    {
      "version": 1,
      "ca": "ca.pem",
      "cert": "coordinator.pem",
      "key": "coordinator.key",
      "workers": [
        {"worker":"lab-node","host":"192.0.2.20","port":9443,
         "pin":"WORKER_DER_SHA256","hardware":false}
      ]
    }

Use absolute or inventory-relative TLS paths; the pin must be 64 lowercase
hexadecimal characters. A certificate pin is SHA-256 over DER bytes, e.g.
openssl x509 -in worker.pem -outform DER | openssl dgst -sha256.
Then run on the coordinator:

    python -m autogenesis --home habitat run --open-ended --distributed-workers 2 --distributed-config /etc/autogenesis/workers.json --managed --no-coding --forever

The same package release is required on both ends. Wrong pins, stale/reordered
messages, mixed versions, malformed or oversized frames fail closed. Worker
loss cannot create a receipt. A remote CPU timeout is charged as an incomplete
bounded attempt; a missing O record interrupts its lease without inventing
hardware evidence. A retry uses a new fence. A lost remote node cools down
and local research continues. There is no automatic generated-code host
fallback or duplicate provider budget. Exact duplicate completions are
idempotent and conflicting duplicates rejected.

Pause admissions with the existing frontier pause command; managed shutdown
drains the current bounded batch, then releases exclusive ownership.
Remove/revoke a node in the operator inventory (replace atomically); no new
work is sent after the next inventory read. Terminate the worker process and
remove network access for immediate revocation. Already admitted finite work
may run to its bound but a stale result cannot commit. Archive only after
the coordinator is stopped; restore into a separate path. A crashed owner
recovers old leases without rewriting sealed history. A v2.6 rollback uses
the original pre-upgrade snapshot in a separate path, not a destructive
downgrade of a live S habitat.

### Reproduce

    python -m unittest discover -s tests -p test_campaign_s.py -v
    python -m scripts.campaign_s_acceptance --mode benchmark --root /tmp/s-benchmark
    python -m scripts.campaign_s_acceptance --mode crash --root /tmp/s-crash
    python -m scripts.campaign_s_acceptance --mode migration --root /tmp/s-migration

The benchmark requires two usable CPU slots and tests three repetitions of
identical fixed finite tasks plus equal-budget integrated scheduling. It reports
raw wall observations, oracle equality, per-arm process counts, audit cost,
queue growth and database size. The integrated candidate sequence may differ
because parallel admission changes the eligible frontier; do not treat it as
identical candidate coverage. TLS loopback is not a physical two-host trial.

## Integration closure

PR #23 merged at f8b8e98742e3a6a7d6e6190b64bd336e6005284e. Exact pre-merge CI [46596949765](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46596949765) and post-merge CI [46605404817](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46605404817) both passed 19/19. Physical separate-machine and CUDA validation remain unverified. Campaign T builds on this exact experimental baseline; main was not merged.
