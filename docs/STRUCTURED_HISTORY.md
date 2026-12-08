# OWL Structured History v1 — multimodal and agent-event evidence (alpha)

**Not only text.** This is a vendor-neutral, offline, content-addressed
**graph of conversation and tool events**, plus exact binary assets in the
existing OWL v2 archive. It preserves evidence, not live agent execution.

## Commands

```sh
owl-structured pack history.json ./sha256-assets ./session.owlpack
owl-structured verify ./session.owlpack
owl-structured extract ./session.owlpack ./restored-session
```

Supply only an authorized local history and explicitly selected local files.
The asset directory contains files whose *names are exactly their SHA-256
digests*. No URL downloads and no filesystem paths in the archive. Exports
create `restored-session/history.json` (canonical JSON) and
`restored-session/assets/<sha256>` (original bytes), with private file modes.
The input event JSON's insignificant whitespace is normalized; the structured
values, part order and **binary bytes** are preserved.

A small format example (hashes abbreviated **for readability only**; actual
files require 64-character lowercase SHA-256):

```json
{
  "schema": "owl-structured-history-1",
  "session_id": "session-1",
  "source": "authorized-agent-session",
  "goal": "Continue this project",
  "active_head": "assistant-1",
  "assets": [{"sha256": "<64-lowercase-hex>", "media_type": "image/png"}],
  "events": [
    {"id": "user-1", "parent_id": null, "kind": "message",
     "role": "user", "parts": [
       {"type": "text", "text": "What is in this photo?"},
       {"type": "asset", "sha256": "<same-64-lowercase-hex>"}
     ]},
    {"id": "call-1", "parent_id": "user-1", "kind": "tool_call",
     "call_id": "call-1", "tool_name": "search", "arguments": {"query": "example"}},
    {"id": "result-1", "parent_id": "call-1", "kind": "tool_result",
     "call_id": "call-1", "status": "completed", "output": {"summary": "example"}},
    {"id": "assistant-1", "parent_id": "result-1", "kind": "message",
     "role": "assistant", "parts": [{"type": "text", "text": "Example."}]}
  ]
}
```

The event IDs are globally unique, parent links only refer to earlier
events, and every event descends from one root. Branches are represented
explicitly as multiple descendants of the same parent; `active_head`
identifies the selected branch. Tool results must refer to an earlier
matching call on the same ancestor path; duplicate results and orphan
calls/results fail validation. Calls that have not yet returned remain
as independent events. Mixed text/asset parts preserve their order.

Supported opaque asset formats include **images, audio, documents, video and
other binary media types**; the importer does not decode or interpret them.
Each OWL v2 archive contains the canonical event graph as its first binary
asset, followed by up to **31 other assets** of at most **2 MiB each**, with
a **12 MiB total uncompressed payload budget**. Larger multimedia files and
streaming chunks need a later format/adapter extension. A strict source graph
limit of 2 MiB applies.

This archive has **zero executable tool events and zero synthetic message
turns in its OWL envelope**: it stores the graph as an immutable typed
attachment. This avoids wrongly representing tool execution or an image
as plain text. Legacy `owl-bridge` and other text-only provider adapters
intentionally **reject this archive** instead of discarding images/tools/
branches. A later per-provider multimodal adapter must negotiate supported
capabilities and require explicit consent before actual tool execution.

**Security and fidelity:** No network, paid API calls, tool replay, file
execution or credential lookup. Files may contain secrets. Archives are
private-permission but **not encrypted**; do not export protected company
data without permission. SHA-256 and structural checks prove **integrity,
not provenance**. This is not native Claude/Codex/OpenCode/Hermes session
resumption, hidden model state transfer, model training, or memory sync.

## Project a selected image-bearing branch into four model API formats

Text-only API adapters deliberately reject this structured archive. A separate
**image-only** projector now supports the safe subset of user text + image
parts (PNG, JPEG, WebP) for OpenAI, OpenRouter, Anthropic and Gemini:

```sh
owl-structured project-images ./session.owlpack anthropic model-placeholder ./image-request
owl-structured verify-images ./image-request

# If the archive has multiple dialogue branches, explicitly acknowledge
# that only active_head's ancestry can be sent to a model:
owl-structured project-images ./branched.owlpack gemini model-placeholder \
    ./selected-branch-request --allow-branch-selection
```

The package contains the **unaltered source OWL archive**, an inert
provider-specific `request.json` with image bytes encoded as Base64,
a metadata-only `loss-report.json`, and a SHA-256 verified last-write
`READY.json`. The loss report records the number of events not in the
selected branch and whether branch selection was explicitly authorized.
Those events remain in `source.owlpack` and are never silently deleted.

If any **tool call or result is on the selected branch**, projection fails:
imported code/tools must not run and cannot be turned into a fabricated
assistant message. If audio, video, PDF, unsupported media, hidden state,
non-user images or incompatible roles occur, projection also fails rather
than discarding or misrepresenting them. The original OWL archive still
preserves such material exactly as data, independent of provider support.

No HTTP request, credential use, external provider inference or tool replay
occurs; output is an **inert** API-shaped body and must be submitted only by
a separately authorized client. The provider model's actual support for
images is model-specific and must be validated by a real, capped acceptance
test before claiming live interoperability. Images in the JSON request are
sensitive Base64 data; keep directories private. Package integrity hashes
do not authenticate authorship.

API reference shapes: [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create),
[Anthropic Messages](https://platform.claude.com/docs/en/api/http/messages),
[Google Gemini generateContent](https://ai.google.dev/api/generate-content).

## PDF, audio and short video adapters (2026-11-02)

The provider projection can now transport more than images, while still
preserving **all source bytes and complete branch/tool evidence** inside the
original OWL archive. Use `project-media` / `verify-media` (older
`project-images` and `verify-images` remain compatible):

```sh
owl-structured project-media ./approved-media.owlpack anthropic claude-model ./pdf-claude
owl-structured verify-media ./pdf-claude
owl-structured project-media ./approved-media.owlpack gemini gemini-model ./pdf-gemini
owl-structured verify-media ./pdf-gemini
```

Input media compatibility is intentionally stricter than the archive format:

| Source media | OpenAI | OpenRouter | Anthropic | Gemini |
|---|---|---|---|---|
| PNG, JPEG, WebP | API-shaped image content | API-shaped image content | Base64 image source | `inlineData` |
| PDF (`application/pdf`) | Reject | Reject | Base64 `document` source | PDF `inlineData` |
| WAV, MP3 (`audio/wav`, `audio/mp3`, `audio/mpeg`) | Reject | Reject | Reject | Audio `inlineData` |
| Short MP4 (`video/mp4`) | Reject | Reject | Reject | Video `inlineData` |
| Other audio/video/document formats | Reject | Reject | Reject | Reject |

The projector validates basic media signatures, including MP4 `ftyp`, before encoding. Bytes
and order of all selected media parts are preserved as Base64 in inert
provider request JSON. Rejected media stay available in the source
OWL archive and are **never silently dropped or converted into text**.
Unselected branches require `--allow-branch-selection`; selected paths
containing tool calls/results are rejected. Only user-provided media is
projectable; unsupported models may reject the resulting request.
There is no network access, provider spending, audio transcription, PDF
extraction or tool execution in this adapter. Individual binary assets
remain capped at 2 MiB by OWL v2.

Documentation for intended request shapes:
[Anthropic PDF content](https://platform.claude.com/docs/en/build-with-claude/pdf-support),
[Gemini PDF input](https://ai.google.dev/gemini-api/docs/generate-content/document-processing),
[Gemini audio input](https://ai.google.dev/gemini-api/docs/generate-content/audio),
[Gemini video input](https://ai.google.dev/gemini-api/docs/generate-content/video-understanding).
These confirm API *format* compatibility, not the selected model's
real capability or end-to-end vendor interoperability.
