# Real Claude Code session -> OWL visible projection (alpha)

**Supported:** explicitly selected, local Claude Code JSONL session with visible
text messages and a completed terminal assistant turn. Project/tool execution
must be complete. OWL emits a verified **text projection**, not a native
Claude session or a guaranteed continuation on another agent.

## Commands

```sh
# Require both explicit acknowledgements:
# - native metadata/reasoning will NOT be transferred
# - full original Claude JSONL remains PLAINTEXT inside the private output
owl-route import-claude-visible \
  /absolute/path/to/one-selected-claude-session.jsonl \
  'Exact original task goal' \
  /absolute/path/to/NEW-private-owl-output \
  --verified-source-route /absolute/path/to/original-verified-owl-route \
  --acknowledge-loss --acknowledge-plaintext

owl-route verify-claude-visible /absolute/path/to/NEW-private-owl-output
```

`--verified-source-route` is optional for standalone imports; when omitted,
`source_prefix_verified=0` is reported truthfully. When provided, OWL
captures a single independently verified `.owlroute` archive and checks
that the original routed conversation, including the injected goal, is an
**exact prefix** of the selected real Claude session. The original goal must
also match. This is not authentication of the source author.

The output is a new owner-only directory containing:
- `context.owlpack`: visible user/assistant messages in source order and
  completed tool events with SHA256 of arguments/results, never re-executed.
- `source.original.jsonl`: the byte-identical, **unencrypted** Claude
  source file (may include sensitive chats, prompts, API data and hidden
  reasoning). Keep this local and private. Do not commit or share this folder.
- `source.owlroute` (when passed): the original verified route snapshot.
- `loss-report.json`: exact omission counts; explicit
  `full_native_state_lossless=false`, `hidden_reasoning_exported=false`,
  `tool_replay_permitted=false`, `network_permitted=false`, and
  `source_authenticity_cryptographically_proven=false`.
- `READY.json`: hashes and fixed network flag.

`verify-claude-visible` validates all included hashes and the complete
receipt, reparses the **private original** JSONL, independently reconstructs
the visible envelope and optional original route-prefix relation, and compares
it against the OWL package. Merely resealing easy READY/SHA hashes cannot
hide a transcript mismatch. It does **not** authenticate maliciously
rewritten self-consistent files; use signatures for sender authentication.

## Unsupported (fail closed)

Mixed native session IDs, missing/duplicate Claude conversation UUIDs,
unresolved parent linkage, alternate branches, hidden/error message rows,
unrecognized metadata/content blocks, unfinished tool calls, unsupported
tool names, or a final assistant message without a terminal `end_turn` /
`stop_sequence` completion status are rejected.

Known metadata types can be counted as omissions without materializing their
contents in the portable OWL envelope. Hidden thinking is counted and
omitted, not transferred. Tool inputs and results are represented **only by
SHA256**, not executable arguments, output text, or filesystem changes.
Files, model state, token accounting, native compaction, auth, reasoning,
assets, and project environment are not transferred.

Limits: a single explicitly selected JSONL of up to 16 MiB, individual record
up to 2 MiB, no more than 10,000 records, no more than 1,000 tool events,
and existing OWL envelope size limits. The input must be local and a regular
non-symlink file. The exporter makes **no network or provider calls** and
does not touch production Asya.

## Evidence (2026-11-04)

Independently validated on the REAL Claude Code 2.1.302 session that
continued the Codex code-review task for OWL PR #19. The returned OWL
projection preserves **14 visible messages**, **6 hashed completed tool
events**, and **5/5 exact original routed messages**. Original native JSONL
was 120 records; metadata/hidden thinking omissions are explicit. The
native source and generated archive were kept private on the personal VPS,
not added to GitHub/Vault. Tests also cover tampering, missing flags,
broken lineage, hidden branches, orphaned tool output, unfinished assistant
turns and wrong route prefixes.

This is one verified direction **Claude -> OWL** for a particular supported
content subset. It does not complete the desired universal any-agent ->
OWL -> any-agent task migration.
