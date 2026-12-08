# Native Linux recovery loss-report acceptance — 2026-11-23

The unchanged `d7a1f0e` product passes offline installation, backup restoration
and saved-task inspection on native Linux x86_64/Python3.12.16. The installed
wizard and private report show the recorded losses from the retained genuine
Codex backup. No receiving model is invoked; this is technical report/integrity
acceptance, not task-completion or unfamiliar-user evidence.

## Frozen artifact and environment

Product source: `d7a1f0ed0497cee668efc08276c2a4d4dc24c0fe`.

| Artifact | SHA-256 |
| --- | --- |
| Pure Python wheel | `c095abc9e5e6e9ae07af48d42bccfca4cf270b35d251b8e429805434957574dd` |
| Sdist | `ca694da11c279a39db5a47e66ea8e203012eeac762d74fa34ee6914301728461` |
| Linux delivery manifest | `e6a4be2c499b459b0f1b825f5b34c5df00fe44c20f2e646a59e6e13daf6b1eb2` |
| Linux bundle archive | `161c8fb56e055ccb9197f397ea2452dee8ef3ce43fdd7fab1a7245fbccef58f7` |

The wheel/sdist are byte-identical to the [Mac report acceptance](RECOVERY_LOSS_REPORT.md).
Only matching retained Linux dependency wheels are substituted in a separate
delivery. The manifest retains Mac build provenance and declares Linux delivery
target separately; its build-time suite flag remains unset, with results in the
acceptance sidecar. No native-build or new RC/release claim is made.

Local unsigned bundle:
`dist/owl-recovery-loss-linux-x86_64-py312-20261123-bundle.tar.gz`
(6,190,055 bytes). Two deterministic local assemblies match. It contains public
artifacts and secure dependency wheels, not the private QA backup/passphrase.
Earlier bundles and environments are retained.

A fresh personal container uses cached pinned image
`python@sha256:0f086103b026048cc50cb5da25ec435c023c5241a83fc44daea593377abc61c4`,
with no platform-emulation flag or QEMU. It runs as UID/GID 1000, network none,
zero host mounts, all capabilities dropped, no-new-privileges, 1 CPU, 1 GiB and
256 PIDs. Native runtime guards run before private input/install and after
acceptance. The base interpreter has neither OWL nor cryptography installed;
`install.sh` creates the separate secure venv from local wheels, with package
network resolution disabled. All **113 installed product payload files** match.
No original project, native history database or credential profile is copied.

## Installed wizard and independent checks

Both **9. Restore backup → Gemini** and **9. Restore backup → Hermes** recover
377 exact archived source files and six exact visible messages in one session.
The independent AES-GCM/Scrypt/ZIP/CRC/SHA oracle imports no OWL modules and
compares the authenticated archive, source bytes and canonical history.

It now also reads the nested project exclusion metadata and outer history
counters directly and checks the private report:

- **one** unsupported/private/ignored project entry;
- **65** omitted native history records/blocks;
- zero recorded linked/special entries, redactions and unexported-session counts;
- `RECOVERY_REPORT.txt` is an ordinary, single-link **0600** file and identifies
  the actual workspace; both wizard views match each counter exactly once;
- saved-task inspection shows those counters **before** model approval and
  explains that zero is not lossless and no source rescan occurred.

These are export-time counters, not a count of lost messages or an exhaustive
audit of the original stores. Native session identity, credentials, tools/MCP
state and running automations are not restored.

Saved inspection declines execution, asks for no second passphrase, creates no
call evidence and leaves preparation bytes unchanged. In separate QA copies, a
forged human report is ignored without rewriting it; the displayed counters
still come from the verified archive. Added workspace files are refused with
exit 2 and edits preserved. A corrupted encrypted QA backup is refused with exit
2 and no plaintext output. Read-only input and the retained original encrypted
backup keep their hashes.

## QA improvements

The reusable checker now validates report permissions, exact counters, caveats
and pre-approval display; the installed driver also exercises the forged-report
case. Five new regressions cover forged counters, public/symlink reports,
duplicate/post-approval counters, absent lossless caveat and a system interpreter
without cryptography. The latter found a QA dependency issue before native
invocation: imports used only for decryption now occur inside the decryption
check, so plain-text view checks do not need crypto in the base interpreter.
The installed decrypting oracle still uses the secure venv.

Initial QA input ownership setup could not chown after dropping every container
capability. Ownership was preserved using Docker's archive-copy mode on the new
QA input only; container privileges were not relaxed. The initial staging
attempt and data are retained. No product defect or product rewrite was needed.
The first source-suite copy also retained root ownership, so 31 existing tests
could not create their local fixtures. The final suite uses a separate fresh
sdist extraction performed by UID 1000 inside the container. That initial log
and extraction are preserved; the installed product and encrypted input were
not reset or modified.

Use the current co-located `qa/rc_review/backup_recovery_acceptance.py` and
`recovery_oracle.py` with the PTY driver from the frozen sdist, as documented in
[the earlier native recovery report](NATIVE_LINUX_BACKUP_RECOVERY_20261123.md#tests-and-repeatability).
Pass `--require-native-linux-x86_64`; the QA root must be new and the QA
passphrase file private. No model flag is accepted. Sidecar QA is newer than the
frozen product and must not silently replace its payload or original manifest.

## Completed checks and remaining scope

- Native fresh user-extracted frozen sdist: **941 tests OK, 27 skipped**.
- Frozen release gates: **11 PASS**.
- Current QA sidecars: **12 PASS**, including the five new regressions. They
  are loaded separately, without changing the frozen sdist/product payload.
- Current Mac checkout: **946 tests OK, 23 skipped**.

Pre/post guards confirm 64-bit Linux/x86_64/Python3.12.16, AMD long-mode CPU
metadata and no QEMU indications in CPU/process maps. CPython, cryptography and
cffi report ELF machine 62. This establishes the observed runtime, not attestation
against a malicious host. The new container is **stopped with data retained**;
the initial attempts, source copies and earlier environments remain preserved.

[Sanitized results, independent counters and private-log hashes](../tests/evidence/native-linux-loss-report-20261123.json).
No model invocations, hosted CI, merge/release/deploy or new RC label. Human
usability remains **NOT_RUN**, historical live-route coverage **14/20**.
