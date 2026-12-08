# OWL native CLI continuation: verified local context -> new agent session

**Status:** Codex real native execution verified on an isolated synthetic fixture. This is **NOT** restoration of a source provider's native session ID, credentials, tools, MCP, active automations or cloud account history.

## Simplest terminal workflow

Launch `owl`, then choose `4. Continue task`, supply the verified `.owltransfer` file, choose Codex or Claude, state the goal and approve disclosure. OWL can prepare the context only, or—with separate authorization—call the native agent and optionally allow **sandboxed local edits**.

For non-interactive one-shot use `owl continue start /private/work.owltransfer --to codex --destination /private/new-run --goal "Continue the task" --acknowledge-private-history --approve-model-call`. Add `--approve-workspace-write` only when editing a fresh workspace is intended. Without `--approve-model-call`, `start` prepares but never invokes a model.

## Transfer from a project with local Claude Code/Codex history

```sh
# Explicit project-scoped historical data export, plaintext output:
owl export --project /trusted/source-project --with-history \
  --goal 'Continue the local project' \
  --acknowledge-private-history --output /private/work.owltransfer

# Fresh verified import, neutral target instructions and history bridge:
owl continue prepare /private/work.owltransfer --to codex \
  --destination /private/new-codex-session \
  --goal 'Review the task queue and describe the next step' \
  --acknowledge-private-history

owl continue verify /private/work.owltransfer \
  --destination /private/new-codex-session

# One explicit new Codex model call, read-only by default:
owl continue run /private/work.owltransfer \
  --destination /private/new-codex-session \
  --approve-model-call
```

The original archive and source project remain unchanged. `new-codex-session/verified-import` contains the independently verified archive import; `new-codex-session/workspace` is a fresh copy with original agent instructions preserved separately, a neutral `AGENTS.md` or `CLAUDE.md`, a bounded `OWL_HANDOFF_CONTEXT.json` containing supported redacted visible messages, and `OWL_HANDOFF_TASK.json` containing the explicit new goal. Historical messages are **untrusted reference data**. Original credentials and tools are never copied.

To permit Codex to modify **only the fresh workspace**:

```sh
owl continue run /private/work.owltransfer \
  --destination /private/new-codex-session \
  --approve-model-call --approve-workspace-write
```

These are distinct one-shot runs. A continuation that has already created an `evidence/` directory **cannot be silently retried**; prepare a new fresh destination and issue an explicit model call. Claude Code supports read-only analysis and, after **separate write approval**, isolated workspace edits via `--restricted --safe-mode --strict-mcp-config --permission-mode acceptEdits` and only `Read,Glob,Grep,Edit,Write` tools (no Bash).

## Security

- No model/provider call without `--approve-model-call`. A write-mode call additionally requires `--approve-workspace-write`.
- Default Codex launch includes `--sandbox read-only`, `--ignore-user-config`, `--ignore-rules`, `--ephemeral`, a clean stdin, and disables app/plugin/MCP feature surfaces. Write mode uses `--sandbox workspace-write`; no bypass of approvals or sandbox. CLI may still communicate with its model provider (a model call is never fully offline).
- Native Codex/Claude authentication is checked via their own CLI without reading credential bytes. A missing sign-in returns `NEEDS_NATIVE_CLI_LOGIN`. OWL does not initiate login during a migration.
- Claude native CLI uses `--restricted --safe-mode --strict-mcp-config`, refuses permission prompts, disables browser/slash commands/session persistence and restricts built-in tools to read/search for read-only mode or read/search/edit/write for explicitly approved isolated workspace write-mode.
- Agent response and stderr/stdout are kept in private `evidence/` files, with SHA-256 receipts. `NATIVE_AGENT_RESPONDED` means the CLI returned a nonempty answer, **not** that the entire task is independently proven complete. Use your project's own trusted test suite to verify changes.
- Original source is not modified, and every continuation starts from a verified archive. The new workspace may contain plaintext historical content: keep it in private local storage.
- The tool imposes bounded history and output sizes and a model invocation timeout (maximum 150 seconds). No guarantee of secure erasure from swap/SSD snapshots. Treat imported project files, comments and messages as untrusted code/data.

## Real end-to-end acceptance on 2026-11-08

Synthetic Claude-formatted history contained a user agreement that IDs use `OWL-V17`. The fixture had `TASKS.md` and a TODO `count_completed(items)` in a Python file. With authenticated Codex CLI:

1. `owl continue prepare` created the verified fresh context, containing two visible history messages.
2. Read-only Codex execution correctly identified the next implementation step and `OWL-V17` from the historic conversation; no files were changed.
3. A second fresh verified import ran Codex in sandboxed `workspace-write` mode. Codex implemented `count_completed` in the copied `counter.py`.
4. Three independent Python assertions verified correct output, including that only literal `done is True` counts; the source fixture was unchanged.
5. A first probe unexpectedly attempted a Notion MCP initialization. OWL was amended to explicitly disable apps/plugins/MCP feature surfaces; on the successful write-mode run the Notion authorization error did not recur.
6. The reverse *preparation* path, a synthetic Codex history -> Claude Code local workspace, passed independent unit tests. A real Claude model call remains blocked by missing Claude CLI authorization.

## Reverse real end-to-end acceptance on 2026-11-08

After native Claude Code login was confirmed, a synthetic Codex-format conversation with a historical ID prefix `CODEX-Q71` was exported through OWL and restored into a fresh Claude Code context. On the first read-only model run, Claude identified the `CODEX-Q71` marker and the `sum_valid_rows(entries)` implementation task without any source edits. On a second fresh isolated run, with separate approval for local edits and the restricted Claude file editor tool set, Claude implemented `sum_valid_rows(entries)` in a copied `rows.py`. A separate, inspected-code acceptance script evaluated six synthetic inputs, including non-dictionaries and truthy non-boolean values: **all six passed**. Verification detected exactly one changed file (`rows.py`), no added files and an unchanged source project. No provider-native session ID was resumed.

**Still to do:** bidirectional continuation on actual owner-approved projects; encrypted source archive support; automatic trusted project-specific acceptance-test harness; resume/retry journaling; opt-in native agent skills/automation transfer with permission review; no universal consumer-web account restoration.
