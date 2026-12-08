# OWL Bootstrap Protocol 0.1 — implementation contract (NOT final OWL v1)

**Status:** alpha / revision 2026-10-28. Define interoperable byte-level rules for the VPS bootstrap. This document does **not** assert adoption by third-party agents.

## 1. Container structure

A portable checkpoint uses a ZIP archive with exactly two file entries (no dirs, no duplicates, no additional paths):

- `manifest.json`
- `context.json`

JSON encoding is UTF-8 and canonicalized using Python `json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)`. Consumers **must** reject duplicate JSON object keys, non-finite numbers, excess archive entries, unsupported compression, ZIP encryption, unexpectedly large uncompressed data, and noncanonical payload bytes. Payload is at most 8 MiB; manifests at most 4096 bytes.

Manifest example:

```json
{"format":"owl-bootstrap","payload":"context.json","sha256":"<64 hexadecimal chars>","size":123,"version":1}
```

The SHA-256 value covers the entire canonical payload bytes, not ZIP headers. It detects corruption but is *not authentication*.

## 2. Work-state payload

The `context.json` object for a recoverable task is described by `schemas/owl-work-state-1.schema.json`:

```json
{"schema":"owl-work-state-1","task":"Ship OWL","steps":[{"id":"1","title":"Finish tests","status":"in_progress"}]}
```

A receiver may resume an unfinished task step but **must not infer that the original agent's tools, credentials, private memory, or execution state have been transferred**. Only explicit data survives. A `done` step is not repeated automatically.

## 3. Handoff text adapter

`owl-handoff-1` contains `source`, `target`, `task`, and `messages` with `role` and string `content`. Generic text conversions are provided for basic OpenAI-style, Anthropic-style, and Google-style messages. Tool invocations, binary attachments, nested content, and streaming traces are **not supported** and should fail explicitly instead of being silently dropped.

## 4. Durable model chain journal

`owl-run-journal-1` represents one bounded synthetic chain. It stores model ids, transcript, completed step usage, next index, and `phase`. Phases:

- `ready`: safe to advance one *new* step.
- `in_flight`: request may have been sent; **do not auto retry**.
- `blocked`: provider or accounting error; **do not auto retry**.
- `done`: every selected step completed.

An OS file lock prevents concurrent writers on the same Linux filesystem. For cross-host deployments a distributed lock and provider-specific idempotency guarantee are still required. A stage is marked `in_flight` and atomically saved **before** the external POST.

Each completed step records `transport: "mock"` or `transport: "openrouter"`; mock success is never evidence of external inference.

## 5. External API and spend

Only the synthetic task "synthetic handoff" is allowed to reach OpenRouter in this bootstrap. The model allowlist is Qwen 3.5 9B, DeepSeek v3.2, Claude Haiku 5.5 (exact OpenRouter identifiers in code). Every real stage requires explicit opt-in and a key scoped to the process, pre-request public price lookup, a capped requested output length, post-request cost validation and a saved journal. Prices are estimates, NOT guaranteed spending caps; enforce hard dollar limits at the provider/key level.

## 6. Detached signatures

The optional `Ed25519` sidecar JSON contains `algorithm`, `version`, `archive_sha256`, and `signature_base64`. The private key signs:

```
ASCII("OWL-OWLPACK-SIGN-V1") || 0x00 || SHA256(archive_raw_bytes)
```

Ed25519 verification is performed with OpenSSL 3 against the public key. Signatures cover exact ZIP bytes and authenticate the signer **only if the public key is trusted through an independent channel**. Signing is separate from the unkeyed manifest checksum.

## 7. Compatibility, security, limitations

- Linux + Python 3.11+ for bootstrap journal single-writer locks; OpenSSL 3 for optional signing.
- Archives may contain sensitive context: encrypt in transit and at rest, scrub before export. No secret should be put in test fixtures.
- No claim of arbitrary model/agent automatic reconstruction, no zero-loss tool-state migration, and no cross-host exactly-once semantics.
- This alpha is not yet the final open OWL format; schema evolution/migrations and vendor-specific adapters are tracked in `/opt/owl-isolated/GOAL.md`.

## 8. Vendor-neutral context envelope

`owl-context-envelope-1` is a portable JSON container for a goal, source identifier, textual messages, opaque tool-event **records**, and attachment **references**. The schema is `schemas/owl-context-envelope-1.schema.json`. It has no executable tools, API keys or vendor login state.

```json
{"schema":"owl-context-envelope-1","goal":"Continue synthetic task","source":"chatgpt","messages":[{"role":"user","content":"hello","extensions":{"vendor_payload":{"example":true}}}],"tool_events":[{"call_id":"c1","tool_name":"calculator","status":"completed","payload":{"result":4}}],"attachments":[{"uri":"owl://asset/demo.png","sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","media_type":"image/png"}]}
```

Opaque `tool_events[].payload` and `messages[].extensions` preserve structured JSON **without implying that another model can interpret or replay it**. Asset URIs are inert references: consumers must verify SHA-256 when the actual asset is supplied, enforce fetch permissions, and never auto-open untrusted paths or URLs. Export must scrub credentials and sensitive data before packaging.

`python -m workledger.envelope_cli export input.json context.owlpack`, `inspect context.owlpack`, and `restore context.owlpack output.json` use separate CLI processes and preserve the JSON data. This is portability of **serialized evidence**, not automatic recovery of a live vendor session.

## 9. Task OS / Asya read-only snapshot adapter

A concrete schema adapter maps *supplied* Task OS rows (fields `id`, `title`, `done`, optional `asya.ui_state`) into OWL work-state steps with stable IDs `task-os:<id>`. It deliberately omits descriptions, credentials, runtime excerpts and personal metadata. It does not connect to the Task OS server or database.

`python -m workledger.taskos_cli rows.json snapshot.owlpack --goal "Review imported tasks"` writes a checkpoint; `python -m workledger.recovery_cli recover snapshot.owlpack` reads it in another process. This adapter was designed against read-only inspection of the existing Task OS `task_rows()` field layout, but no production task dataset was exported, and no Asya-side import has been tested. This is **not** a claim of two-way integration.

## 10. Binary asset bundle v2 (provisional, alpha.4)

This section supplements rather than modifies the two-entry v1 archive. A v2 bundle ZIP MUST contain `bundle-manifest.json`, `context.json`, and zero or more `assets/<lowercase sha256>` entries. Directory entries, duplicate entry names, encrypted entries, symbolic links, unsupported compression types and any unlisted entry are invalid. The number of attachments is at most 32. Every binary entry is at most 2 MiB; `context.json` is at most 4 MiB; the total of context and attachment bytes is at most 12 MiB. ZIP bytes are bounded to 12 MiB + 65536, manifest bytes to 32768.

All JSON must use canonical UTF-8 encoding defined in section 1. The manifest has exactly these top-level fields:

```json
{"assets":[{"media_type":"application/octet-stream","path":"assets/<sha256>","sha256":"<sha256>","size":9}],"context":{"path":"context.json","sha256":"<sha256>","size":123},"format":"owl-asset-bundle","version":2}
```

The `assets` array is sorted lexicographically by SHA256 and must match the envelope `attachments` exactly, without extras or duplicates. Each envelope attachment URI is `owl-asset:sha256:<sha256>`; no network URIs or filesystem paths are accepted. The only binary entry path for an attachment is `assets/<sha256>`. SHA256 covers the raw uncompressed attachment bytes. Readers MUST verify every binary entry and every reference before making anything available to callers. The API returns inert bytes; no automatic execution, deserialization, network fetch, or extraction is permitted.

Compatibility: v1 decoders intentionally reject v2, and v2 decoders reject v1. Conversion requires explicit reconstruction and validation, not silent fallback. Detached signatures from section 6 can cover the entire v2 ZIP byte stream. The bootstrap v2 contract remains experimental until independent implementations and migration tests are completed.

## 11. Explicit envelope migration v1 → v2 (alpha.5)

Only a validated v1 `owl-context-envelope-1` may migrate into a v2 bundle. The producer MUST keep the original v1 archive unchanged, supply every binary attachment locally under its SHA256 filename, verify every digest, reject duplicate hashes, and create a distinct output path. Legacy attachment URI text is NOT dereferenced and is replaced by the content-addressed `owl-asset:sha256:<digest>` URI; the original v1 file remains the provenance source for previous URI metadata. Unknown payload types are rejected rather than coerced. A missing attachment MUST abort before emitting any destination. No automatic tool/event replay is authorized by migration. A v2 consumer must still validate every ZIP entry, content hash and envelope reference.


## 12. Detached Ed25519 support for v1 and v2 bundles (provisional)

The optional Ed25519 sidecar defined in section 6 is intentionally **container-version agnostic**. The verifier MUST first validate the complete source archive as exactly one of: v1 `owl-bootstrap` or v2 `owl-asset-bundle`. Unknown formats, malformed ZIP entries and invalid asset hashes MUST be rejected before signature verification. For either accepted format, the signed message remains `ASCII("OWL-OWLPACK-SIGN-V1") || 0x00 || SHA256(archive_raw_bytes)`; the old signature field `version: 1` is the sidecar wire-format version, not the bundle version. Recipients MUST maintain a separately authenticated trust mapping for the public key. This does not imply authority to execute imported tool events or follow untrusted URLs.


## 13. Bidirectional Python ↔ Node v2 conformance (alpha.7 source, provisional)

A dependency-free Node.js 22 implementation now independently **reads and writes** v2 bundles. The Node writer emits stored ZIP entries with the exact v2 manifest and content-addressed attachment semantics, uses atomic no-overwrite output, and never executes tool events. The Python `unpack_bundle` reader and a separate stdlib-only Python consumer both verify synthetic Node-written bundles, including Unicode and binary assets. The Node reader independently verifies Python/OpenSSL-generated Ed25519 signatures using a trusted public key supplied out of band.

**Interoperable numeric subset:** the Node implementation accepts only safe integer JSON values (and rejects negative zero), and valid Unicode scalar strings. This is the provisional `P1` portable JSON profile in [docs/PORTABLE_JSON_P1.md](docs/PORTABLE_JSON_P1.md). It is a subset of the existing Python bootstrap serialization, **not a breaking change** to previously written v2 archives. A Python v2 bundle containing floating-point JSON may be valid under section 10 but is **not** P1-portable. Consumers must reject such archives rather than silently round or normalize their contents.

The Node CLI supports offline `inspect`, signature `verify`, and `pack` from a canonical local envelope and hash-named asset files. The Node writer does not sign automatically. GitHub Actions tests Python→Node and Node→Python; none of these tests imply that Claude, Codex, Gemini, Hermes or Asya can restore proprietary runtime sessions.
