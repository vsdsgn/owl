# Clean installation and the complete migration wizard — 2026-11-15

A fresh isolated install passed the real terminal menu **6. Migrate and continue**,
including an actual OpenCode/free-model task after transfer. This closes the gap
between source-level CLI tests and the installed interactive user workflow.

## Exercised workflow

- Installed from the trusted checkout using the actual `install.sh` into a new
  private venv and bin directory. The command ran from an empty working directory,
  without source PYTHONPATH. The imported OWL module was verified to come from the
  installed site-packages, and its hash matches the tested source.
- Created two synthetic projects and a project-scoped Codex history in an isolated
  HOME. The task's random format requirement exists only in that history.
- Drove the actual installed `owl` executable over a pseudo-terminal: selected
  menu 6, local sources, Gemini/OpenCode recipients, disclosure consent, one backup
  passphrase with confirmation, the second project, OpenCode, task and new-file
  permission. No repeated passphrase prompt was needed after the transfer.
- Four recipient workspaces and encrypted project backups were verified. The live
  client then created exactly approved `src/tickets.py`, changing no existing files.
  Three separately executed output checks passed.
- Reverified the encrypted library and all four recipient copies using the installed
  package after the task. Original source/project-history hashes stayed unchanged.
  The passphrase and the random history marker were absent from terminal output.

[Local unsigned evidence and artifact hashes](../tests/evidence/clean-migrate-continue-20261115.json).

## Reproduce

```sh
python3 tests/qa_clean_migrate_continue.py --repo .
python3 tests/qa_clean_migrate_continue.py --repo . --live
```

Default mode uses a deterministic subprocess fixture, **not** a model: it checks
installation, encryption, menus and permissions end to end. `--live` uses the real
OpenCode free model via the product's clean native profile and exact file policies.
Both retain temporary fixture/log/receipt directories at the printed evidence path.
Installation can download build dependencies and the existing secure extra; default
mode means zero model inference, not a network-free package installation.

The runner isolates HOME, OWL installation/config and source stores, excludes user
PYTHONPATH and Python-home overrides, and disables pip config inheritance. It does
not access real browser/account history, corporate sources or Asya. The PTY driver
checks prompt boundaries, enforces a timeout and retains final terminal output.

## Defect corrected

The root interactive `owl` command discarded the wizard result and always returned
exit code zero, even when a native agent failed. It now uses the same continuation
outcome-to-exit-code mapping as `owl migrate --continue-task`. A failed native call
returns nonzero while preserving the verified migration, backup and private evidence.
Cancelling after migration preserves the backup and starts no native process.

Four offline regressions include genuine PTY success, client exit failure,
post-transfer cancellation and setup/provider status propagation. They use generated
source/history and a fake native process; they need no network installation or model.
The separate clean-install/live evidence above is the real client acceptance.

## Boundaries

The initial live run selected OpenCode; Gemini recipient copies were verified but not
invoked by this wizard test. Other live client routes have their own acceptance
records. This is a new session from transferred history, not source-session identity
restoration. Tool policies are not OS sandboxes, and a free-model response does not
constitute an independent billing reconciliation. No public-beta or independent
external-user trial is claimed.

Validation: full local offline suite passed 686 tests (22 skipped). All four new
PTY/status regressions passed. The installer required no product changes for the
verified macOS/Python 3.11 path; the product fix concerns root-menu exit status.
`git diff --check` passed.

## Gemini and Hermes follow-up — 2026-11-15

Separate clean installs passed the complete PTY wizard with **real Gemini CLI** and
**real Hermes CLI**, both using authorized personal Gemini 3.8 Flash. Each selected
the Tickets project after transferring two projects to two recipients, created
only `src/tickets.py`, and passed three independent output checks. All four migrated
contexts and both encrypted project backups were reverified after coding. Originals
and source-history hashes remained unchanged; neither passphrase nor random history
marker appeared in terminal output. No second passphrase request followed transfer.

[Recorded Gemini/Hermes evidence and hashes](../tests/evidence/clean-gemini-hermes-wizard-20261115.json).

```sh
python3 tests/qa_clean_migrate_continue.py --live --agent gemini
python3 tests/qa_clean_migrate_continue.py --live --agent hermes
```

Optional `--gemini-auth-home /personal/home` and `--hermes-runtime /installed/hermes-agent`
select the trusted native credential source and runtime. They default to the invoking
user's locations before the test creates its isolated HOME. The runner never copies
auth state or user config. It verifies the selected target in the actual receipt,
so choosing the wrong menu number cannot be accepted as another client's success.
Default deterministic fixture mode remains OpenCode-only and is not real inference.

The exposed assumption was that both runtime discovery and credential storage were
under the source-discovery HOME. Product launchers now accept explicit
`OWL_HERMES_RUNTIME` and `OWL_GEMINI_AUTH_HOME` overrides. Auth-home affects only the
native key loader, not project/session scanning. Hermes executes code from the
selected install with a separate generated HERMES_HOME, never the runtime's working
profile or Asya state. Normal installations retain their previous defaults.

Four offline location regressions cover credential/source-home separation, clean
profile selection, missing-runtime failure without fallback and target selection.
As before, these are instrumented real clients under tool policies, not OS-sandbox
certification or native source-session reconstruction. Dollar costs were not returned.

Follow-up validation: the complete offline suite passed 690 tests (22 skipped),
and all four new location/selection regressions passed. Both real live runs used
separately installed packages whose launcher-module hashes match the tested source.
`git diff --check` passed.
