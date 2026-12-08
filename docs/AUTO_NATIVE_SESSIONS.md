# OWL unified project + native visible session transfer

Status: static project and project-scoped **visible** conversation projection from
Claude Code, Codex, Gemini CLI, OpenCode and Hermes CLI. Not native agent/session
resumption. Real reverse wizard acceptance is documented in
[three sources → Codex](REAL_THREE_CLIENTS_TO_CODEX_ACCEPTANCE.md) and
[three sources → Claude Code](REAL_THREE_CLIENTS_TO_CLAUDE_ACCEPTANCE.md).

## One installable command

```sh
owl sessions scan --project /path/to/my-project
owl export --project /path/to/my-project --with-history --goal "Continue this project" --acknowledge-private-history --output /private/my-project.owltransfer
owl verify /private/my-project.owltransfer
owl import /private/my-project.owltransfer --to codex --destination /new/workspace
owl transfer verify-import /private/my-project.owltransfer --destination /new/workspace
```

The first command returns hashed session IDs and size/type metadata only, without message text or native paths. The export requires a *separate explicit consent* because conversation history is private.

The single .owltransfer archive contains one verified .owlproject snapshot plus up to 12 redacted, project-scoped .owlpack visible-history projections and an SHA-256 manifest. Imports produce project/ and sessions/<hashed-id>/, with target-specific AGENTS.md, GEMINI.md, or CLAUDE.md instructions treating historical content as untrusted data.

## Boundaries

- Automatically: project file selection, supported local visible-history discovery/projection, integrity reports and fresh target workspace. The CLI, local bulk migration and interactive wizard share these readers.
- Not automatically: native session IDs, hidden reasoning, tools, tool outputs, credentials, OAuth, deployed automation/jobs, or session runtime restoration.
- Codex .zst archives are supported when the Python 3.14+ standard-library Zstandard decoder is present (as on the Mac test host); otherwise they are counted as unsupported exclusions.
- Session selection is restricted to cwd/project bindings matching the selected project or its descendants; mixed-project records are denied. Max 12 sessions, 1000 visible messages/session and 3MiB visible output. File sources and selected SQLite rows are bounded at 64MiB, SQLite cells at 2MiB; database size is not the selected session size.
- Token redaction covers common key patterns but is NOT a guarantee against confidential data or sensitive conversations. The transfer is PLAINTEXT, not encrypted. Do not export corporate/private material to an unapproved recipient.
- No network or LLM calls. Never overwrite targets. No shell/tool replay. SHA-256 establishes local integrity, not vendor authenticity.

## Native source stores

| Client | Default local source | Accepted projection |
| --- | --- | --- |
| Claude Code / Codex | `~/.claude/projects` / `~/.codex/sessions` | Existing scoped JSONL readers; Codex Zstandard when available |
| Gemini CLI | `${GEMINI_CLI_HOME:-$HOME}/.gemini/tmp/*/chats` | 0.67.0 JSONL journals and legacy JSON snapshots, verified `.project_root` + `projectHash` binding |
| OpenCode | `${XDG_DATA_HOME:-$HOME/.local/share}/opencode/opencode.db` | 1.19.5 scoped sessions, user text and final assistant text parts |
| Hermes CLI | `${HERMES_HOME:-$HOME/.hermes}/state.db` | Scoped sessions, active visible user/final assistant turns |

Gemini repeated message IDs are revisions: the last record wins in original ID
order. Metadata-only `$set` records are counted and omitted; unknown semantic
patches and role-changing revisions are rejected. Forked, archived or rewound
SQLite sessions are reported as exclusions; active compacted histories are
rejected. Tool calls/results, reasoning and non-text parts are omitted and counted.

SQLite opens with `mode=ro`, `query_only` and bounded snapshot queries, retaining
WAL visibility without checkpoints or raw database copies. Project scope and
lineage are rechecked inside the selected read transaction. Credential/configuration
columns are never selected. Unrecognized schemas fail with an error rather than
silently yielding a complete-history claim.

`source_fingerprint_kind` distinguishes raw native file bytes from a
`selected-visible-session` fingerprint for SQLite. The latter hashes only the
selected public projection and loss counts, **not the entire database**; unrelated
session activity need not invalidate it. Exports recheck that fingerprint before
publishing. Loss counts can include revisions and omitted metadata, so they are not
a number of lost conversations. No vendor authenticity is established.

For explicit fixture discovery, `--store-root` expects `claude/`, `codex/`,
`gemini/` (the tmp directory), `opencode/opencode.db` and `hermes/state.db`.
This does not change credentials or native login.

## Optional Paperclip adapter

OWL works independently of Paperclip. The separate optional adapter was verified in staging. A new **operator-created, private-job v2** format can prepare a one-shot ".owltransfer" export/import, but only with BOTH `explicit_operator_approval=true` and `acknowledge_private_history=true`, a bounded goal, and explicit workspace/output roots. Default heartbeat still performs no jobs. Automated private-history jobs are NOT enabled in Paperclip; Board authentication, encryption and restricted storage must be approved first. No production Paperclip agent was registered.

## Next gates

Standalone real fresh-agent continuation and encrypted bulk backups are verified separately. Remaining work includes encrypted one-file transfers, pre-export loss preview, validated skills/automation descriptors, signed receipts and independent external-user acceptance.
