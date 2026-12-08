# One-command real Claude Code -> OWL -> Codex *file* handoff

This is an alpha **OFFLINE preparation command**, not a command that starts
Codex, connects accounts, replays tools, synchronizes files or proves
native task continuation. It makes no provider API call and requires a
SHA256-pinned Moirai converter launched inside bubblewrap with no network.

## Use

```sh
owl-route prepare-claude-to-codex \
  /absolute/path/to/selected-real-claude-session.jsonl \
  /absolute/path/to/verified-original-owl-route-dir \
  'EXACT original OWL goal' \
  /absolute/path/to/NEW-private-handoff-dir \
  --moirai-binary /absolute/path/to/pinned-moirai \
  --model gpt-5 \
  --acknowledge-loss \
  --acknowledge-plaintext \
  --acknowledge-tool-loss

owl-route verify-claude-to-codex \
  /absolute/path/to/NEW-private-handoff-dir
```

All **three** acknowledgments are mandatory *before the selected session
file is read*:

- `--acknowledge-loss`: native runtime metadata and hidden reasoning
  are not transferred into portable text.
- `--acknowledge-plaintext`: the full original native JSONL, which
  may contain sensitive prompts and hidden reasoning, stays in this
  owner-only **unencrypted** local output.
- `--acknowledge-tool-loss`: tool evidence and side effects cannot be
  replayed on the destination; the portable text contains only
  chat messages.

The original verified OWL route must be supplied to prove that the
selected Claude session preserves its original source conversation and
goal exactly as a prefix; no manual chat reconstruction is needed.

## What one command does

1. Parse a *selected* real Claude native JSONL into a verified
   `claude-visible` package (visible text, hash-only completed tools,
   loss receipt, byte-identical raw source).
2. Create an explicitly acknowledged tool-free `text-projection`
   while retaining the original OWL evidence.
3. Build and independently verify `generic-route` to Moirai-chat,
   injecting the explicit continuation goal.
4. Invoke the exact SHA256-pinned Moirai bytes in a bubblewrap
   no-network sandbox to produce `codex-native` JSONL.
5. Stage and independently verify `codex-candidate` history events.
6. Verify cross-stage bytes and counts, create
   `handoff-receipt.json` with SHA256 evidence and hardcoded
   `codex_runtime_resumed=false` / `network_permitted=false`.

Stages are built in one private temporary directory and independently
validated **before** the final directory is published in a filesystem
rename. A failure removes the temporary staging directory without
publishing a half-completed handoff. An existing final directory is
never intentionally overwritten.

Each stage includes its own `READY.json` integrity marker and
import-specific semantic checks. Running `verify-claude-to-codex`
revalidates all five stages and provenance relationships, not just the
top-level report.

## Actual project evidence (2026-11-04)

This command was run against the **real Claude Code 2.1.302 session**
that continued Codex's OWL PR #19 route-bundle review task. It
independently verified:

- **14/14** original visible text messages retained.
- **5/5** original OWL route messages present as an exact prefix.
- **6** completed tool events retained in original evidence and
  explicitly removed from destination text.
- **15** destination Codex native messages (14 + goal) with
  separately verified history-event candidate.

The real input and output were kept private on the personal VPS,
outside the repository and Vault; no private source JSONL, model keys
or real transcripts were committed to GitHub. Tests on synthetic native
sessions cover full execution, CLI, consent and failure cleanup.

## Not supported yet

The official Codex runtime has **not been asked to resume this particular
real-project candidate**, and the real Codex model has **not executed
a new task**. Receiving Codex therefore must not assume the original
Claude filesystem changes, tool execution or attachments exist in its
workspace. This command does not authenticate the origin or sign
the transfer; SHA256 only proves internal consistency of contents.
Do not label this a lossless or universally supported N-to-N migration.
