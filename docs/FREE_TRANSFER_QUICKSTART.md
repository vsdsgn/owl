# Free local transfer from GitHub

OWL is MIT-licensed. The core transfer workflow requires no OWL account, API key,
subscription, VPS or model invocation. Python dependencies are free downloads;
external model usage, if separately requested later, follows the receiving
client's terms. No universal free inference is promised.

## Install and start

On macOS/Linux with Git and Python 3.11+ (`venv`/pip available):

```sh
git clone https://github.com/vsdsgn/owl.git
cd owl
sh install.sh --start
```

This is the public source preview, not a tagged stable release. If the
checkout already exists, use it instead of cloning a duplicate. No remote shell
script is piped into a shell. The local installer creates a venv at
`~/.local/share/owl/venv`; packages/build dependencies may be downloaded. It does
not modify shell profiles or replace an unrelated existing `owl` command.

The public source preview is available from GitHub without an OWL account or
API key. The original engineering repository/history remains private.

Start again with `~/.local/share/owl/venv/bin/owl`. If `~/.local/bin` is on PATH
and its command is not owned by another installation, `owl` also works.
For a particular Python, set `OWL_PYTHON` for the installer invocation, for example
`OWL_PYTHON=python3.12 sh install.sh --start`. Unsupported Python or missing
venv/pip modules are refused before creating installation directories. Minimal
Linux distributions may need their Python venv package installed first.
`sh install.sh --help` never installs or starts anything.

## Transfer without a model

1. Press Enter on the first screen for free transfer.
2. Press Enter for automatic source discovery. Select the listed project(s), or
   provide an exact folder if nothing is found. `project` selects an exact folder
   directly; `1` selects a parent directory of projects. Discovery availability
   depends on supported local client stores; it does not log into accounts.
   Use `desktop-files` for files already saved by Claude Desktop or Cowork.
   Select a file or output folder, choose a recipient label and review the report.
   This path ends with a verified plaintext kit and needs no backup passphrase.
   For a moved Claude Code project, enter `claude-log` to pair one local session
   JSONL with a restored project folder. Supply the previous absolute folder
   recorded as `cwd` in the log. OWL rejects a log with another project path.
   To use an already downloaded Claude account JSON/ZIP, enter `export` instead.
   Press Enter at the file prompt to see possible exports in `~/Downloads`, or
   paste the exact file path. Select the intended personal export by number.
   Discovery checks archive filenames and entry lists before opening history.
   A member manifest without conversation data is not an import source.
   All supported conversations/project metadata in that file are included.
   Then optionally supply a downloaded resource file/folder. Available resources
   and explicit project/chat links are previewed and copied together with history;
   unknown/conflicting links remain in the report. Resources are plaintext.
3. Choose one recipient. The client need not be installed or signed in to
   prepare its files. Supported visible project histories are included together;
   no individual chat selection is required.
4. Review sources and known losses, approve the transfer and choose a local
   backup passphrase. This is an encryption passphrase, not an API key. Keep it
   to restore the backup later.
5. For local projects, enter an optional task for later, or press Enter to use
   the default. For a batch, select which project should get a saved task now.
   Export-only transfer finishes with reference contexts rather than a runnable
   native task.

OWL ends after verification. For local projects it displays the separate working
copy and saved task. For Claude exports it displays recipient reference folders
and keeps an encrypted collection. Both write `MIGRATION_REPORT.txt`, including
recorded losses. This flow has no model,
API-key or sign-in prompt, even if credentials/clients exist on the computer.
The original project and source history remain in place. Copies/backups use
private directories under the OWL configuration's `transfers` folder; prepared
workspaces contain readable history and should be treated as private data.

`owl migrate --offline` runs the same flow directly in an interactive terminal.
It cannot be combined with `--continue-task`. Original numbered wizard actions
still work; **a. Advanced** displays them. Registered cloud-export handling remains
in Advanced, separate from the short local-project workflow.

## Later work and recovery

`owl continue list` / `--json` lists verified OWL-managed saved preparations
without model calls. Opening **Advanced → 7. Run prepared task** separately asks
whether to launch the installed recipient and allow edits. That later action may
use a client subscription/API and is outside the free no-inference workflow.
Use the displayed working-copy path for project edits; reference copies have
their own paths in the report. Edited/attempted tasks are not reusable pristine
preparations. **Advanced → 9. Restore backup** creates a fresh saved preparation
from an encrypted backup without calling a model.

Visible history is context for a new task. Native session identity, tool state,
provider login, active automations and every source format are not restored.
Zero recorded losses is not proof of universal lossless migration. See
[supported discovery](PROJECT_DISCOVERY.md), [losses](INITIAL_CONTINUATION_LOSSES.md)
and [resource inventory](RESOURCE_INVENTORY.md). Earlier engineering acceptance
records remain scoped to their own snapshots and do not establish current
live-model, native-platform or independent-human acceptance.

For standalone resource preservation, use **r** on the first screen. Integrated
cloud-export transfer and standalone kits have the same explicit resource limits.
