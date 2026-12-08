# OWL Universal Text Handoff (offline alpha)

A shared two-step, provider-independent, **offline** history handoff workflow.
It is available for OpenAI/OpenRouter, Anthropic, and Gemini text-only API
request/response shapes. It does **not** fetch consumer chat history, run tools,
make provider calls, authenticate provider-origin responses, or transfer hidden
provider memory. Existing account/session state is never edited.

## CLI

```sh
# 1. Produce a verifiable and INERT request for a different model.
owl-bridge prepare ./history.owlpack anthropic model-placeholder ./prepared
owl-bridge verify-prepared ./prepared

# 2. The caller may separately provide a legitimate response JSON, obtained
# through permitted tooling. OWL never sends the request or consumes keys.
owl-bridge accept ./prepared ./supplied-anthropic-response.json ./accepted
owl-bridge verify-accepted ./accepted

# 3. Continue the same thread in a third provider.
owl-bridge prepare ./accepted/context.owlpack gemini model-placeholder ./next
owl-bridge verify-prepared ./next
```

Only plain-text content is supported. Source context with tools, attachments,
extensions, unsupported roles or other incompatible semantics is rejected.
For OpenAI/OpenRouter responses with nonempty `reasoning` or
`reasoning_details`, an explicit `--allow-reasoning-loss` flag is required;
the report lists *field names* dropped, not private field values. Tool calls,
refusals and audio/media cannot be silently omitted.

Each prepared directory includes `source.owlpack`, `request.json`,
`report.json`, and last-write `READY.json`. Each accepted directory
includes the immutable original source package, inert provider request,
continued `context.owlpack`, `loss-report.json`, and `READY.json`.
Private file mode and exclusive destination creation are enforced.
Verification checks archive integrity, SHA-256 hashes, request-body
reproducibility, chain continuity, preservation of visible answer text, and
the exact set of expected files. These hashes detect tampering but are **not**
cryptographic provenance; the receipt always says
`origin_authenticated=false`, `provider_calls_made=0` and
`full_provider_response_lossless=false`.

When the source ends in a user message, the exact OWL goal suffixed onto the
sent provider request's last user message is materialized in the continued
archive, with `last_user_goal_materialized=true` in the receipt. This
prevents a later model from losing an instruction actually seen by an earlier
model. When the source ends in an assistant message, the goal is represented
as a new user turn in the continued history.

Acceptance tested with a synthetic 4 × 4 provider sequence A -> OWL -> B,
including tampering, refusal of unacknowledged hidden reasoning, symlinks,
existing destinations, user-tail goal integrity and metadata-only status.
A **paid second-model call has not been demonstrated**; this code is only
the transport-neutral adapter and cannot prove real application session
compatibility. No private source material should be uploaded to public CI.

## 2026-11-04: verified source/request snapshot in bridge acceptance

`owl-bridge prepare` now validates the exact captured source `.owlpack` bytes, rather than reopening a potentially changed source while constructing the provider request. `owl-bridge verify-prepared` captures `source.owlpack` and `request.json` exactly once and validates their content against the prepared receipt. `owl-bridge accept` publishes **those captured verified bytes**, never a second read from the prepared directory after response processing. This prevents a time-of-check/time-of-use race where another process mutates the supplied package just before accepted output publication. Two deterministic regression tests simulate mutations after the snapshot and verify that the accepted package remains independently valid. This is file integrity, not cryptographic sender authentication or real provider execution.
