# OWL — Open Work Ledger

Move supported project files and visible conversation history between AI clients.
OWL runs locally, keeps the originals, verifies the copy and reports known losses.
Free, MIT-licensed. No OWL account, VPS or paid API key is required for transfers.

## Install and open

macOS/Linux, Git and Python 3.11+ with venv/pip:

```sh
git clone https://github.com/vsdsgn/owl.git && cd owl && sh install.sh --start
```

This is a source preview (0.2.0rc1), not a tagged stable release. Installation
creates a separate venv and may download free Python dependencies from PyPI.
It preserves an unrelated existing `owl` command and does not edit shell profiles.
Start again with `~/.local/share/owl/venv/bin/owl`; no PATH change is required.
Use `OWL_PYTHON=python3.12 sh install.sh --start` to select a particular Python.

## Transfer for free

Press **Enter** in OWL, then choose a source:

- **Enter / auto**: discover projects in supported local client stores.
- **project**: provide an exact local project folder.
- **claude-log**: pair a local Claude Code session log with a restored or moved
  project folder using the previous path recorded in the log.
- **desktop-files**: preserve a saved Claude Desktop artifact or a local Cowork
  output folder with a report of missing references. No account export required.
- **export**: provide an already downloaded Claude account JSON/ZIP and optionally
  a file/folder of separately downloaded resources. All available resources and
  supported history transfer together, with explicit project/chat associations.
  Press Enter at the file prompt to find candidates in `~/Downloads`.

Choose a recipient, review losses and approve the copy. The Desktop files path
ends with a verified plaintext resource kit. Project and history transfers ask
for a backup passphrase. The local-project path also prepares a saved task, with an optional
goal for later. The export-only path prepares reference folders and an encrypted
collection; it does not recreate a native cloud account or runnable saved task.
No model is started and no API key/sign-in is requested in this flow.

Supported local recipients: Codex, Claude Code, Gemini CLI, OpenCode and Hermes.
They need not be installed to prepare files. Use `owl continue list` to find saved
tasks. **Advanced** contains optional native continuation, recovery and provider
features; model usage needs separate approval and follows the client's terms.

[Full quickstart](docs/FREE_TRANSFER_QUICKSTART.md) ·
[Blocked Claude account / mixed employee situations](docs/CLAUDE_ACCOUNT_RECOVERY.md) ·
[Save artifacts and files](docs/RESOURCE_INVENTORY.md) ·
[What is supported and missing](docs/PUBLIC_READINESS.md)

## Preserve available artifacts and files

Choose **r. Save resources/files** on the first screen. Supply a downloaded
export or copied local folder, optionally add downloaded files, review the
report and save all available resources. The separate plaintext kit records
original file bytes, historical snapshots and missing/link-only/ambiguous
references. It supports common JSON/JSONL/ZIP and local-file inputs, with
`owl resources preview/save/verify` for several inputs together. No keys or
model calls. [Resource inventory guide](docs/RESOURCE_INVENTORY.md).

Export recipients also include `OWL_RESOURCE_INDEX.md`, project-scoped history
under `projects/`, and `OWL_RESOURCES/`. Unknown/conflicting scope and name-only
file candidates remain visible; project titles never establish a link. The main
CLI supports `owl cloud prepare-local --resource-kit` and `verify-local`.
Resource copies are plaintext, separate from encrypted conversation backup.

## Important limits

Visible history is context for a new task, not the original native session.
The Claude export adapter retains supported chat text and basic project metadata;
the separate resource inventory preserves available file bytes and historical
content from supplied exports/local copies. It cannot recreate unavailable
uploads, final artifact state/runtime, knowledge/settings or native cross-account
restoration. Provider labels are provenance, not universal export compatibility.
Preserve original exports and separately downloaded files. Unknown formats and
omissions must stay visible.

Work is local and independent of any orchestrator. Prepared context folders hold
plaintext private data; never publish personal/corporate exports in this repository.
The optional paid OpenRouter route is not required for the free workflow.

## Development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[secure]'
.venv/bin/python -m unittest discover -s tests
```

GitHub Actions are disabled and workflows are omitted from this source delivery.
No customer data or model invocation is needed for the default tests. Historical
engineering notes remain artifact-scoped; see public readiness for this delivery.

Verified on macOS arm64 / Python 3.11.16: **1095 tests (23 skipped), 11 gates**,
clean offline installation and actual linked-resource export wizard. All 116
installed modules match tested source. [Acceptance and limits](docs/LINKED_RESOURCE_ACCEPTANCE_20261209.md)
use synthetic exports/local files; no corporate account or model call.
Earlier [public delivery](docs/PUBLIC_ACCEPTANCE.md) records anonymous online
installation and project transfers at its own revision.
