# OWL universal routing contract (P0, 2026-11-02)

## Product invariant: from ANY supported source to ANY supported destination

OWL is **not** a chain of vendor-specific pairwise converters. Each supported
LLM or agent should eventually implement both source and destination
capabilities against the same portable core:

`source agent/LLM -> inbound adapter -> OWL preserved evidence -> outbound adapter -> destination agent/LLM`

Support is **directional and capability-specific**. A product is *not*
"bidirectionally supported" merely because its JSON can be parsed, because an
inert API request can be built, or because its original account can be opened.
The compatibility statement for a pair must include:
- accepted input format and authorized acquisition procedure;
- preserved source objects and immutable original evidence;
- destination artifact (native session, provider API request, or portable file);
- negotiated roles, branches, tools, media, reasoning, files, memory, work state;
- explicit loss inventory, deny-by-default irreversible drops, user opt-ins;
- source and destination versions, integrity/provenance proofs and validation;
- whether target can actually **resume** the task, with real E2E evidence.

## Read vs write vs native resume

| Type | Meaning |
|---|---|
| source.read | Local/authenticated explicit export can be parsed under documented limits |
| destination.write | A valid destination artifact can be generated without mutating live stores |
| destination.resume | Native target actually accepts and continues the artifact under controlled E2E |
| live-model | Authorized provider returns response; response returned and verified as OWL |
| consumer-account | History/projects/account memory moved in platform UI (NOT supported) |

A pair is advertised **supported** only at the lowest verified shared tier, not
at the highest capability ever demonstrated by either individual adapter.
Pair matrix is derived from N inbound x N outbound adapters **plus runtime
capability negotiation**. No O(N^2) direct converters. Unknowns are unsupported,
not silently downgraded.

## Present verifiable coverage (alpha, not universal yet)

- Input: ChatGPT official text exports (strict selected visible subset),
  Codex and Claude Code local JSONL (restricted plain text),
  OpenCode explicit session JSON (restricted plain text),
  Hermes staged/local loopback, OpenAI/OpenRouter/Anthropic/Gemini API text
  wire shapes (restricted), Moirai generic text chat (strict local subset).
- OWL: versioned text envelopes; structured graph with branches, opaque
  tool-call/result evidence and bounded binary blobs, safe integrity checks.
- Output: OWL v2; **inert** OpenAI/OpenRouter/Anthropic/Gemini request shapes;
  verified supplied response -> OWL for text; now Moirai generic chat JSON
  (not a native agent-session target).
- Partial media projection: images to four providers; PDF to Anthropic/Gemini;
  WAV/MP3/short MP4 to Gemini; selected tool paths fail closed.
- Not yet independently verified: arbitrary native session restore in target,
  consumer chat account imports, memory migration, original project filesystem,
  secret/credential transfer, fully live two-model source-to-destination E2E,
  lossless arbitrary modalities and large attachments.

## Reuse-first boundary

Moirai (Apache-2.0) already offers a canonical transcript, Go and TypeScript
SDKs, native Claude Code/Codex/OpenCode and other harness codecs, and a local
verified `.moirai` archive. It deserves a **reviewed downstream dependency or
interop adapter**, not a rewrite. SessionPort (MIT) provides comparable
Claude/Codex/OpenCode native writers; OpenMemory (MIT) adds session UX. Assess
upstream API stability/security and test destination versions before depending
on their native-store mutation code. Do **not** execute their import commands
against a real user store during initial verification.

First OWL/Moirai integration is intentionally narrower: `owl-moirai`
converts a strict generic `{model,messages:[{role,content}]}` text chat to/from
OWL v2, preserves every selected turn and reports model/goal metadata loss. It
**does not** claim whole Moirai schema or native agent-session interoperability.
Input is explicit user-selected local JSON; no discovery, network or credentials.
README references point to docs/CHAT.md in upstream Moirai.

## Acceptance gates for OWL v1

1. Each listed "supported" provider has source.read and destination.write.
2. Every claimed pair has independent source -> OWL -> target -> OWL verification
   for its documented content class; preserve original bytes/evidence.
3. Separately prove real destination *native resume* before advertising it.
4. Test hostile inputs, missing media, unsupported tools, symlinks, race/no-clobber,
   integrity corruption, PII leaks in receipts and interrupted handoffs.
5. Real, owner-authorized redacted exports must pass before release; synthetic
   fixture-only paths are *tested alpha*, not proven real-world support.
6. Stay isolated from production Asya, account credentials and company stores.
   Never replay imported tool calls automatically.

**Native artifact checkpoint, 2026-11-02:** A pinned SessionPort 0.3.2
Codex writer/reader sandbox, with strict assistant output-type normalization,
was run on a synthetic 3-turn OWL context; a separate OWL Codex JSONL parser
re-imported the result and compared exact visible role/order/text (3/3 PASS).
System-role silent loss is rejected; generated test-only safety fields are
restricted. This is a *native file-format artifact*, NOT actual Codex runtime
resume, model inference or full session preservation. See
[NATIVE_CODEX_SANDBOX.md](NATIVE_CODEX_SANDBOX.md). Moirai's then-current
release lacked binaries and VPS lacked Go toolchain. Next practical milestone:
repeat with pinned audited Moirai in isolated sandbox and verify acceptance
under an actual disposable target runtime before upgrading destination.resume.


## Independent native runtime acceptance update — 2026-11-02

The official Codex CLI 0.153.0 read-only app-server rejects the ID in the
previously generated SessionPort 0.3.2 synthetic Codex file and lists zero
matching threads; `destination.resume` remains BLOCKED (issue #22). A separate
Claude Code synthetic SessionPort file round-tripped 3/3 text turns through
that library but OWL's strict `claude-code` importer refused unrecognized
native metadata events (issue #23); there is no verified official Claude
runtime recognition. See [NATIVE_AGENT_ACCEPTANCE.md](NATIVE_AGENT_ACCEPTANCE.md)
for raw failure evidence, safe probes, supported assertions, and gates.
**Do not extrapolate the 3/3 file-level roundtrips into native N-to-N support.**
