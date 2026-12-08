# OWL offline provider request adapters — alpha

This adapter is a **wire-format bridge**, not a network client. It accepts a validated OWL `owl-context-envelope-1` with **text messages only**, constructs a provider-shaped request, and can consume an explicitly supplied provider-shaped response to produce a new OWL transcript and an **unverified** receipt.

No HTTP request is sent, no key is read, no billing occurs, no tool is executed, and no vendor login/session state is transferred. A successful test proves only that JSON shapes and synthetic continuation work.

## Supported request shapes

| Provider key | API family | Request body | Special handling |
|---|---|---|---|
| `openai` | Chat Completions | `model`, `messages`, `max_completion_tokens` | Retains system and developer roles |
| `openrouter` | Chat Completions | `model`, `messages`, `max_tokens` | Retains system and developer roles; accepts namespaced model IDs |
| `anthropic` | Messages | `model`, `system`, `messages`, `max_tokens` | One leading system instruction; rejects developer/tool roles |
| `gemini` | GenerateContent | `contents`, `systemInstruction`, `generationConfig` | One leading system instruction; maps assistant to model |

All request bodies contain an explicit continuation goal. When the last original message is a user message, the goal is appended to that message in the **outgoing request only**. Otherwise the goal is a new user turn. The OWL source envelope is not modified by request construction.

### CLI (offline only)

Install the package and prepare `envelope.json` containing a validated `owl-context-envelope-1`:

```sh
owl-vendor build envelope.json openai gpt-4.1-mini openai-request.json --max-output-tokens 256
owl-vendor build envelope.json anthropic claude-sonnet-4-5 anthropic-request.json
owl-vendor build envelope.json gemini gemini-2.5-flash gemini-request.json
owl-vendor build envelope.json openrouter deepseek/deepseek-v3.2 openrouter-request.json
```

The generated request is a JSON object with `provider`, `endpoint`, `body`, `envelope_sha256`, `network_permitted:false` and `tool_replay_permitted:false`. It is not directly sent. Review and explicitly transmit only `body` to the correct provider through a separate authorized transport, with independent key/credit limits.

Given an externally supplied response JSON (or a synthetic fixture), validate and append it without claiming real inference:

```sh
owl-vendor accept envelope.json openai supplied-response.json ./new-output-dir
owl-vendor build ./new-output-dir/envelope.json anthropic claude-sonnet-4-5 next-request.json
```

`new-output-dir` must not already exist. It receives `envelope.json` and `receipt.json` (0600 files). The receipt contains `provenance: supplied-response-unverified`, response SHA256 and unverified usage as supplied. A response JSON is not a payment receipt or proof that a provider was actually called.

## Fail-closed contract

- Rejects all OWL `tool_events`, `attachments`, `tool` messages and message `extensions` in the text-only request builder. No silent loss of structured evidence.
- Rejects unsupported roles and role ordering, multiple system instructions for Anthropic/Gemini, consecutive same-role turns for those providers, empty text, unsupported model IDs and excessive output limits.
- Rejects non-text responses, tool/function calls, incomplete/blocked completions and multiple candidates.
- Does not fetch assets, run tools, send HTTP, or read environment secrets.
- An OWL archive containing embedded binary attachments must be handled separately. Do not strip attachments to force this text-only adapter to accept it.
- For paid real inference, a separate transport must enforce provider-side spending limits, idempotency/reconciliation, consent and key isolation. Never infer a real model call from a synthetic fixture.

## Conformance

`tests/test_vendor_requests.py` and `tests/test_vendor_cli.py` cover provider request shapes, rejected evidence and malformed responses, synthetic three-provider continuation, cross-process CLI, no-overwrite, unverified provenance, and preserved OWL source. These tests **do not** establish Hermes, Asya, Codex, OpenCode or live vendor interoperability.
