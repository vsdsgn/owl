# OWL → native Hermes v0.21.6 session-history bridge (staging only)

**Status: isolated integration under test.** The bridge targets the actual NousResearch Hermes Agent v0.21.6 API `SessionDB.import_foreign_history(...)` and its model-facing `get_messages_as_conversation(...)` resume projection. Hermes source is checked out in CI at immutable commit `818c13be1dc4fd28987e1e881a9408224afd4535`.

## What this does

1. Validate an `owl-context-envelope-1` for strictly **plain-text user/assistant turns only**.
2. Generate a deterministic, non-secret provenance identity from SHA256 of the canonical OWL envelope. It does not copy filesystem paths into the Hermes provenance metadata.
3. Use Hermes' *native* foreign-history import API to mint or reuse a session in a **disposable isolated test database**, never in the running Asya/Hermes DB.
4. Read back all stored turns through Hermes' export API. The integration test closes the DB and opens it in another process, then checks **Hermes' model-facing resume conversation** for exact role/text equality and tests repeated import is idempotent.

No model invocation is made. The imported session is **ready to be resumed manually** by a future operator using Hermes' own interface; a successful import is not proof of external inference or tool replay. The original OWL goal is retained in the import plan and receipt (hashed), but an extra fabricated user turn is **not** injected into the saved transcript.

## Intentionally blocked

- Binary attachments, opaque tool events, message extensions, system/developer/tool roles and empty turns; these require separately reviewed semantics.
- Silent conversion, automatic resumption or network calls.
- Opening/writing any supplied production DB; the bridge requires a caller-created `SessionDB` whose resolved path is a `state.db` inside a folder named `owl-hermes-staging`, and an absolute staged workspace below that folder. The profile must start with `owl-`.
- Any write without the explicit `STAGING_APPROVAL` acknowledgment. Production integration is NOT exposed by this bridge.
- Copying personal chat history or secrets into GitHub fixtures.

## Offline staging CLI

```sh
# Validate and inspect metadata without writing a Hermes database.
owl-hermes preview /path/to/synthetic.owlpack \
  --staging-root /tmp/owl-run/owl-hermes-staging

# Import a plain-text OWL conversation into a DISPOSABLE Hermes database.
# The staging directory must be named exactly "owl-hermes-staging".
owl-hermes import-staging /path/to/synthetic.owlpack \
  --staging-root /tmp/owl-run/owl-hermes-staging \
  --confirm-isolated-import
```

The staging directory must be named exactly `owl-hermes-staging`.

The CLI first validates the entire archive and the OWL plain-text subset, then creates only the isolated staging tree and calls Hermes' real `SessionDB.import_foreign_history`. It prints a session ID and verification counts, no private transcript text. Repeating the import is idempotent. After import, the operator may separately inspect/resume this session using Hermes' native UI in a **test environment**; `owl-hermes` does not run any agent turn.

## Acceptance

The `hermes-native-staging` GitHub Actions job checks out the real upstream Hermes v0.21.6 source at the pinned commit and runs `interop/hermes_native_e2e.py` with `HERMES_HOME` and `HOME` pointed to the GitHub runner's disposable filesystem. The script imports **only** a small synthetic task into an isolated SQLite database; no gateway, tools, model calls, production credentials or VPS access are involved.

The regular OWL test suite also includes `tests/test_hermes_bridge.py` for fail-closed validation, provenance, idempotence, staging restrictions and read-back mismatch detection.

## What remains before claiming real Hermes/Asya agent E2E

- Execute a controlled **model turn** from the imported Hermes session through a provider with a **provider-enforced budget**, explicit permissions and usage receipts.
- Test against the *deployed Asya/Hermes build*, not just the publicly pinned upstream source.
- Confirm gateway profile routing, tools, attached evidence, ASYA task-state synchronization and no unintended side effects.
- Test safe two-way Hermes export back to OWL and recover after a process restart.

Until then, this is native **session-history persistence/resume-projection integration**, not a completed autonomous agent handoff.


## Isolated real-agent execution follow-up

The follow-up `hermes-agent-loopback` CI job has now exercised the **real** Hermes AIAgent conversation loop from the imported session against the upstream fake HTTP LLM. It inspected the actual outbound context and persisted response, then returned a text-only OWL bundle. See [HERMES_AGENT_LOOPBACK.md](HERMES_AGENT_LOOPBACK.md) for exact acceptance and limitations. This does NOT prove paid provider, live gateway or Asya production resumption.
