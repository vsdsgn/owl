# Recover a saved task from an encrypted backup

If the original project, native history stores or an earlier prepared workspace
are unavailable, a retained **project `.owlsealed` backup** can create a new saved
task. The backup contains only what was supported and included when it was made;
files or history omitted at backup time cannot be recovered.

Run `owl` and choose **9. Restore backup**. Provide the encrypted project backup,
choose the receiving agent and active goal, approve disclosure, then enter the
existing backup passphrase once through the hidden prompt. OWL authenticates the
backup, verifies its archive and prepares all available project/history content in
a new private folder. It prints the verified file/session/message counts and the
path for **7. Run prepared task**. Recovery itself never starts a model or native
sign-in; it works even if the recipient CLI is absent.

The corresponding CLI is:

```sh
owl continue from-backup /path/project.owlsealed \
  --to gemini --destination /path/new-recovery --goal 'Continue the agreed task' \
  --acknowledge-private-history

# Local inspection after recovery; no passphrase or model call:
owl continue pending /path/new-recovery
```

Supported recipients are Codex, Claude Code, Gemini CLI, OpenCode and Hermes CLI.
`from-backup` intentionally accepts no model-call, workspace-write or file-creation
flags. A later menu-7 invocation always asks for fresh model/edit approval. Existing
`owl restore` keeps its established behavior of restoring a static recipient
context; this new command prepares the verified task layout used by menu 7.

The encrypted input is never changed. Output must be a new directory; existing
work, previous attempted calls and symbolic-link destinations are refused.
Wrong passwords or tampered ciphertext produce no plaintext output. Failure while
verifying/preparing the decrypted archive removes only the newly created recovery
directory. Read-only backup storage is supported; no plaintext is staged beside
the source backup.

The new output contains a **private plaintext `source.owltransfer` and workspace**.
The root is 0700 and collocated archive 0600. These files remain available for
later pending-task integrity verification; recovering a task is not diskless
decryption. Keep the recovery directory private. Native session identity, installed
skills, MCP connections, credentials, running tools and automations are not restored.
The active goal is the new request; historical permissions are never replayed.

Current development also shows the verified archive's recorded exclusions,
redactions and history/session omissions after recovery, and saves a private
`RECOVERY_REPORT.txt` beside the collocated archive. Menu 7 derives the same
summary again before execution approval, including older preparations. Counts
are export-time metadata; zero does not mean lossless. See
[report behavior and limits](RECOVERY_LOSS_REPORT.md).

Encrypted cloud-history backups (`.owlcloudsealed`), arbitrary zip files and other
vendors' backup formats are not accepted by this command. No backup passphrase is
accepted in argv/environment or printed. Authentication and provider cost remain
separate setup requirements for any later model execution.

## Acceptance of development f229499 (2026-11-22)

The P0 review selected the technical backup-restoration/confidentiality subtask.
Hosted CI/promotion and live models are owner-deferred; independent human
acceptance cannot be replaced by an agent test. This implementation closes the
missing backup-to-pending-task CLI/wizard path, not those broader release gates.

Frozen product source: **f2294994c07f29c09d0110e75c1480731ca3e273**.
Wheel SHA-256: `706009f5ce27b165941ce887bf9d0c1dc2c7195e4818d2e87bb74e7307888e18`.
Sdist SHA-256: `bd4756ab4cf36d0c8a99ca879eae197eebca7b99073a82ef08fe580b5bc16d74`.
The extracted sdist rebuilds the same wheel. A clean macOS arm64/Python3.11.16
installation uses retained secure dependency wheels offline; all **112 product
payload files** match the wheel and source artifact.

Only a preserved encrypted backup from the earlier genuine isolated Codex task
is staged in the test worker, on read-only input storage. No new source model is
called, no native credential profile is copied and no vendor store is selected.
The installed **menu 9 → Gemini** and **CLI from-backup → Hermes** paths both
restore **377 exact source files and six exact visible messages in one session**.
An independent AES-GCM/Scrypt/ZIP/CRC/SHA-256 parser authenticates the source and
compares the decrypted archive, history and source bytes with each recovery.
Both installed menu-7 inspections then decline execution with no second password
and unchanged recovery bytes. Original encrypted input hashes stay unchanged.

The installed CLI also rejects a separate tampered QA backup with exit 2 and no
plaintext output. Ten new regressions cover all five receivers, unavailable source
paths, hidden-password CLI, consent before decryption, wrong password/tampering,
read-only input, failure cleanup, existing-work/symlink preservation, wizard
cancellation/missing crypto and model-flag refusal. Existing static `owl restore`
behavior remains covered by its original tests.

**928 checkout tests OK, 23 skipped; 928 extracted-sdist tests OK, 23 skipped**.
The fresh artifact also passes **11 release-gate tests**. No new Linux or actual
receiving-agent task-completion evidence is claimed for this patch; earlier
Linux `8ff0660` and live-client results keep their original artifact boundaries.
No model, hosted CI, merge, release, deploy or new RC label was started.

[Sanitized acceptance and log hashes](../tests/evidence/backup-task-recovery-20261122.json).
Local unsigned delivery: `dist/owl-backup-task-recovery-20261122`. Its frozen
manifest stays unchanged; the extracted-source suite is recorded separately.
Human usability remains NOT_RUN and distinct real-task directions remain 14/20.

## Native Linux follow-up (2026-11-23)

The same `f229499` wheel/sdist now passes [fresh native Linux x86_64/Python3.12
backup-to-task acceptance](NATIVE_LINUX_BACKUP_RECOVERY_20261123.md), without QEMU,
network access, source projects or vendor profiles. Both Gemini and Hermes are
restored through the installed wizard and inspected as saved tasks: 377 exact
files and six exact genuine messages, no second password, unchanged input and
preserved edits on rejected copies. Frozen sdist: **928 tests OK, 27 skipped**;
11 release gates and seven current QA tests PASS. Current Mac checkout: **935
tests OK, 23 skipped**. No new product defect or product build; Linux dependency
delivery and sanitized acceptance are separate from the retained Mac bundle.
No receiving-model or human-usability acceptance is added.
