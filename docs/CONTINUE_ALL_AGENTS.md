# Continue tasks through OWL's main CLI and wizard

OWL now prepares and launches Codex, Claude Code, Gemini CLI, OpenCode and Hermes
CLI through the existing `owl continue` commands. The source transfer is verified
before creating a fresh workspace; model invocation and write approval remain
separate explicit decisions.

```sh
owl continue start /private/project.owltransfer --to gemini \
  --destination /private/new-run --goal 'Complete the pending function' \
  --acknowledge-private-history --approve-model-call --approve-workspace-write
```

Use `--to opencode` or `--to hermes` for the other new routes. Omit the write flag
for read-only analysis. Omit `--approve-model-call` to prepare without inference.
`owl continue from-project --project /path/project` supports the same five targets,
so no intermediate file selection is required. Native history comes from
supported project-scoped Claude/Codex JSONL, Gemini journals and OpenCode/Hermes
SQLite sources. See [native source boundaries](AUTO_NATIVE_SESSIONS.md). The original session ID is not
restored.

## Interactive migration and continuation

Run `owl` and choose **6. Migrate and continue**, or run `owl migrate --continue-task`.
Select sources and recipients as usual, approve the transfer and enter the backup
passphrase once. After verification, select a local project and recipient (automatic
when there is only one), enter the task and approve a native call and optional
edits. OWL authenticates the project's encrypted backup and prepares the new
continuation without asking for the passphrase again or exporting generated
recipient metadata.

A failed/cancelled native start retains the verified migration. Its result is not
rolled back with a provider error. The continuation directory retains an owner-private
plaintext source archive and working copy; the migration backup remains encrypted.
Cloud-only migrations prepare reference contexts; this automatic continuation flow
currently requires a local project. The existing **4. Continue task** menu also
supports all five agents for source projects and `.owltransfer` archives.

If setup blocked the call before it started, **7. Run prepared task** reuses the
saved preparation with fresh permissions. `owl continue pending OUTPUT` verifies
it without inference; add `--approve-model-call` to explicitly start the client.
An attempted call cannot be repeated. See [recovery details](PREPARED_CONTINUATION.md).

## Native setup and permissions

| Target | Model/auth used by the new route | Boundary |
| --- | --- | --- |
| Gemini | Personal Gemini API-key auth, `gemini-3.8-flash` | Clean profile, exact file-policy paths |
| OpenCode | `opencode/beam-free`, no copied provider credentials | Clean HOME/XDG, `--pure`, exact file permissions |
| Hermes | Real installed CLI, personal Gemini API-key auth, `gemini-3.8-flash` | Clean profile, safe-mode and fail-closed native file-dispatch gate |

Gemini/Hermes accept an existing `GEMINI_API_KEY` environment variable. For stored
personal Gemini keys, OWL can use the installed Gemini CLI's native `loadApiKey`
module and pass the key only through child memory. This is version-dependent;
unsupported layouts produce a setup-needed result with zero attempted model calls.
No credential store is copied. Hermes uses its standard local install
at `~/.hermes/hermes-agent` with its venv, or the explicit `OWL_HERMES_RUNTIME` directory; it never uses Asya configuration or state.
The wizard identifies the Hermes/Gemini provider relationship before approval.

The three new launchers expose file operations only. Read-only is the default.
Hermes also offers a bounded unique literal `patch` in an already approved file;
multi-file/V4A payloads, replace-all and additional paths are rejected before native
dispatch. This avoids rewriting an entire large file for a small function change.
Approved writes can edit **existing project files**. For Gemini, OpenCode and Hermes,
repeat `--create-file relative/path.py` to permit up to 32 exact new file paths.
Neither mode permits changing agent instructions or OWL metadata. These limits are enforced before
native dispatch, not inferred from successful exit codes. Gemini/OpenCode/Hermes
boundaries are tool policies, not OS sandboxes. Arbitrary names containing wildcard
characters cannot be represented safely in OpenCode's policies and fail before a
model call. Timeouts stop the whole native process group. Each output permits one
attempt; uncertain or completed attempts are not automatically retried.

## Verification and receipts

Each run retains private stdout/stderr, a last answer and a receipt in `evidence/`.
Provider errors, incomplete structured results and empty answers are not treated
as successful continuations. Workspace changes are checked against the prepared
manifest. Receipts intentionally keep `task_completion_independently_verified=false`:
OWL cannot decide whether an arbitrary user task is correct merely from client exit
status or file changes. Use the project's own tests for that decision.

On 2026-11-14 the actual **public CLI** `owl continue start` passed with all three
new routes on separate synthetic history-only tasks. Each native client changed
only `tickets.py`; three independent output checks per client passed, and originals
were preserved. See [local unsigned evidence](../tests/evidence/product-continuation-20261114.json).
The receipts correctly do not claim automatic independent verification; the QA
runner performed those checks separately.

Reproduce offline with `PYTHONPATH=. python3 tests/qa_product_continue.py --agent gemini`
(or `opencode`/`hermes`); `--live` explicitly permits native provider usage. Source
discovery is isolated to generated test stores. Earlier QA-only runtime probes remain
available; the public CLI evidence above exercises the installed product modules.

No public beta, universal credential/tool migration or original-session resumption
is implied. Native provider availability and costs remain external; dollar costs
were not returned by these public-CLI probes.

Validation: full local offline suite 675 tests passed (22 skipped). Final focused
checks passed: 9 product-continuation tests, 9 native-client/credential/timeout guards,
and 19 wizard tests. The wheel builds with its native key bridge included, and
`git diff --check` passes. Failed CLI continuations return a nonzero exit code;
client SDKs may still perform internal provider requests/retries within one OWL
native invocation.

## Creating an artifact or module while continuing

```sh
owl continue start /private/project.owltransfer --to opencode \
  --destination /private/new-run --goal 'Create src/helper.py using prior decisions' \
  --acknowledge-private-history --approve-model-call --approve-workspace-write \
  --create-file src/helper.py
```

The option is supported by `start`, `from-project` and `run` for Gemini, OpenCode
and Hermes. It requires both model-call and workspace-write approval. The wizard
asks for new paths only when writes are approved for these clients; Enter keeps
creation disabled. Existing Codex/Claude behavior is unchanged.

Paths must be exact, relative and previously absent. OWL creates necessary ordinary
parent directories inside the fresh workspace; it never pre-creates the file.
Wildcards, traversal, absolute paths, symlinks, hidden/configuration paths, agent
instructions, credential filenames, OWL metadata and conflicting parent/file names
are rejected. An unapproved new file detected afterward makes the receipt fail,
even when the client exits zero. The receipt records `approved_new_files` when used.
The permission is not a correctness check: run the project's own tests on the new code.

Reproduce the history-only creation probe with
`PYTHONPATH=. python3 tests/qa_product_continue.py --agent opencode --new-file --live`
(or Gemini/Hermes). It requires one new file, zero changed existing files and three
independent output checks, with the original project preserved.

The new-file scenario passed through the public CLI on real OpenCode, Gemini and
Hermes: exactly `src/tickets.py` added, zero existing files changed, three independent
output cases per client passed and originals preserved. [Recorded evidence](../tests/evidence/product-new-files-20261115.json).
The initial Gemini attempts failed its regex-policy safety checks; they are recorded
as failures. Policies now use one short exact-path rule per file, without quantified
optional groups, so the native validator retains read/write tools even for larger
inventories. Long/unsupported paths fail during setup rather than broadening access.
The current fix is local to policy generation; no provider retry or fallback loop
was added. Dollar costs are unavailable.

New-file validation: full offline suite 682 tests passed (22 skipped); the final
seven-test creation suite also passed after confirming repeated attempts are
blocked before revalidating newly created paths. Wheel build/resource checks and
`git diff --check` passed. No existing source file or production service was changed
by the live acceptance fixtures.

## Installed interactive acceptance

The complete **Migrate and continue** menu now has a clean-install PTY acceptance
with a real OpenCode free model: two projects, two recipients, one passphrase with
confirmation, selected-project continuation and independently tested new file.
See [clean installation and wizard acceptance](CLEAN_MIGRATE_CONTINUE_ACCEPTANCE.md).
Native failures now return a nonzero status from the root `owl` menu as well as
from the direct continuation commands; successful migrations remain available.

Gemini and Hermes also passed the complete clean-install interactive wizard in
separate runs (not just direct CLI entrypoints). If OWL itself uses an isolated
HOME, `OWL_GEMINI_AUTH_HOME` can name the explicitly authorized personal credential
home for the native loader. This does not change session discovery or load that
home's MCP/project configuration. `OWL_HERMES_RUNTIME` can select an installed
runtime while its live profile remains isolated. See the follow-up evidence in
[CLEAN_MIGRATE_CONTINUE_ACCEPTANCE.md](CLEAN_MIGRATE_CONTINUE_ACCEPTANCE.md).
