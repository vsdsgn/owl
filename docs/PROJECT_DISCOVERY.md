# Find and select local project sources

Follow-up 2026-11-18: the same frozen product wheel now also passes the full
installed automatic-source flow with a **real OpenCode recipient** and a guarded
free-model route on native Linux. Four unchanged task tests, 24 contract cases
and offline crypto/history verification pass without model replay. See
[the separate real-client report](AUTO_PROJECT_REAL_OPENCODE_20261118.md).
The 2026-11-17 missing-client checkpoint below remains historical.

```sh
owl projects
owl projects --json
```

The catalog extracts existing project paths from the supported local Codex,
Claude Code, Gemini, OpenCode and Hermes stores. It shows each path and the clients
referencing it. It does not require installed clients or login, start clients,
query a provider, or modify the source database. Authentication is not inferred.

In `owl` or `owl migrate --continue-task`, type **auto** at the source-selection
prompt. Choose one or several detected project numbers; Enter chooses all listed
projects, up to the existing 30-project batch limit. Then choose recipients and
review the preview before consenting. There is no per-file or per-chat selection.
The existing numeric local-folder source is unchanged. `all` retains the older
registered-export/parent-folder behavior; discovery requires explicit `auto`.
When official exports are registered, inputs such as `1,auto` combine that export
with selected discovered projects. Manual-folder and auto sources cannot be mixed
in the same selection.

Client labels describe **where a project reference was found**, not a history
filter. After approval, all supported local-client histories scoped to each chosen
project are included, as the wizard states. Unselected project trees are not
copied. The established readers still validate full session scope, lineage and
supported visible content during transfer. A catalog entry is not proof that the
history can be exported or a native session can be resumed.

## How paths are found

| Client | Catalog binding |
| --- | --- |
| Codex | `cwd` in a bounded prefix of native session metadata |
| Claude Code | `cwd` in a bounded prefix of native JSONL records |
| Gemini | `.project_root` marker; an unbound hash cannot be reversed |
| OpenCode | `session.directory` and supported session-state flags |
| Hermes | `sessions.cwd` and supported session-state flags |

JSONL records can contain conversation fields alongside metadata. A bounded prefix
is parsed to extract paths; those message fields are not returned, printed, copied
into the catalog or used as instructions. Gemini chat bodies are not opened for
discovery. SQLite queries select project/session metadata only, using the existing
read-only connection helper and a catalog authorizer that denies reads of other
tables/columns, including through a hostile view. Credential files, credential
columns, native logins and model configuration are not queried. SQLite itself may
use companion files for an existing WAL database; the main source contents are
checked unchanged in acceptance.

Known store locations come from the existing native-history resolver, including
`GEMINI_CLI_HOME`, `XDG_DATA_HOME` and `HERMES_HOME`. An explicit isolated fixture
layout can be inspected with `owl projects --stores-root /private/test-stores`:
`claude/`, `codex/`, `gemini/`, `opencode/opencode.db`, `hermes/state.db`. This flag
only changes catalog inspection; it does not register a source or alter migration
profiles. The wizard uses its ordinary source-profile environment.

Only existing ordinary directories satisfying the library's established project
marker/name rules are listed. Discovery checks marker metadata, not project file
contents. It does not scan the whole home/filesystem or guess an ancestor project
for a cwd without project markers. Symlinked metadata entries, hardlinked/special
files, relative/unsafe paths and ambiguous sampled bindings are excluded. Archived,
forked or rewound SQLite rows are not offered as active history references.

For a moved or missing Claude Code folder, the free transfer wizard offers
`claude-log`. Choose a restored project folder, one Claude Code `.jsonl` stored
outside that folder, and the previous absolute project path recorded in the log.
OWL checks that every recorded working directory is inside that earlier path
and at least one record refers to the path itself. It transfers the selected
visible history with the restored project's supported files. The log and the
old path are left untouched. Claude Desktop's web account cache is outside this
supported source format.

## Bulk selection and limits

The library accepts the chosen original paths directly, including paths under
different parents. It does not stage/reparent source files or rewrite native cwd
values. Canonical paths deduplicate references across clients. Same-named projects
get stable path-derived suffixes in their output names, shown with their source
paths in the preview, so neither overwrites the other. Overlapping parent/nested
projects must be narrowed explicitly. Output inside a selected source, even through
an ancestor alias, is rejected before asking for a passphrase or creating output.

The catalog is deliberately bounded:

- At most 100 projects in a catalog and 30 selected projects per migration.
- Per JSONL store: at most 6,000 directory entries and 1,500 candidate session files.
- Per JSONL file: first eight records, at most 64 KiB per record; total JSONL prefix
  bytes across Codex/Claude are capped at 8 MiB. Oversized or unreadable metadata is
  reported. Compressed Codex files require the existing optional Python decoder;
  no new Python3.14 acceptance is claimed here.
- At most 1,500 Gemini folders, with a 4 KiB project-path marker limit; hash-only
  layouts are reported and remain usable through manual project selection.
- At most 1,500 SQLite session rows per client, bounded path values and the existing
  SQLite query deadline. Only supported metadata columns are selected.

Warnings and `scan_complete: false` distinguish partial inspection from success.
Moved/deleted projects and unsupported layouts may be omitted. Other clients can
still contribute catalog entries when one store fails. Actual export remains
fail-closed; a corrupt source can still prevent complete history migration rather
than being silently dropped. If a project is missing, use the ordinary local-folder
source. Existing file/session/archive limits remain in force.

## Verification of frozen development d1fbe1e

- **19 new regressions PASS** on macOS/Python3.11 and native Linux/Python3.12:
  all five layouts, path deduplication, privacy, read-only source hashes, SQL-view
  restrictions, corrupt stores, links/FIFO/unsafe paths, archived/ambiguous rows,
  missing bindings/decoder, resource limits, CLI, cancellation, manual-source
  isolation, selection scope, same-name backups, mixed cloud/auto batches and
  prepared continuation history.
- **893 source-checkout tests OK, 23 skipped**, macOS arm64/Python3.11.16. The first
  complete run caught a changed historical selection-error hint; its exact wording
  was restored without altering the independent history-decision oracle. The
  targeted historical checks and final complete suite pass.
- Fixed wheel/sdist build and byte-identical sdist → wheel reproduction pass.
  Clean macOS install/update verifies all **112 installed product files**. Installed
  `owl projects --json` and `auto` → batch migration → selected-task continuation
  pass with a deterministic subprocess fixture: four contexts and three task cases.
- A network-disabled native Linux x86_64/Python3.12.16 container installs the same
  wheel and passes the 19 regressions. The native-only CPU/process guard passes.
  Its genuine source is an unchanged copy of the preserved isolated OpenCode 1.19.5
  task store/project. Installed discovery finds it without a supplied project path;
  the installed `auto` wizard exports and verifies it, then prepares continuation.
  An independent AES-GCM/Scrypt/ZIP/SHA-256 parser verifies one recipient copy and
  two exact visible messages. Original project and main source-store hashes match.
  The staged wheel initially had root-only transport permissions; only the new QA
  copy was made readable before completing installation. No user data was involved.

The Linux recipient CLI is intentionally absent: the result is **NATIVE_CLI_MISSING**
with retained exact prepared history and zero model invocations. This is discovery,
transfer and saved-preparation acceptance, not a completed real receiving-client
task. The full 893-test suite was not rerun on Linux or the extracted sdist. Earlier
real-client acceptance and the 14/20 route count remain separate and unchanged.

[Sanitized evidence](../tests/evidence/project-discovery-20261117.json).
Local artifacts: `dist/owl-project-discovery-verified`; earlier development and
historical RC artifacts are retained separately. No runtime dependency, hosted CI,
paid API, corporate source, changes to account access, merge/release/deploy or new RC promotion.

Subsequent scoped real-client trials use this unchanged product wheel:
[OpenCode on native Linux/Python3.12](AUTO_PROJECT_REAL_OPENCODE_20261118.md) and
[Codex ↔ Claude on macOS/Python3.11](AUTO_PROJECT_REAL_CODEX_CLAUDE_20261122.md).
Both verify installed `auto` selection, actual continuation and exact carried
history independently. The original missing-client result above remains historical.
