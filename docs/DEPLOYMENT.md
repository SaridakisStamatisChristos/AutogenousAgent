# Mini-PC deployment guide (Linux)

[Home](../README.md) · [Operator handbook](OPERATIONS.md) · [Verification](VERIFICATION.md)

![Deployment recovery workflow](assets/recovery.svg)

**Current release: v2.0.** Start with the [operator handbook](OPERATIONS.md) for the complete current CLI and managed research modes. The chronological upgrade notes below retain historical instructions for their corresponding versions; the v1.0 managed-operation section describes the unchanged shipped service templates; the v2.0 section governs profile selection and upgrades.

This setup does not require a cloud service or paid model API. AUTOGENESIS can perform its bounded internal research without inference. A locally installed Ollama model is optional.

## Recommended deployment posture

- Dedicated non-root Linux user named `autogenesis` (or another unprivileged service user).
- Install the project in `/opt/autogenesis` and writable state in `/var/lib/autogenesis`.
- Run the unit only after the `unittest` suite passes on the target Python interpreter.
- Keep the systemd unit `PrivateNetwork=true` for the non-model default. For Ollama networking, a separate carefully restricted network service configuration is necessary; do **not** change this without reviewing permissions.
- Decide experiment caps before beginning a persistent run. Increasing `--max-experiments` requires service restart.
- Verify with `status` and `audit` from a terminal with access to the state directory.

## Illustrative setup (administrator reviews commands before executing)

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin autogenesis
sudo mkdir -p /opt/autogenesis /var/lib/autogenesis
sudo chown -R autogenesis:autogenesis /var/lib/autogenesis
# Copy this source tree into /opt/autogenesis first; ensure normal users cannot modify service code.
sudo cp deploy/autogenesis.service /etc/systemd/system/autogenesis.service
sudo systemctl daemon-reload
sudo systemctl enable --now autogenesis
sudo journalctl -u autogenesis -n 50 --no-pager
```

The sample unit uses `/usr/bin/python3`, which **must be Python 3.11+**. Distributions may require you to modify the Python path. `systemd` hardening directives vary by distribution. These commands are not run by the project installer. Confirm paths before enabling.

## Restart and inspection

```bash
sudo systemctl stop autogenesis
cd /opt/autogenesis
sudo -u autogenesis /usr/bin/python3 -m autogenesis --home /var/lib/autogenesis status
sudo -u autogenesis /usr/bin/python3 -m autogenesis --home /var/lib/autogenesis audit
sudo systemctl start autogenesis
```

Be cautious about remote SSH, physical heat, power supply stability, disk space, and OS upgrades on an always-on mini PC. SQLite's WAL files should not be deleted while an instance is operating.

## Gemini-enabled service (v0.3.3)

`deploy/autogenesis.service` is deliberately **offline** (`PrivateNetwork=true`),
so it cannot call Gemini. For Gemini use `deploy/autogenesis-gemini.service`.
The administrator must verify that the API project is unbilled/free-tier for
all enabled models; configure `config/models.user.json`, and create
`/etc/autogenesis/gemini.env` containing `GEMINI_API_KEY=YOUR_KEY` with
permissions `0600` and root ownership. Never add that environment file to Git.
The service uses outbound networking, and the OS account needs write access to
`/var/lib/autogenesis`. Install with administrator review; no installation or
service enablement is performed automatically by this source distribution.

## v0.4 — Running the new laboratories

The new coding module requires Docker with a **locally pre-pulled** trusted Python image; test the exact CLI and image on the intended mini PC. Docker authorization is a privileged host capability: prefer rootless Docker and a dedicated disposable host. Granting the `autogenesis` account Docker socket access can give it host-level control and must not be done casually on a computer holding sensitive data.

The existing `autogenesis-gemini.service` retains its hardened unprivileged user, which is normally unable to reach a Docker daemon. Thus coding is **disabled in that service by default** via the `--no-coding` flag in the v0.4 example. Manual testing outside systemd is recommended until the Docker socket and permissions are deliberately reviewed. Do not remove `ProtectSystem`, `ProtectHome`, or `PrivateTmp` blindly. A future service may isolate coding workers on a separate machine or rootless daemon with scoped socket exposure.

`--research-network` opts into OpenAlex bibliographic lookups, with an on-disk daily cap. In the offline service with `PrivateNetwork=true`, the process cannot reach OpenAlex (and the flag is omitted). In the Gemini service, model HTTPS is enabled and OpenAlex remains opt-in. The model fleet and the optional literature API use separate persistent local quotas.


## v0.5 upgrade and continuous-operation controls

Stop v0.4 before using v0.5. Preserve a verified copy of the old habitat first (a stopped SQLite backup plus artifacts and reports). Do not use v0.4 binaries against a migrated database. The example service files retain their explicit experiment limits; remove `--max-experiments N` deliberately if indefinite operation is desired. The free-space reserve remains enabled by default (`--min-free-mib 128`), and the daily budget is unchanged.

Use `python -m autogenesis --home HABITAT archive --destination NEW_DIRECTORY` while the engine is stopped, then `python -m autogenesis check-archive --source NEW_DIRECTORY`. Restore into a separate directory and audit it before running. Archive destinations must not be inside the source habitat. Snapshots omit API credentials and external model configuration; retain those separately and securely. Do not remove the engine lock file or SQLite WAL files while an engine is active. Never delete retained evidence automatically.


## v0.7 cognitive mode

After stopping the v0.6 service, preserve a verified pre-upgrade snapshot and test the new release on a separate working habitat. Fleet initialization adds only a role label and index to its existing reservations; the scheduler schema stays at v2. Do not mix writers or reuse an immutable snapshot as live state.

The supplied service templates are intentionally unchanged. To enable bounded collaborative research, add `--cognitive` to the administrator-reviewed existing run command, keeping the same home, quota configuration, resource limits and isolation settings. The default cognitive round uses up to two model attempts shared by its planner and critic; actual Gemini hard quotas and the configured fleet attempt cap still apply. Coding remains excluded from cognitive plans when Docker is not ready. An unavailable or rejecting model falls back to procedural research rather than promoting unverified work. Inspect `cognitive-history --limit 20`, `queue`, `models` and `audit`. For the live Gemini smoke acceptance condition and rollback procedure see [Campaign C](CAMPAIGN_C.md).


## v0.8 knowledge accumulation

Stop the v0.7 process and make a verified pre-upgrade snapshot. On first opening a working habitat, v0.8 audits the existing state and builds its versioned knowledge projection in one SQLite transaction. Existing scheduler schema version, goal/task identities, artifacts, provider reservations and original ledger events are preserved. Do not mix v0.7 and v0.8 writers; rollback requires restoring the pre-upgrade snapshot to a separate directory.

The knowledge index is maintained even in non-cognitive runs. To enable active historical reuse, add `--knowledge` alongside `--cognitive` to the reviewed command, preserving the existing model, quota and isolation settings. No additional external call type or API permission is introduced. Use the bounded knowledge inspection commands in [Campaign D](CAMPAIGN_D.md); each CLI inspection runs a full integrity audit, so the latency grows with accumulated evidence. The index is retained and included in verified archives. Continue to monitor filesystem free space and back up the habitat; no automatic evidence deletion is introduced.


## v0.9 invention mode

Stop the v0.8 engine, preserve a verified snapshot and use a separate working habitat for upgrade. The original schema and reservations are preserved; new invention event types and goal family are additive. No mixed-version writer guarantee. Add `--invention` with `--cognitive --knowledge` deliberately to the reviewed run command. One optional model seed attempt per project uses the existing quota ledger; existing service templates remain unchanged. `--no-coding` suppresses automatic isolated source checks. Stop the service before using `invention-projects`, `invention-extensions`, `invention-approve`, `invention-export` or `invention-check-source`. Approvals change only reviewed width/effort bounds; they do not install new code. See [Campaign E](CAMPAIGN_E.md).

## v1.0 managed operation

See [Campaign F](CAMPAIGN_F.md) for precise operational contracts and verified recovery.
The updated sample units use `--managed --forever`, remove the sample lifetime cap, retain `--daily-limit 100`, and default to `--no-coding`. They retain their existing resource and network isolation limits and do not automatically enable cognitive/invention mode. Review any existing service overrides before replacing the unit; installing a new source checkout does not change installed service files. Enable `--cognitive --knowledge --invention` deliberately when the workload and quota policy have been reviewed. The managed supervisor accepts SIGTERM/SIGINT between cycles and waits through daily quotas; use `systemctl stop` for a controlled stop. A fresh heartbeat is advisory; compare it with systemd status.

```bash
sudo -u autogenesis /usr/bin/python3 -m autogenesis --home /var/lib/autogenesis health
sudo -u autogenesis /usr/bin/python3 -m autogenesis --home /var/lib/autogenesis dashboard --serve --port 8765
```

Run those commands from `/opt/autogenesis` or after installing the wheel in the service interpreter. Dashboard binds only to loopback; do not expose it to an untrusted network. The browser URL on the host is `http://127.0.0.1:8765/`. `health --require-ready` distinguishes active pauses from apparent research capacity. For remote inspection use a separately authenticated SSH tunnel; do not grant the dashboard control or Docker access.

Use the stopped-owner `archive` command and a verified `restore --source` into a **new** habitat before any upgrade/rollback. Never use an older restored quota ledger with a live cloud project without reconciling outstanding reservations and keeping exactly one authoritative writer; use offline mode for recovery verification. Keep separate backups and capacity headroom, and monitor disk usage. No automatic cleanup or retention policy destroys evidence. Before enabling the service on a mini PC, perform actual target-host smoke checks, including rootless Docker if needed and confirmed free-tier Gemini credentials. Static systemd checks and hosted CI do not establish weeks of real uptime.

## v1.2 upgrade

Stop the v1.1 owner, archive and verify the existing habitat, restore into a new directory and audit it using v1.2. Preserve the original backup and quota reconciliation; never mix writer versions. The existing service templates remain unchanged. Add `--all-science-labs` deliberately to a reviewed command if desired; the original G opt-in flag remains unchanged. See [Campaign H](CAMPAIGN_H.md) for verified scope and evidence.

## v1.3 upgrade

Stop v1.2, preserve a verified snapshot and restore to a separate habitat before enabling the opt-in director. Earlier records and quota reservations are retained; the director's new journal/projection is initialized only on explicit use. Do not mix writers. Service templates remain unchanged. See [Campaign I](CAMPAIGN_I.md).

## v1.4 upgrade

Stop v1.3, preserve a verified snapshot and restore to a separate habitat before enabling generalized invention. E comparator approvals and I director records retain their historical contracts. Software projects require the existing local Docker boundary; do not enable host fallback. Service templates remain unchanged. See [Campaign J](CAMPAIGN_J.md).

## v1.5 upgrade

Stop v1.4, verify an archive and restore to a separate habitat before enabling controlled laboratory synthesis. Defaults and existing service templates remain unchanged. No model-generated executable installation, additional network privilege or host fallback. See [Campaign K](CAMPAIGN_K.md).

## v2.0 upgrade and rollback

Stop the old owner, use its archive command to create a verified snapshot outside the habitat, and retain the exact old source/wheel plus the operator configuration. Restore into a separate new habitat using v2.0, audit it, then start with the reviewed profile and explicit limits. Never downgrade a database that has already accepted v2-only records. To roll back, restore the original archived snapshot into a separate directory with the original runtime, audit, then switch the service explicitly. This preserves original quotas and evidence but does not transfer later research into the old runtime. The service templates remain compatible; their static CI checks are not a live systemd deployment test.

### v2.0 first deployment checklist

Use the offline portfolio quick start before changing the shipped service. Retain the validated profile outside the writable habitat and use an explicit reviewed absolute path for `--profile` in any service override. Preserve the default offline network isolation and `--no-coding`; do not enable Docker or Gemini solely because a family is present in a profile. Verify owner permissions, actual Python version, free disk and resource limits on the target. For a first finite run, audit and restore a verified archive before enabling continuous service. Six historical upgrade/rollback paths passed in [final hosted CI](https://github.com/SaridakisStamatisChristos/AutogenousAgent/actions/runs/46464902940); actual target-host startup and prolonged observation remain operator gates.

## v3.0 experimental distribution

Build a clean wheel using python -m pip wheel --no-deps . --wheel-dir dist; install that exact 3.0.0 wheel in a separate environment. Verify CHECKSUMS.sha256 against the source checkout. The installed acceptance job runs the unified CLI outside the checkout; no accelerator dependencies are required for the CPU-only package. Keep Docker images pinned and pre-provisioned, optional CUDA isolated, and any remote inventory and TLS private keys outside the writable habitat. Do not copy private keys into archives. Existing service files remain offline by default; their static systemd-analyze gate is preserved. An operator must explicitly select an appropriate profile/service configuration on a target machine. Run inspect, a bounded CPU-offline trial, audit, archive and separate-path restoration before considering continuous operation. Actual target-host deployment and prolonged uptime are unverified. Historical upgrades use original-runtime snapshots and separate rollback copies as described in [T](CAMPAIGN_T.md).
