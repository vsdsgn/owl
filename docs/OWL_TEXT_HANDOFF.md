# Explicit-loss OWL -> text-only destination handoff (alpha)

**Problem:** a real Claude Code session may have completed tool calls,
workspace changes and native metadata. Those effects are not magically
available to another agent just because the visible chat is transferred.
OWL's normal text-only converters correctly refuse source envelopes
containing tool events or attachments.

**Solution:** a *separate, explicitly consented* text projection. The original
full OWL archive stays intact; a second OWL v2 archive preserves the same
visible messages and original goal but carries no tool events. A signed-in
agent, shared working tree, files or native runtime **are not** included.

```sh
# source.owlpack may be a real Claude-visible projection's context.owlpack.
owl-route project-owl-text /private/source.owlpack /private/NEW-text-projection \
  --acknowledge-tool-loss
owl-route verify-owl-text /private/NEW-text-projection

# Existing verified OWL route now accepts its tool-free text archive:
owl-route convert owlpack /private/NEW-text-projection/text.owlpack \
  'Exact original goal' moirai-chat /private/NEW-generic-route \
  --model target-model --include-goal
owl-route verify /private/NEW-generic-route

# For a supported target native artifact, the existing pinned, offline
# Moirai converter can then be used (sandbox and tests still required).
owl-route export-native /private/NEW-generic-route codex \
  /private/NEW-native-codex --moirai-binary /absolute/pinned/moirai
owl-route verify-native /private/NEW-native-codex
owl-route stage-codex-candidate /private/NEW-native-codex \
  /private/NEW-codex-candidate
owl-route verify-codex-candidate /private/NEW-codex-candidate
```

## What the projection preserves

- `source.owlpack`: **exact original OWL source bytes**, including hashed
  completed tool evidence. Preserved as private local file, not replayed.
- `text.owlpack`: original goal and original message text, no tool events.
  Explicit source identifier announces that this is a loss projection.
- `loss-report.json`: exact original SHA256, message count, number of
  dropped tool events, original source adapter, goal hash and immutable safety
  fields. It explicitly says file effects, tool arguments/results, native
  runtime, and sender authentication were **not** transferred.
- `READY.json`: per-file SHA256 and `network_permitted=false`.

The verifier reopens the package bytes into an isolated temporary snapshot,
reconstructs the projected message/goal set from the preserved source OWL,
and checks all receipt fields, the ZIP archive and READY. Tampering with only
the preserved source, even after resealing simple checksums, fails unless the
projected chat and loss receipt also agree. SHA256 does not authenticate
a maliciously rewritten self-consistent set.

If the caller has no tool evidence, the exporter refuses the unnecessary
projection. Unfinished tool requests, attachments, embedded assets, invalid
source packages, and source messages outside OWL limits also fail closed.

## Real task acceptance (2026-11-04)

The source was the **real Claude Code 2.1.302 continuation** of OWL PR #19's
Codex review finding. The original private real Claude session had 120 native
JSONL records. Its separately verified import produced **14 visible text
messages and 6 hash-only completed tool events**, with the original imported
OWL prefix verified 5/5.

The opt-in text projection preserved **14/14 messages** and explicitly
acknowledged **6 nontransferred tool events**. The existing OWL Moirai route
generated a native Codex file with **15 messages (14 + explicit goal)** and
a file-level Codex history candidate with **15/15 events**, all independently
verified offline. The official native Codex runtime *was not run* against this
real-project file; authorization and native task continuation are **not
proven**. An attempt to inspect the real-data runtime probe was blocked by
tool safety checks; no bypass was attempted.

The private real session and output packages were kept on the personal VPS,
not committed to GitHub or sent to the Vault. No external inference or tools
were executed by this pipeline.

## Scope and warning

**Text continuity is not tool-state continuity.** A receiving agent must
independently inspect the destination repository, project files, permissions,
and external side effects before acting on claims in the migrated dialogue.

This is one explicitly lossy direction of the N-to-N objective. It is not
a universal native migration, memory merge, or real task execution result.
