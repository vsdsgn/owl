# OWL CLI onboarding and bulk migration (MVP slice)

OWL runs locally without Paperclip, an OWL server, or an OWL account. The interactive terminal UI is deliberately minimal. It uses installed local agent CLIs and user-supplied official cloud data exports. It is NOT a universal OAuth client for consumer ChatGPT/Claude/Gemini web histories.

## Install / update on macOS or Linux

From an authorized checkout of this repository:

```sh
./install.sh
owl
```

The script creates an isolated Python virtual environment at `~/.local/share/owl/venv`, installs the package with its `secure` extra, and places an `owl` symlink in `~/.local/bin` when free. It never overwrites an existing unrelated `owl` command or symlink. You may override `OWL_PYTHON`, `OWL_INSTALL_ROOT` and `OWL_BIN_DIR`. On Windows, use Python 3.11+ with a venv and `pip install '.[secure]'`; the shell installer does not support Windows.

## Primary interactive UX

- `owl`: menu — Connections, Register cloud export, Migrate all, Continue task, Native CLI sign-in, Exit
- `owl status`: non-sensitive local inventory (CLI existence, local data availability, whether official cloud export paths were registered)
- `owl status --json`: machine-readable connection inventory
- `owl connect add chatgpt-web --export /private/chatgpt.zip` (also `claude-web`, `gemini-web`)
- `owl connect check codex` or `owl connect check claude`: run vendor native auth-status check without displaying output/secrets
- `owl connect login codex --confirm-native-login`: explicitly launch native Codex OAuth login. Claude uses `owl connect login claude --confirm-native-login`. No tokens are stored in OWL. For Gemini CLI, launch `gemini` and choose the provider's own Google sign-in; OWL does not launch an agent with tool permissions silently.
- owl migrate: one combined wizard for selected registered ChatGPT/Claude/Gemini exports and/or one local project library, followed by one target-agent selection, one confirmation and passphrase, and verified encrypted backups/local contexts. Recipient input all selects all five agents. Web accounts are NEVER modified.

Cloud sources: ChatGPT/Claude official JSON or ZIP, Gemini Takeout JSON/ZIP. For consumer accounts OWL merely stores a pointer to the official export — NOT a login session. Official web history is not unlocked by CLI OAuth. On supported personal ChatGPT accounts, export from Settings > Data controls. Managed Business/Enterprise workspaces may not offer self-service exports.

Local sources: all recognizable project directories directly inside the explicitly selected parent folder. OWL never enumerates a user's entire home directory by default. The destination wizard always states that local files are not native cloud accounts, task boards, or resumed sessions.

## Mixed-source bulk migration

The main owl menu has one Migrate all option. It lists available registered web exports and an optional local directory. Enter defaults to all registered web exports; local project data requires choosing that option and naming the project-library parent. Both types may be selected together. Then choose recipient numbers (1,2 for Claude Code/Codex) or all for five local recipient types.

Review counts, omissions and limitations; type YES to approve sharing all supported private data with the selected local agents. One password encrypts both source categories. After verification, OWL prints exact paths under cloud/recipients/agent and projects/recipients/project/agent/project. These are separate new local contexts, NOT native web account restored chats/tasks or original native agent sessions. A failure rolls back the fresh output folder.

Use owl migrate --routes for a capability matrix without reading exports.

## Privacy and verification

- The registry `~/.config/owl/connections.json` contains only paths to explicitly registered user-provided export files. It is owner-only (`0600`) under a private (`0700`) folder; no OAuth tokens, cookies or API keys are read or stored by OWL.
- `owl connect check` asks supported installed CLI tools for their status, discards native stdout/stderr, and returns a boolean-style result. It is not an assertion of web-chat API access.
- The wizard shows project/conversation/task candidate counts and source losses without printing private messages. It transfers all selected source objects, with no per-object review; this is an explicit full-disclosure choice.
- The final source collection/backups are encrypted AES-256-GCM and verified, but recipient context directories are **plaintext**. Transient private staging may contain plaintext during operation, and removal is not secure forensic erasure.
- A local destination is a new context workspace. No native task objects, cloud projects, ChatGPT/Claude/Gemini consumer chats, or credentials are migrated. A target that is not installed can still receive a folder, but OWL explicitly labels it files-only.
- The user must grant consent before private data is read and moved. Partial transfers never overwrite existing outputs.

## Gemini task execution beta acceptance (synthetic only)

Run `python3 tests/qa_gemini_task_handoff.py` for a **no-model** offline source-to-Gemini context integrity test. With an authorized Gemini CLI sign-in, `python3 tests/qa_gemini_task_handoff.py --live` explicitly calls the native model, which can consume provider usage.

In live mode the script runs in a disposable project clone, via the existing encrypted OWL library migration, and asks Gemini to implement `count_done` in one file. A temporary, explicitly supplied tool policy denies every tool except reading and writing the exact target file. This is **tool-level confinement, not an OS sandbox**: in our Workspace OAuth setup the OS sandbox lost authentication and could not invoke the model. The test independently runs two Python unit checks, validates that only `counter.py` changed, and verifies the original source hashes. Neither cloud account chat history nor existing agent session IDs are restored.

Verified on Mac with Gemini CLI 0.67.0: both offline and live modes passed, including independent tests and unchanged original. Codex CLI's later *write* probe hit the provider error `Your workspace is out of credits`; existing read-only proof remains valid. OpenCode CLI 1.19.5 is installed and OWL can prepare its context, but live model reading/continuation is still **unverified**: merely listing free models or an exit code of zero is not proof of context ingestion.

## OpenCode context continuation acceptance (2026-11-10)

Use the QA script at tests/qa_opencode_handoff.py to verify an encrypted synthetic project transfer offline. Add --live to explicitly invoke a free OpenCode model and require it to read actual imported README/TASKS, report their marker and pending function name, and leave source/recipient bytes unchanged.

OpenCode 1.19.5 with model opencode/beam-free passed the read-only handoff in a clean, temporary HOME/XDG runtime with --pure and denied shell/network/edit permissions. Earlier inherited user-global skills/config made the test inconclusive; no claim is made for them.

Task execution is a separate gate. tests/qa_opencode_task_handoff.py provides an opt-in write-task test in a disposable imported workspace with granular edit permissions limited to one file and independent unit tests. The first free-model run exceeded its timeout without writing; this is NOT verified task execution.

### Long visible-history limits

tests/test_long_history_acceptance.py validates 8 scoped synthetic Codex sessions / 960 visible messages in BOTH Gemini and OpenCode, with redacted credentials and omitted tool/reasoning records. At 13 project sessions OWL refuses export before publishing an archive. Existing limits include 12 source sessions per unified transfer, 1000 visible messages per session and 2 MiB aggregate history for native continuation. This is redacted historical reference, not lossless native session restoration; users must review omissions and counters.

## Unfinished gates

1. Authorized native destination adapters and real continuation verification in recipient agent sessions.
2. Full cloud import/export workflows under supported provider APIs; no unsupported browser/scraping tricks.
3. Real task metadata, attachments, agent skills and automation descriptors, without replaying effects by default.
4. Resumeable/retryable large imports, streaming source exports beyond current 64MiB, progress indicator and journal.
5. Cross-platform signed installer/releases, automated integration testing on clean macOS/Linux/Windows.

## Acceptance

`tests/test_quickstart.py` verifies registration, no secrets in config, symlink protection, connected source discovery, no-consent refusal, bulk two-source cloud migration into two local workspaces, two local projects into two agents, read-only status, and top-level CLI commands. Tests are synthetic; they do not call providers or modify any real account.


## Real clean-install first-user acceptance test (2026-11-09)

Run from a trusted OWL checkout on macOS/Linux:

```sh
python3 tests/qa_first_run_cli.py --repo .
```

This installs OWL into a fresh isolated temporary virtual environment, creates only a synthetic ChatGPT ZIP export and a synthetic project, registers the ZIP, drives the real interactive `owl` terminal menu through a pseudo-terminal, and verifies four recipient contexts (one cloud-context and one local-project workspace for both Claude Code and Codex). Source file hashes must be unchanged. Temporary files are removed on success, preserved with their path on failure for debugging. No real messages, stored secrets, user files, external automations or cloud account APIs are touched.

Optional, **explicitly provider-billable and requiring native Claude/Codex sign-in**:

```sh
python3 tests/qa_first_run_cli.py --repo . --live
```

The live mode asks both installed native CLIs to read the synthetic project's README/TASKS and report the known marker `OWL-QA-7` and pending function `count_done`. Codex is restricted to its read-only sandbox (read-only local file commands permitted); Claude uses its read/search-only tools and restricted/safe mode. Native provider auth remains outside OWL. This tests new local agent context readability, **not** restoration of original chats, cloud web imports, a running task, or MCP/plugin connectivity.

Verified on the Mac against real signed-in Codex and Claude Code on 2026-11-09: clean installation and terminal wizard passed; all four recipient contexts matched their source, both agents reported the expected marker and pending function, and original synthetic files were unchanged.
