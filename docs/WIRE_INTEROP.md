# OWL multi-provider message wire interoperability (offline alpha)

**Scope:** This adapter ingests publicly documented *text-only API message
shapes* and projects validated OWL v2 context to another vendor's request
shape. It is NOT an importer for consumer ChatGPT, Claude, Gemini or OpenRouter
accounts, web UI chat histories, model weights, hidden memory, files, project
workspaces, tool execution state, or paid inference.

## Commands

```sh
owl-interop capabilities
owl-interop import-wire openai   ./openai-messages.json    'Continue my task' ./imported-a
owl-interop import-wire anthropic ./anthropic-messages.json 'Continue my task' ./imported-b
owl-interop import-wire gemini   ./gemini-messages.json    'Continue my task' ./imported-c
owl-interop import-wire openrouter ./openrouter-messages.json 'Continue my task' ./imported-d

owl-interop project anthropic ./imported-a/context.owlpack claude-model-placeholder ./anthropic-request.json
owl-interop project gemini    ./imported-b/context.owlpack gemini-model-placeholder ./gemini-request.json
owl-interop verify ./imported-b
```

Use only trusted, newly named local directories. `import-wire` creates
`context.owlpack`, `loss-report.json`, and a last-write `READY.json` marker;
existing destinations cannot be replaced. Message text remains in the
private OWL archive but not in CLI status or the loss report. The
report contains the source hash and field names, not the conversation body.

`verify` reads `READY.json` and validates SHA256 digests of the loss report
and archive, the strict OWL archive structure, message counts, and the exact
set of expected output files. It refuses corrupted, missing or symlinked files.
It proves **integrity, not authenticity**: an attacker able to rewrite both
archives and their hashes can forge a matching batch. It never performs model
inference or connects to providers.

`project` creates an **inert JSON request** — it never makes an HTTP request,
invokes paid model inference, or executes a tool. Retain the original OWL
archive and loss report. If source control fields (model, temperature, token
limits) are present, they are *listed as omitted*, not silently represented
as preserved context. Provider message roles and plain text remain intact
only for supported strict subsets.

## Actual supported input format

| Source | Accepted incoming text-only shape | Unsupported |
|---|---|---|
| OpenAI / OpenRouter | list of `{role,content}`, or `{messages:[...], model?, ...}` | tool calls, refusals, hidden reasoning, content arrays |
| Anthropic | `{messages:[...], system?, model?, max_tokens?}`; string or one text block | multi-block content, tool_use/tool_result, thinking blocks |
| Gemini | `{contents:[{role,parts:[{text}]}], systemInstruction?}` | multiple parts, media, function calls, other role structures |

Unrecognized source fields are rejected. This strictness is deliberate:
OWL does not claim it can losslessly convert proprietary or multimodal state.

## Acceptance and evidence

The synthetic test `tests/test_wire_interop.py` checks the
4 × 4 source/target compatibility matrix, fail-closed unsupported semantics,
inert supplied-response continuation, local CLI import and projection, private
output, and zero remote inference. The source archive is independently read
with the standard OWL v2 verifier.

This is an **adapter infrastructure milestone**, not the universal OWL v1
finish line. Native app-history readers (where exports are authorized),
agent-specific session import/export (Hermes, Codex, OpenCode, Claude Code,
etc.), branches, attachments, task-state replay with explicit permissions,
and verified true client-to-client handoff remain separate implementations.
Tools and code execution from imported sources must never be auto-replayed.

Production Asya is not touched. See `docs/INTEROP_MATRIX.md` for evidence.
