# Gemini CLI, OpenCode and Hermes CLI → Codex (2026-11-16)

Three genuine source clients each started an unfinished development task on an
isolated copy of OWL. A clean installed **Migrate and continue** wizard then moved
the project and its actual native history to fresh Codex workspaces. All three
Codex continuations completed the task and passed independent checks.

| Native source | Visible turns imported | Source regression tests after continuation | Independent history criteria | Verified recipient copies |
| --- | --- | --- | --- | --- |
| Gemini CLI 0.67.0, personal Gemini 3.8 Flash | 3 | 6 passed | 3 passed | 2 |
| OpenCode 1.19.5, `opencode/beam-free`, no provider credentials | 2 | 3 passed | 3 passed | 2 |
| Genuine Hermes CLI, personal Gemini 3.8 Flash | 2 | 3 passed | 3 passed | 2 |

## Task and evidence of history use

Each source inspected actual `inspect_pending` and nearby tests in OWL revision
`54b907237518d1a2406a5018f7fc915edf0c5656`. It could read files and write only the
precreated `tests/test_reverse_pending.py`; it could not implement the fix, run a
terminal, search unrelated projects or execute tests. The source generated tests
for the real bug: a changed/added pending workspace was accepted before a model
call. Independently run tests on all three original copies demonstrated the bug.

An exact error-format/privacy agreement existed only in the new source conversation,
absent from every source file and the receiving goal. Codex had to recover it from
the transferred visible history. Three independent cases per recipient checked
changed/added counts, exact historical wording, omission of private paths and
preservation of unfinished user edits. All nine passed. A native success receipt
alone was not treated as evidence that the task was complete.

Each handoff used its own `install.sh`/venv and actual installed `owl` over a PTY:
menu 6, local source library, recipients 1,2, one backup-passphrase pair, continuation
target Codex and explicit edit consent. Only the implementation and regression
test changed in each recipient copy; no files were added. The installed package
verified both recipient contexts, encrypted backup, one genuine source session
and the post-task workspace. Final offline verification with the current readers
reproduced exactly the messages used in the successful live transfers.

Source project hashes and native journal/database bytes remained unchanged.
Native stores stayed in the private test profiles; OWL did not stage raw stores
in portable archives. No existing personal/corporate history or Asya data was
selected. Private logs and stores remain local; the repository records hashes,
counts and unsigned acceptance results only.

## Problems found and fixed

- **Missing source discovery.** Main CLI/wizard history import accepted only Codex
  and Claude. The separate strict OpenCode text codec and Hermes staging exporter
  could not read these real sessions. Added bounded readers to the existing
  discovery/projection path, keeping strict codecs unchanged. Gemini uses bound
  journals/snapshots; OpenCode and Hermes use read-only scoped SQLite snapshots,
  including WAL rows. Scope is checked again inside the selected transaction.
- **Gemini journals contain revisions.** Actual Gemini output repeated message IDs
  while tools completed. The reader folds revisions instead of duplicating turns;
  unknown semantic patches, role changes and compaction are rejected.
- **Native state is broader than portable visible text.** Omitted tools, reasoning,
  revisions, metadata and nonfinal turns are counted explicitly: 58 records/blocks
  for Gemini, 55 for OpenCode, 13 for Hermes. These are omission counts, not numbers
  of lost conversations. Credentials/configuration columns are not selected.
- **One source-generated OpenCode test had a wrong CLI expectation.** It expected
  `public_cli.main` to raise; the public CLI returns exit code 2 on rejection. Codex
  corrected that assertion while retaining model-not-called and edit-preservation
  checks. Gemini/Hermes recipient tests gained additional CLI preflight checks.
  Reviewed test changes were not a weakening of the task criteria.

The task's implementation fix already exists on the base branch from the earlier
Codex/Claude acceptance. This PR adds the missing source readers and reverse-route
acceptance; it does not replace that working implementation with three variants.
See [source store contract and limits](AUTO_NATIVE_SESSIONS.md).

## Reproduce

Explicit `--live` is required for either phase. The source phase creates a new
private test root and persists a real native session; the handoff phase reuses
only that matching source and rejects changed hashes. It never fabricates a
native journal or database.

```sh
python3 tests/qa_reverse_clients.py --live --source gemini --phase source
python3 tests/qa_reverse_clients.py --live --source gemini --phase handoff \
  --evidence-root /private/printed-source-root
# Repeat with --source opencode and --source hermes, each with its own source root.
```

`--gemini-auth-home`, `--hermes-runtime` and `--codex-home` select existing authorized
personal auth/runtime locations. Source HOME/XDG/Hermes profiles remain isolated;
credentials are not copied into them. OpenCode uses pure mode and a free model.
There were three source and three receiving CLI task invocations, with no repeated
native attempt. Each task can make several provider requests; dollar costs were
not available. Additional verification made no model calls.

The shared runner now also supports `--target claude` and bounded `--attempt` names.
New handoff artifacts use `<source-root>/handoffs/<target>-<attempt>/`; these recorded
Codex runs remain at their original paths. See the subsequent
[Claude acceptance](REAL_THREE_CLIENTS_TO_CLAUDE_ACCEPTANCE.md).

Validation includes 16 native-store regressions (scope, revisions, redaction,
read-only queries, WAL, schema/lineage rejection, size/row bounds, change detection
and all-source unified import) plus four QA isolation/routing/consent checks.
The final full local suite passed **765 tests (22 skipped)**; `git diff --check`
passed. Installed live runs preceded final scope/part-link hardening; final readers matched
all transferred messages offline, and the final suite covers the hardened path.

[Recorded unsigned evidence](../tests/evidence/real-three-clients-to-codex-20261116.json).
This proves continuation of these real OWL tasks in new Codex sessions, not original
native-session identity restoration, tool/hidden-reasoning/auth migration or
independent external-user acceptance.
