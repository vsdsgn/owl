# Local Claude Code recovery on macOS, 2026-12-09

Use free transfer and choose `auto` for existing recognized projects. The catalog
uses project paths from the local Claude Code log. If the original project folder
is gone, choose `claude-log`. Supply the restored project folder, a single
Claude Code JSONL outside that folder, and the previous absolute path recorded
in the log. Review the scope before transfer. The wizard checks every recorded
working directory and rejects a log containing paths outside the old project.
At least one record must match the old directory itself. It does not search
other chats when the log is explicitly selected.

The result contains the supported project files and visible history, an encrypted
backup, the loss report and a saved task for the new client. The original folder
and log are preserved. Claude Desktop cloud chat caches, account data, original
cloud uploads and running tools are outside the supported local source. A log
alone cannot reconstruct work files from a deleted folder.

## Verified on a real local Claude Code log

A previously produced personal OWL trial log was present on the owner's Mac.
Its byte hash matched the earlier technical trial evidence. Its original working
folder was missing. We copied just that verified log into an isolated profile
and reconstructed the known base revision of the project in a new directory.
The reconstructed code is the known base, without a claim to recover uncommitted
files. No original user profile or authenticated browser cache was used.

Clean offline installation from anonymously fetched public source `b663359`
matched all 116 Python modules. The real terminal wizard created a Codex
recipient with no client or model started. The independent reader compared the
three visible messages against the unchanged raw log. It verified 374 project
files against the restored project and compared the encrypted transfer archive,
recipient history and saved-task history. The generated instructions and export
manifest were checked as generated files. The record lists 102 omitted native
records or blocks, which count data such as tool events or internal metadata.
Those counts are not lost user messages. No redaction was needed in the three
visible messages. The original log and restored source file hashes match their
pre-transfer state.

The OS sandbox denied network access, unrelated process execution, an outside
sentinel read and writes to the source log. No corporate data, models or hosted
CI ran. This checks local transfer on a genuine previously recorded session.
It does not establish account restoration, a fresh model response, new client
version coverage or independent user acceptance.

Engineering full suite ran 1099 tests with 23 skips and passed all 11 release
checks. 15 targeted public transfer tests also passed. The two new tests check
explicit history selection with a missing directory and refusal when a log mixes
project paths. The driver initially included generated OWL files in its original
file comparison. Splitting generated files from original files corrected that
QA assertion. No real data or raw test transcript was published.
