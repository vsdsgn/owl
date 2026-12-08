# Native Linux backup → saved-task acceptance — 2026-11-23

**PASS_NO_INFERENCE:** the unchanged `f229499` product installs offline and
restores a retained genuine Codex project backup through the installed wizard on
native Linux x86_64/Python 3.12.16. Both Gemini and Hermes saved preparations can
subsequently be inspected through the wizard without another backup password.
This is technical artifact acceptance, not unfamiliar-user acceptance or an
actual receiving model completing the task.

## Artifact and isolation

Product source: `f2294994c07f29c09d0110e75c1480731ca3e273`.
The exact wheel and sdist from the [Mac acceptance](BACKUP_TASK_RECOVERY.md) are
preserved; this follow-up changes QA tooling/tests and documentation only.

| Artifact | SHA-256 |
| --- | --- |
| Pure Python wheel | `706009f5ce27b165941ce887bf9d0c1dc2c7195e4818d2e87bb74e7307888e18` |
| Frozen sdist | `bd4756ab4cf36d0c8a99ca879eae197eebca7b99073a82ef08fe580b5bc16d74` |
| Linux delivery manifest | `4fb3f1999ea1d99d4067652f0af8a2ed45f103c594a6467bd041626dedfbca55` |
| Local Linux bundle archive | `76a1027a15a24ecbe3111e625975b9d0ffde357f2df381c70de48a95132ec5c1` |

Local unsigned bundle:
`dist/owl-backup-recovery-linux-x86_64-py312-20261123-bundle.tar.gz`
(6,170,659 bytes). Two deterministic local assemblies match. It contains public
product artifacts and retained Linux secure-dependency wheels, not the private
encrypted test backup or its QA passphrase. The manifest retains the original
macOS build provenance and separately declares the Linux delivery target; this is
an installed Linux acceptance, not a native wheel-build claim. The frozen
`source_test_suite_passed: null` is unchanged; suite results are in the sidecar.

A fresh personal Linux container uses the cached pinned Python image
`python@sha256:0f086103b026048cc50cb5da25ec435c023c5241a83fc44daea593377abc61c4`.
It runs as UID/GID 1000, network `none`, zero host mounts, dropped capabilities,
no-new-privileges, 1 CPU, 1 GiB memory and 256 PIDs. No QEMU/platform emulation is
requested. Pre/post checks confirm 64-bit Linux/x86_64/Python3.12.16, AMD long-mode
CPU metadata and no QEMU indications in CPU/process maps. CPython, cryptography
and cffi binaries report ELF machine 62. These checks establish the observed
runtime; they are not attestation against a malicious hypervisor.

No existing source project, vendor profile or native history database is copied.
Only the preserved encrypted QA backup and public artifacts are staged. Its SHA
matches the earlier accepted backup. The input copy is read-only; no source path
is entered or discovered. Installation uses `install.sh` from the delivery and
adjacent wheels with network resolution disabled. All **112 installed product
payload files** match the frozen wheel byte for byte. The new container is now
stopped, with data retained; earlier environments remain untouched.

## Installed wizard observations

Two fresh isolated configurations independently exercise **9. Restore backup**:
choose Gemini/Hermes, enter the goal, approve private-history disclosure, enter
the existing hidden backup password once. The installed wizard returns a new
verified saved-task folder. No client executable or authentication is needed.

The co-located independent oracle imports no OWL module. It authenticates the
backup with AES-GCM/Scrypt, checks ZIP CRC/SHA inventories and compares the
decrypted archive, project files and canonical visible history with each result:

- **377 exact archived source files**, with no prefix exception needed;
- **one session and six exact visible messages** from the preserved real Codex
  source task;
- **7. Run prepared task** opens each preparation; declining execution needs no
  second password, leaves recovery bytes unchanged and creates no call evidence;
- a separate edited copy is refused with exit 2, preserving the added QA file and
  the pristine preparation;
- a separate corrupted encrypted input is refused by the installed CLI with
  exit 2 and no plaintext output; original encrypted input hashes stay unchanged.

No model call is attempted. Native session IDs, tools, credentials, MCP state and
omissions from the original backup are not recovered. The backup password cannot
be recovered if lost. Prepared workspace/archive content is private plaintext as
described in [the recovery contract](BACKUP_TASK_RECOVERY.md).

## Tests and repeatability

- Frozen extracted sdist on native Linux/Python3.12: **928 tests OK, 27 skipped**.
- Separate frozen release gates: **11 PASS**.
- Seven new QA guard/oracle tests on Linux: **7 PASS**. These sidecars are loaded
  separately, without modifying the frozen sdist or product payload.
- Current macOS checkout: **935 tests OK, 23 skipped**; 17 focused tests PASS
  (the seven new QA cases plus the ten existing recovery regressions).

The new QA driver rejects model flags and checks native runtime before secret
access, output creation or installation. Tests also enforce private passphrase
files and independent detection of altered history/source bytes. The initial
minimal-fixture assertion expected one archived file but export includes two
portable metadata files too; it was corrected to the strict expected count of
three. Initial failed logs are retained. QA launcher/collector quoting and
transport permissions were corrected on new QA files only. No product defect
was reproduced, so no working product component was rewritten.

The reusable no-model driver is `qa/rc_review/backup_recovery_acceptance.py`;
keep `recovery_oracle.py` beside it and use the PTY driver from the matching
extracted sdist:

```sh
python /qa/backup_recovery_acceptance.py \
  --require-native-linux-x86_64 --root /private/new-acceptance \
  --delivery /delivery --sealed /private/project.owlsealed \
  --passphrase-file /private/qa-passphrase \
  --pty-driver /source/tests/qa_clean_migrate_continue.py
```

This is a QA-only invocation: its private regular passphrase file is mode 0400
or 0600, contains a single QA value without a newline, and is never committed or
passed as the password value in argv/environment. The normal OWL user flow uses
the hidden prompt. The root must be new; preserve previous attempts.

[Sanitized evidence and private-log hashes](../tests/evidence/native-linux-backup-recovery-20261123.json).
Human usability remains **NOT_RUN**, historical live-route coverage **14/20**.
Zero model invocations or hosted CI; no merge, release, deploy or new RC label.

