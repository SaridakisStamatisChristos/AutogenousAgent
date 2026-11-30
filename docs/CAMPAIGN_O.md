# Campaign O — v2.3 hardware-adaptive execution

Status: implementation candidate; evidence closure requires exact-head CI and
merge tree. CPU-complete acceptance is mandatory; physical CUDA qualification
is a separate conditional gate and is **UNVERIFIED** until an actual authorized
device runs the reviewed kernel. No deployment, no merge to main.

## Requirement ledger

| Requirement | Implementation | Evidence gate |
|---|---|---|
| O1 local capability discovery | hardware_profile.py, hardware_backend.py | real profile; strict bounded probes; no GPU inferred from PCI/driver/compiler; cache TTL and fault invalidation |
| O2 policy and reviewed registry | hardware_backend.py, hardware_evidence.py | deterministic selection, explicit permission, pinned image, one UUID, real smoke, no host downgrade |
| O3 native CPU and isolated compiled worker | hardware_kernels.py, hardware_backend.py | actual native x86-64/ARM where runner available, bounded process fan-out, real C++17 Docker parity |
| O4 optional CUDA | hardware_kernels.py, hardware_backend.py | reviewed fixed source, single-device isolated adapter, real smoke and CPU oracle required; physical execution unverified absent authorized GPU |
| O5 resource-aware scheduling and benchmark | hardware_cli.py, frontier.py, hardware_evidence.py | worker cap, storage/headroom, cooldown, shared quota, exact policy seals, timing and memory telemetry |
| O6 verification | test_campaign_o.py, campaign_o_acceptance.py, CI | real CPU-only gates, hostile fixtures, SIGTERM/SIGKILL, actual N migration/rollback, installed wheel and inherited gates |

## Workload and semantics

ABI `autogenesis.modular_blocks.v1`: for each integer index i in a finite
interval, test ((a*i+b) mod 65521) < threshold and return counts for
consecutive blocks of up to 1024 indices. Start and end are bounded to the
unsigned 32-bit index domain, n is 1..262144, a and b are 0..65520, threshold
is 0..65521. Exact 64-bit multiplication cannot overflow within these limits.
The independent oracle computes direct modular products; the native CPU and
C++ implementations use the equivalent modular recurrence, and CUDA evaluates
direct products in parallel with a reviewed shared-memory reduction.
Every block count is checked, not just an aggregate. Partial final blocks and
extreme indices are tested. This is one representative reviewed workload,
not a compiler for arbitrary generated GPU code. Rust and other accelerator
adapters are out of scope (no justified requirement or physical evidence).

The immutable backend registry records ABI, numeric semantics, fixed source
hash for compiled backends, fixed flags, isolation, requirements, build,
execute and verification hook labels and resource cost model. CPU uses
standard-library Python; no dependency or GPU needed. Large tasks may use up
to four reviewed subprocesses with sanitized environment, bounded inputs and
timeout, supervised by threads. No ISA-specific instructions are emitted;
portable scalar fallback is always available for the trusted workload.
Optional C++ compilation and execution occurs only in a local pinned isolated
GCC container. Generated N programs still follow N's original Docker path.

## Hardware authority and selection

MachineProfile observes CPU architecture, logical cores, affinity, effective
CPU quota, visible cgroup ancestors, effective memory limit/headroom, disk
free, intersected reported vector ISA (informational), NVIDIA driver and
GPU UUID/total/free memory, host compiler observation and Docker CLI.
Missing or malformed observation is not readiness. Nonstandard cgroup mounts
and unavailable OS telemetry may limit observation; compiled workers fail
closed on missing memory headroom. Unknown native CPU memory uses one
conservative bounded worker. No hardware inventory is sent to a provider.

BackendCapability separately records host observation, operator permission,
immutable local image inspection, isolated worker UUID visibility, compiler
version, actual smoke output, driver/runtime and verification state. A real
CUDA smoke must compile and execute a small exact workload and independently
agree with the CPU oracle. The CUDA runtime must report exactly one device
and its UUID must equal the authorized physical UUID; a separate isolated
NVIDIA inventory must agree. Cache is process-local (60-second TTL), keyed
by policy, driver/device and resource classes; device/runtime failures
invalidate it. No persisted authorization, automatic pulls, driver installs,
remote Docker or broad device access.

| Policy/environment | Behavior |
|---|---|
| auto, absent/unqualified GPU | reviewed portable CPU (or explicitly requested pinned C++); no CUDA compile/run if no observed authorized device |
| cpu | CPU only, optional pinned C++; no CUDA authorization |
| cuda, no ready authorized device | explicit capability/resource-unavailable, no silent host execution |
| auto, qualified GPU, n below 131072 | CPU; conservative static dispatch threshold, not a measured speed claim |
| auto/cuda, ready device and eligible batch | isolated CUDA, exact independent verification |
| CUDA dispatch failure | retain incident; invalidate cache; fallback only when explicitly declared with separate pinned isolated C++ image |
| C++ failure | unavailable/unknown; no native fallback |

Compiled containers are read-only, nonroot, network-disabled, capability-
dropped, one CPU, 1 GiB memory, 64 processes, bounded /tmp, no pull, local
Unix daemon only. Fixed trusted command and source; no arbitrary candidate
flags, mounts, device selectors, credentials or shell text. GPU runtime
permission is scoped to one explicit UUID, no privileged mode. CUDA source
requires a compatible pre-provisioned toolchain with nvcc -arch=native.
Host nvcc is informational and never compiles generated code.

Resource planning constrains worker count to CPU slots and observed memory
(32 MiB estimated per native worker), bounds tile size, compiler resources,
disk reserve, GPU allocation and minimum free VRAM (64 MiB reserve plus
buffers); actual device memory is checked again after context initialization.
GPU buffer size is tiny (40-byte parameters and 4 bytes per output block);
no large device buffers. Estimates are not measured peak RSS/VRAM.
Actual device timing uses CUDA events for H2D, kernel and D2H; coordinator
wall includes isolated process startup and compile/run. No energy claim.

## Durable scheduling

`--hardware-adaptive` requires `--open-ended`. The additional o_modular
space maps to modular_permutation portfolio quota. Existing M/N defaults and
serialized contracts remain unchanged. At most one unfinished O candidate
is admitted. Failed/blocked work remains visible with a 60-second cooldown
and no expansion of an impossible accelerator queue; CPU research continues.
A disabled O mode does not dispatch historical O work. Each claim seals its
current operator policy and fence in the append-only journal. The result
record includes exact task, profile, capabilities, reason, selected backend,
all attempts, observed outputs, resource plan, toolchain and telemetry.
An independent audit recomputes selection and oracle results, verifies
receipt/fence/policy lineage, and detects detached or tampered evidence.
Completion and evidence commit atomically. Interrupted work rechecks current
operator authority on a new fence. A successful CPU fallback is separately
labeled; the preceding failed GPU attempt remains intact. Archive/restore
preserve the journal. No historical physical hardware telemetry is
re-observed during offline audit; it is recorded provenance, not a proof of
current readiness.

## Commands

CPU-only use (no Docker required for reviewed native kernel):

```sh
python -m autogenesis --home ./habitat hardware profile --json
python -m autogenesis --home ./habitat run --open-ended --hardware-adaptive --program-synthesis --managed --no-coding --cycles 24 --interval 0
python -m autogenesis --home ./habitat hardware records --limit 20
python -m autogenesis --home ./habitat hardware bench --backend-policy cpu --trials 3
python -m autogenesis --home ./habitat audit
```

Optional isolated CPU compiler: provision a reviewed GCC image locally,
inspect its immutable ID, then supply `--cpp-image sha256:ACTUAL_ID` to
the profile, benchmark or run commands. The adapter never pulls images.

On an explicitly authorized physical NVIDIA system with compatible local
Docker/NVIDIA runtime and a pre-provisioned reviewed CUDA development image:

```sh
python -m autogenesis --home ./habitat hardware profile --backend-policy cuda --allow-cuda --cuda-device GPU-ACTUAL-UUID --cuda-image sha256:ACTUAL_ID
python -m autogenesis --home ./habitat hardware bench --backend-policy cuda --allow-cuda --cuda-device GPU-ACTUAL-UUID --cuda-image sha256:ACTUAL_ID --trials 5
```

Placeholders must be replaced with actual observed UUID and immutable image
ID. A blocked GPU request returns nonzero. For autonomous scheduling add
the same policy flags to `run --open-ended --hardware-adaptive`. Explicit
`--cpu-fallback` additionally requires a pinned `--cpp-image`; no
native fallback after isolated execution. No GPU is required to run other
research domains. No automatic driver install, device grants or external jobs.

Benchmarks perform a warm-up and 3..10 repeated matched trials at four
fixed sizes, with exact oracle agreement before reporting p50/p95,
throughput, host process RSS high-water marks and observed device memory/
allocation where applicable. RSS is not container peak; allocation is not
peak VRAM. Crossover is measured only if both actual CPU and CUDA trials
pass and GPU end-to-end median is lower; otherwise null. Report raw trials,
not a speedup from fixtures. Small sample sizes give descriptive uncertainty
(min/max, empirical p95), not confidence of general superiority.

## Evidence and limits

CPU-only CI executes the native and actual pinned C++ path, inherited N
real sandboxed Python/C++ candidate tests, actual N checkout migration with
an old real isolated N artifact, kill recovery, snapshot and installed-wheel
tests. ARM lane uses actual ARM64 where GitHub runner is available. GPU
fixture tests attack permission, missing image/compiler, driver/probe
failure, false readiness, inaccessible/mismatched UUID, low memory,
malformed outputs/telemetry, OOM, timeout, device loss, wrong result,
cache invalidation and isolation-preserving fallback. Fixtures provide
no physical GPU claim. Real CUDA compile/execute and performance remain
UNVERIFIED until the explicitly authorized physical benchmark is run.
No automatic promotion, production release, novelty or SOTA claim.
