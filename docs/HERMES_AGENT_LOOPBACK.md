# OWL → Hermes → model turn → OWL (native loopback acceptance)

**Status:** Synthetic but **actual Hermes Agent v0.21.6 conversation execution** has passed in a disposable GitHub Actions runner. No live user, production Asya, paid provider or tool execution is involved.

## Full exercised chain

1. Create a small synthetic OWL plain-text envelope containing a unique context marker.
2. Import it into a brand-new isolated `owl-hermes-staging/state.db` using Hermes' actual `SessionDB.import_foreign_history` method.
3. Resume it using Hermes' own `_load_resume_target` (not a fake resume parser).
4. Construct the real pinned upstream `run_agent.AIAgent` and invoke `agent.run_conversation(..., conversation_history=imported_history)`.
5. Route Hermes' real OpenAI Chat Completions HTTP transport exclusively to the upstream test `FakeLLMServer` bound to `127.0.0.1`. It returns a scripted, deterministic text completion — no external LLM account is accessed.
6. Inspect the recorded HTTP request to confirm the **imported context marker** and next user prompt both reached the model transport. Verify the genuine agent stored the new assistant response in Hermes SessionDB.
7. Project the resulting Hermes session back to a **text-only OWL envelope**, pack it as `.owlpack v2`, and validate it with the independent OWL Python reader. The original goal survives, and the new answer is included.

GitHub Actions `hermes-agent-loopback` job checks out the pinned upstream Hermes v0.21.6 source commit `818c13be1dc4fd28987e1e881a9408224afd4535` and runs `interop/hermes_agent_loopback_e2e.py`. It uses a fresh ephemeral database and a synthetic fake API key, with no production credentials, user messages, external API tokens or VPS interactions.

## Export contract and lossiness

`workledger.hermes_export.export_hermes_text_projection` is a **read-only, staging-only, text projection**, NOT full Hermes state portability. It fails closed when it encounters actual tool calls/effects, opaque multimodal messages, reasoning fields, compaction or archived messages, branching and unsupported roles.

Even for accepted plain text, **timestamps, model configuration, provider details, per-message IDs, token counts and activity state are not transferred**. The result contains a receipt with `projection: hermes-text-only-lossy-metadata` and `metadata_not_ported`, so clients cannot mistake it for lossless Hermes state recovery. The original OWL goal is provided by a verified import plan, since Hermes stores chat history but not OWL-specific goal semantics.

## Staging-only round-trip CLI

Import a validated **text-only** OWL archive to an isolated Hermes staging DB, then export the updated text transcript as a *new* OWL v2 archive. An existing output is never overwritten.

```sh
owl-hermes preview /absolute/source.owlpack --staging-root /tmp/owl-test/owl-hermes-staging
owl-hermes import-staging /absolute/source.owlpack --staging-root /tmp/owl-test/owl-hermes-staging --confirm-isolated-import
# After separately running a Hermes agent turn in the disposable staging DB:
owl-hermes export-staging /absolute/source.owlpack --staging-root /tmp/owl-test/owl-hermes-staging --session-id <Hermes-session-id> --output /tmp/owl-test/returned.owlpack
```

The exporter opens Hermes SessionDB **read-only**, validates import provenance against the supplied original OWL archive, rejects tool/reasoning/multimodal/archived content and produces a receipt listing discarded metadata categories. The original `.owlpack` and Hermes DB are not modified by export. The staging importer does not execute agent turns; the CI loopback test demonstrates a separately constructed Hermes AIAgent continuing the imported transcript.

## This does NOT establish

- A genuine paid OpenRouter/OpenAI/Anthropic/Gemini inference, provider usage receipts or cost controls.
- Ability to resume the deployed Asya/Hermes process or gateway via Telegram.
- Portability of tools, file attachments, hidden reasoning, permissions or entire proprietary runtime sessions.
- External action permissions or unattended automatic agent execution.

Before enabling a real provider, enforce a **provider-side budget and isolated credential**; add a separately reviewed transport and durable usage/retry reconciliation. Run a sandbox deployment acceptance test before any production Asya change. The repository's `/goal` stays **IN_PROGRESS**.
