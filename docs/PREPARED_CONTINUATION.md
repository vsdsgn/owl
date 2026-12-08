# Run a prepared task after native setup

If the prepared directory is lost or damaged, use **9. Restore backup** or
`owl continue from-backup` with a retained project `.owlsealed` backup to create
a new saved task. The encrypted backup and existing directories are retained;
see [encrypted-backup recovery](BACKUP_TASK_RECOVERY.md). This cannot recover data
that the backup never contained.

You can also defer the model call deliberately. **Migrate and continue** prepares
the verified workspace and records its path before asking to start a native model.
Answering anything other than `YES` at that prompt keeps a ready task for menu 7,
without native auth/key lookup, a model call or edit grants. The wizard prints the
saved path; a later call still needs fresh approval. Gemini/Hermes use an API-key
route whose cost/free quota must be checked separately. See the
[installed deferred-task checks and live-acceptance limitation](AUTO_PROJECT_GEMINI_HERMES_DEFERRED_20261122.md).

If **Migrate and continue** stopped at missing login, a missing CLI or a native
setup error before inference, its verified transfer remains available. The wizard
now prints the next step and, for Codex/Claude, the native sign-in command. It does
not launch login automatically or claim an evidence directory exists before a call.

The current development branch also handles a proven OS exec refusal (for
example an invalid native binary or Linux's argument/environment size limit).
It returns a setup status, saves diagnostics at `setup-failure-*/evidence` and
leaves the verified task eligible for menu 7. The native executable has not
started. See [post-review3 recovery scope and verification](POST_REVIEW3_SPAWN_RECOVERY.md).
This change follows the frozen review3 artifact; it does not retroactively unlock
old attempted-call records.

After completing setup, run `owl`, choose **7. Run prepared task** and enter the
saved migration folder. Alternatively, press Enter at the folder prompt and
select a verified saved task by number. `owl continue list` / `--json` lists the
same bounded catalog without running a client or returning goals/history text.
Only `OWL_CONFIG_HOME/transfers/run-*` preparations are discovered; custom output
locations still need their exact folder. Unavailable/edited/attempted preparations
are omitted with a generic issue; a partial scan is explicit. This reads and
verifies copies, not just metadata; selection is verified again. See
[catalog scope, limits and validation](SAVED_TASK_SELECTION_20261125.md).
OWL finds the collocated archive and prepared workspace,
checks their integrity and shows the recipient. Approve the model call, edits and
any new paths again. No second migration, project selection, goal entry or backup
passphrase is required. Past permissions are never replayed automatically.

Current development also shows the archive's recorded project/history losses
before requesting execution approval. This works with older preparations too:
the summary is computed from the verified archive, without relying on a text
report or rescanning original stores. A zero count does not mean lossless.
Backup recovery saves a private `RECOVERY_REPORT.txt`; see
[recorded-loss reporting and limitations](RECOVERY_LOSS_REPORT.md).
The first menu-4/menu-6 run now displays these losses too. If updating the
migration report fails after preparation, OWL stops before model approval and
prints the saved menu-7 task path. Invalid goals are rejected before any new
continuation output/decryption, so a corrected request remains retryable.
See [first-run disclosure and setup fixes](INITIAL_CONTINUATION_LOSSES.md).

For scripts or terminal inspection:

```sh
# Local verification only: no native auth check or model call.
owl continue pending /private/migration-output

# Explicit read-only model call after setup:
owl continue pending /private/migration-output --approve-model-call

# Explicit edits in the prepared copy:
owl continue pending /private/migration-output \
  --approve-model-call --approve-workspace-write
```

Gemini/OpenCode/Hermes new-file grants require repeatable `--create-file` just as in
`owl continue run`. Default inspection and a declined wizard confirmation are read
only. Native failures propagate exit code 2; inspection returns 0 on verification.

Accepted inputs are the output of **Migrate and continue**, its `continuation`
folder or `run` folder, and a `continue from-project` output or its `continuation`
folder. Only known adjacent layouts are searched; no history store is rescanned.
Symlinked layouts and ambiguous preparations are rejected. An archive supplied
separately to `continue prepare` need not be adjacent: use the existing explicit
`owl continue run ARCHIVE --destination PREPARED --approve-model-call` for that
case. The direct wizard prints this command with quoted paths when needed.

An existing `evidence` directory means a call was already attempted, including a
timeout, provider error or unknown launch state. It cannot be run again through
this feature. Preserve that evidence and prepare a fresh destination for a new
attempt. Known exec failures are retained separately at the instant OWL detects
them; an existing canonical marker is never unlocked by reading or editing its
receipt. Failed diagnostic retention also leaves the marker closed. No source,
backup or historical diagnostic is deleted to enable recovery. This starts a
fresh agent call using transferred history; it
does not restore a source vendor's native chat/session identity.

## Validation (2026-11-15)

The genuine PTY regression first blocks a synthetic Claude subprocess at native
login, then enables its status response and drives menu 7 against the same migration.
The subprocess implements a ticket format found only in the transferred synthetic
history; three independent checks pass. All four recipient contexts and encrypted
backups reverify; originals/history remain unchanged. A second menu attempt is
rejected without another subprocess model invocation. **This is a fixture test,
not real Claude inference.** The separate authenticated acceptance below checks the
actual native client.

A separate `install.sh` run installed OWL into a clean private venv and drove both
menu 6 and menu 7 through the installed `owl`. With PATH initially empty, the native
client was missing; restoring the deterministic OpenCode fixture then completed the
saved task without another password prompt. Four recipient contexts and three
independent task cases passed. Source/session hashes and migration backup bytes
stayed unchanged; the password and history marker were not echoed. This run made
zero model calls, although installation may download package/build dependencies.

Reproduce the installed fixture test with:

```sh
python3 tests/qa_clean_migrate_continue.py --recover-missing-cli
```

Private logs remain at the printed temporary evidence path. [Local unsigned results
and hashes](../tests/evidence/prepared-recovery-20261115.json) distinguish workflow
proof from live model acceptance. Focused regressions also cover default inspection,
fresh consent, direct-project and bulk layouts, tampered imports, symlinks, ambiguous
preparations and shell-quoted guidance for external archives.

Pending inspection also rejects changes/additions in the prepared workspace before
any call, reporting only counts and preserving the user's edits. Prepare a fresh
continuation for another attempt; edits are never deleted to make a run eligible.

Validation: the complete local suite passed 704 tests (22 skipped), including seven
pending-task tests and seven PTY/status tests. Existing native continuation tests
(16) and extended client tests (9) passed. Installed product-module hashes matched
the tested checkout; `git diff --check` passed. No provider inference was needed
for this change.

## Real saved Claude task after personal login

After the owner confirmed personal login, a separate clean installation of PR #35
drove the actual **7. Run prepared task** menu against the very synthetic migration
left blocked by `NEEDS_NATIVE_CLI_LOGIN` in PR #34. The old archive and prepared
workspace were reused; the earlier BLOCKED record was retained. No migration,
project/recipient/goal selection or password entry was repeated. Model and write
permissions were explicitly approved again.

Real Claude Code 2.1.323 using personal `claude.ai` OAuth implemented `tickets.py`
from the format available only in its transferred history. Three independent output
checks passed; only one existing file changed and none were added. Installed OWL
reverified four recipient contexts and their encrypted backups. Original source,
history, backup bytes and plaintext archive hashes stayed unchanged. A repeated
`pending --approve-model-call` was refused before another native/model call, leaving
the successful receipt unchanged. Password and history content were not echoed.

The OAuth isolation fix from #34 is included: only the native Claude child sees the
selected personal HOME, with USER retained for macOS Keychain. OWL discovery HOME
stays isolated; no forced default `CLAUDE_CONFIG_DIR`, copied credentials or ambient
API/gateway settings are used. Normal personal installations keep their default
native profile. An isolated-source caller may explicitly set
`OWL_CLAUDE_AUTH_HOME=/path/to/personal/home`; an alternate `CLAUDE_CONFIG_DIR` is
forwarded only when explicitly selected. Native vendor auth/cache state may be
maintained in that personal location; its immutability is not claimed.

Reproduce a fresh saved-task/native run, or explicitly select an old **synthetic
QA** auth-blocked fixture (never a real user project):

```sh
python3 tests/qa_saved_claude_wizard.py --live
python3 tests/qa_saved_claude_wizard.py --live --saved-fixture /private/old-qa-root
```

The first command hides the CLI only for preparation, then restores it for menu 7.
The second validates the earlier QA metadata/history before touching the saved copy.
Both require explicit `--live`, install a fresh package, reverify using that installed
package and retain private logs. One native task invocation can make multiple model
requests; dollar cost was not returned. Three offline regressions check live consent,
synthetic fixture scoping and renewed permissions without reentering goal/password.
[Real saved-task evidence and hashes](../tests/evidence/real-saved-claude-wizard-20261115.json)
are separate from the older deterministic workflow proof. This still does not prove
restoration of a source vendor's native session identity.

The authenticated follow-up's complete local suite passed 712 tests (22 skipped),
including the five OAuth-environment regressions inherited from #34 and three new
saved-fixture/consent tests. Actual installed product-module hashes matched the
tested checkout. `git diff --check` passed.
