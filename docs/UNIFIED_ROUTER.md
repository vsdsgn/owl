# OWL unified N -> N offline text routing (alpha, 2026-11-02)

User product contract: **from any supported LLM or agent, through OWL, to
any supported LLM or agent**. This route CLI provides a first **single
entrypoint** over previously separate source and destination adapters.
It does NOT mean arbitrary native agent import, actual agent task resumption,
model calls, proprietary account-memory migration or full multimodal
preservation. A native Claude/Codex JSONL **input** is still different from
a validated native Claude/Codex JSONL **output**.

## Endpoints (directional, capability-scoped)

Input adapters (9): `moirai-chat`, `codex-jsonl`, `claude-code-jsonl`,
`opencode-export`, `owlpack`, `wire-openai`, `wire-openrouter`,
`wire-anthropic`, `wire-gemini`.

Output adapters (6): `owlpack`, `moirai-chat`, `request-openai`,
`request-openrouter`, `request-anthropic`, `request-gemini`.

Each source is **explicit local input**. `owlpack` preserves verified local
text/opaque event evidence but a target other than `owlpack` refuses
tool events/attachments, rather than dropping them. Codex/Claude/OpenCode
inputs support the documented strict text-only subset; any reasoning,
unknown content, tool calls, broken branches or hidden channel fails closed.
Provider-wire input is not consumer ChatGPT/Claude UI account export.

The request-* outputs are **inert locally staged API request JSON**, not
real inference. Native agent outputs (Codex/Claude/OpenCode) are *not* in
the supported list. No destination profile is ever written automatically.

## Examples

```sh
# Inspect directional support (not a statement of complete native compatibility)
owl-route capabilities

# OpenAI wire messages -> OWL -> inert Anthropic API request:
owl-route convert wire-openai source-wire.json 'Continue my task' \
  request-anthropic ./new-anthropic-handoff --model claude-sonnet-4-5
owl-route verify ./new-anthropic-handoff

# Selected Claude Code JSONL -> OWL -> generic portable chat:
owl-route convert claude-code-jsonl ./approved-session.jsonl 'Continue review' \
  moirai-chat ./new-chat-export --model example/model --include-goal \
  --allow-loss source-metadata
owl-route verify ./new-chat-export

# Existing OWL, with exact same goal -> another OWL archive:
owl-route convert owlpack ./original.owlpack 'Original OWL goal' \
  owlpack ./new-preserved-package
```

New output dir contains `context.owlpack`, metadata-only
`loss-report.json`, a SHA256 `READY.json`, and optionally `target.json`
(generic chat or inert API request). For non-OWL inputs, it also contains
**`source.original`: an exact private copy of the explicitly selected source
file**. For OWL inputs the original archive bytes are retained exactly in
`context.owlpack`. Verification re-parses the saved original and checks that
its text projection matches the preserved OWL envelope and source receipt.
This is evidence preservation, not the ability to restore unsupported native
agent semantics or source authenticity. The original file can contain
sensitive text or metadata: protect, encrypt or delete the **whole output
directory** according to your storage policy; OWL does not encrypt it.
The original OWL envelope and provenance info are inspectable before any
real provider call. All files
are private `0600`, output dir `0700`, and existing outputs are never
replaced. `verify` validates the manifest, source OWL archive, target
payload and recomputes its provider or chat projection. SHA256 is *not*
proof of authenticity; receipts include specific loss limitations.

For target `moirai-chat`, `--include-goal` appends an explicit new
user message for continuation; without that flag the OWL goal is not
inserted. The default provider request already includes the goal;
`--include-goal` there is invalid to avoid ambiguous duplication.
Source model metadata may not fit the OWL envelope; see explicit import
receipts. A target model is always selected by the caller.

## Loss consent: deny by default

`owl-route` now blocks creating any output if it detects an unacknowledged
representational loss. It reports the required categories in the error and
writes **no output directory**. To proceed, explicitly pass a repeated
`--allow-loss CATEGORY` with only the losses you accept:

- `source-model`: a Moirai generic chat's `model` identity is not preserved
  as a native OWL envelope field (target model must be explicitly selected).
- `source-metadata`: text projections of native Codex, Claude Code and
  OpenCode sessions omit selected metadata **from the target semantics**.
  The exact source is preserved as a private `source.original` sidecar for
  future reprocessing, not embedded in the text-only `context.owlpack`.
- `source-controls`: supplied provider-wire request settings such as model
  or temperature are not preserved in the OWL text envelope.
- `target-goal`: exporting a generic chat **without** `--include-goal` leaves
  the OWL objective outside the target chat.

Each loss is recorded in `loss-report.json` under `loss_policy` with all
required and explicitly allowed categories, and independently verified by
`owl-route verify`. This permission does not allow unsupported roles,
tools, media, hidden reasoning, automatic tool execution or native runtime
resume. No opt-in implies *complete user-account migration*. The goal of the
OWL work itself is never silently replaced.

## Acceptance

`tests/test_router.py` runs the full 9 sources x 6 output combinations
on synthetic two-turn text only (54 routes) with explicit acknowledgements
where required. `tests/test_route_consent.py` verifies default rejection,
per-category opt-in, CLI validation, source-byte preservation,
independent re-parsing, checksum resealing/tampering, and no-write failures.
Additional negative tests cover goal preservation, unsupported
system/multimodal/tools, symlinks, corruption, no-overwrite and metadata leakage. This is a **wire
shape + text portability test**, not 54 real LLM/agent runtime executions.

Release requirements for native target continuation remain in
[NATIVE_AGENT_ACCEPTANCE.md](NATIVE_AGENT_ACCEPTANCE.md).
