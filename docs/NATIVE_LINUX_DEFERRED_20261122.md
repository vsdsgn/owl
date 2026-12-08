# Native Linux/Python3.12: auto migration and saved tasks without inference

2026-11-22: **PASS for installation → auto discovery → migration → saved task**
on native Linux x86_64, CPython **3.12.16**. Product source remains frozen at
**8ff0660d2a71b7a19d69b6ee0aeb10a1db62e7f8**. No model, hosted CI, login, access,
merge, release or deploy was started. This follows the owner's explicit decision
to continue without inference; live Gemini/Hermes task acceptance stays deferred.

## Exact delivery and native environment

The original bundle's encryption wheels target macOS/Python3.11. A Linux companion
delivery replaces only those platform dependencies with the retained matching
Linux/Python3.12 wheels. The OWL wheel, sdist and installer stay byte-identical.
Both crypto extensions import as AMD64 ELF machine **62**, as does CPython.

- OWL wheel SHA-256: `d13c0225c9157a6cf117b969f35ca5b110d0eb0e22c3c0cc4a7dba0f7527a4f2`.
- Sdist SHA-256: `eeaaac1d99e1201e624fd5b636f71c02d6119243dbeee7b632eb403acb7be921`.
- Linux manifest SHA-256: `b9f66ee2e6a6e78654ff21a6f6096bc085a431ebb1cf36f91a17778fab794d86`.
- Local unsigned Linux archive:
  `dist/owl-deferred-linux-x86_64-py312-20261122-bundle.tar.gz`.
- Archive SHA-256: `0c36c616000077652774887755b8b1a11826589e71d9e3b30e41ba75bf415cff`.

The archive is assembled twice locally with identical bytes from the same pinned
files used in native acceptance. Native installation used the unpacked delivery
assembled from the transported core and cached dependencies, all checked against
that manifest. No cross-platform archive-reproduction or signed-origin claim is made.
Build-platform provenance stays in the manifest; `delivery_target` identifies Linux
x86_64/Python3.12. Neither the original macOS bundle nor review3 is overwritten.

A fresh container uses the cached pinned Python image
`python@sha256:0f086103b026048cc50cb5da25ec435c023c5241a83fc44daea593377abc61c4`
on the previously authorized personal x86_64 Linux host. It runs as UID/GID 1000,
with CPU/memory/PID limits, all capabilities dropped, no-new-privileges, no host
mounts and **network none throughout**. No global OWL or cryptography is present
before installation. Ordinary-user private venvs receive dependencies offline.

The native-only preflight passes before and after acceptance: Python 3.12,
x86_64/64-bit interpreter, AMD CPU metadata with long mode, no QEMU indication in
CPU data or process maps. No `--platform` override, QEMU binary or emulation setup
is used. Earlier containers, owner acceptance data and production services remain
untouched. The new container is stopped after checks with all its data retained.

## Installed wizard and integrity results

The source is an unchanged copy of the preserved genuine OpenCode project and
native database from the earlier isolated native trial. Only those QA artifacts
are copied from the stopped container; it is not started and no source model is
called again. Source paths retain their original binding within the new container.

Two separate fresh installations exercise Gemini and Hermes as pending-task
recipients. Their CLIs are not installed in this fresh image and are not invoked;
preparation and inspection do not require login or a model runtime.

| Check | Result |
| --- | --- |
| Installed product identity | All 112 payload files match the frozen wheel per installation |
| Installed catalog and recorded source selection | `auto`, correct detected project number and genuine OpenCode provenance |
| Recipient migration | Gemini/Hermes contexts and encrypted backup verify |
| Independent crypto/history oracle | Two exact visible messages in both copies and continuation per trial |
| Model confirmation | Declined after preparing the workspace; no native-call evidence |
| Saved menu 7 | Correct target verified, no repeated passphrase, transfer bytes unchanged |
| Additional edited QA copy | Pending CLI exits 2 with the agreed count-only error; edit preserved |
| Source preservation | Original project and main source database hashes unchanged |
| Private migration report | 0600 permissions, actual task workspace recorded |
| Omission disclosure | Original CI-folder file remains excluded and reported |

Both outcomes are **PREPARED_NO_INFERENCE**, with `provider_call_attempted=false`
and `task_completion_verified=false`. The unfinished practice task is not claimed
implemented. This verifies the saved-task product path, not a real Gemini/Hermes
model run, session identity/tool-state restoration or unfamiliar-user usability.

## Tests and QA corrections

- Frozen **8ff0660 extracted-sdist suite on native Linux: 914 tests OK, 27 skipped**.
  Skips comprise explicit pinned-client gates, missing Node and optional age;
  the Linux execve-limit check runs. The source artifact has no checkout or `.git`.
- **11 separate release-gate tests PASS** on native Linux.
- Current QA helper/tests at **ac08075: 28 tests PASS** on both native Linux and
  macOS, including four new regressions for no-inference recipient plans, invalid
  live/source/target combinations, prepare-only consent and early native rejection.
- Current checkout on macOS: **918 tests OK, 23 skipped**. This includes the four
  QA-only tests absent from the frozen 914-test sdist; product payload is unchanged.

The Linux helper now supports `--prepare-only --auto-source --target gemini|hermes`.
It rejects simultaneous `--live`, source regeneration and emulation before install;
retained verification derives mode/auto proof from its saved metadata and starts
no client. Existing live OpenCode behavior and old evidence verification remain.

Initial QA setup exposed root-only transport permissions and a missing co-located
independent verifier. Only new QA copies were made readable; the checker was
staged from the sdist. Gemini's completed transfer was reverified without another
installation, migration or model attempt. Incomplete review directories and failed
logs remain retained. The result collector selects the completed review instead
of assuming exactly one directory; earlier data is not deleted. No new OWL product
defect was reproduced and no new product wheel was built.

For reproduction, use the frozen delivery and preserved bound QA source/state,
ordinary-user native container, helper **ac08075**, co-located `verify_delivery.py`
and the sdist's PTY driver. Keep network disabled. Use a fresh attempt for handoff;
`verify` reads the retained result without reinstalling or invoking a native client.
The existing `--original-sdist` argument is unused during handoff/verify.

[Sanitized technical evidence and log hashes](../tests/evidence/native-linux-deferred-20261122.json).
Real cross-client task coverage remains **14/20**. Live Gemini/Hermes acceptance,
independent human/loss acceptance, owner-deferred hosted CI and an explicit later
promotion/release decision remain open. No owner action is needed for this batch.
