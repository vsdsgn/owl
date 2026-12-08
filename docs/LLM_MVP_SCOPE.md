# LLM-compatible MVP: verified scope and blockers

Goal: standalone offline LLM context handoff before Asya integration. API adapters are not consumer-account migration.

## Compatibility matrix

| Provider | Offline request and supplied response | Native account import/export |
|---|---|---|
| OpenAI Chat Completions | Text-only fixtures | Not supported |
| OpenRouter | Text-only fixtures; real response issue #12 | Not supported |
| Anthropic Messages | Text-only fixtures | Not supported |
| Gemini GenerateContent | Text-only fixtures | Not supported |
| Other OpenAI-compatible APIs | Not certified | Not supported |

## Standalone CLI for ChatGPT exports (new alpha path)

The `owl-handoff batch-chatgpt conversations.json ./new-private-dir` command
now reads a UTF-8 JSON export array incrementally, outputs verified OWL v2
`.owlpack` archives per supported selected text branch, and a metadata-only
loss report plus last-write `READY.json`. See `docs/CHATGPT_BATCH.md` for output
limits, privacy options and critical loss disclosures. This does **not** transfer
provider accounts, memory, projects, tools, alternative branches or multimodal
content, nor is a genuine private export yet validated.

## Legacy low-level offline CLI sequence

1. Prepare a valid owl-context-envelope-1 JSON and an empty asset directory. Never use secrets.
2. Run: python -m workledger.assets_cli pack context.json ./empty-assets context.owlpack
3. Run: python -m workledger.assets_cli inspect context.owlpack
4. Run: python -m workledger.assets_cli restore context.owlpack ./restored
5. Run: python -m workledger.vendor_cli build ./restored/envelope.json anthropic YOUR_MODEL ./request.json
6. Obtain a supported response JSON independently. No provider call is made by OWL.
7. Run: python -m workledger.vendor_cli accept ./restored/envelope.json anthropic ./response.json ./accepted
8. Run: python -m workledger.assets_cli pack ./accepted/envelope.json ./empty-assets ./continued.owlpack
9. Verify continued.owlpack using assets_cli inspect and restore into a fresh directory.

These are existing low-level commands; the newer batch command does not yet make a fully polished end-user migration product. The provider request is not a native ChatGPT/Claude account import. The supplied response is not proof of genuine inference.

## Explicit limits

- Vendor adapters reject unsupported tool events, attachments, roles and multimodal content rather than silently discarding them.
- OWL v2 can preserve content-addressed binary bytes, but vendor adapters cannot send them.
- Hidden reasoning, memory, permissions, provider sessions and proprietary tool state are not portable.
- SHA256 is integrity only; use independently trusted Ed25519 keys for authenticity.
- Use fresh staging directories, synthetic data and no production Asya services.

## MVP acceptance still required

- One user-facing offline import / inspect / handoff CLI with clear loss report.
- Importers for documented real export formats with redacted fixture tests.
- Independent Python/Node CLI E2E, malformed input coverage, green CI.
- Isolated VPS staging acceptance, security review and versioned release.
- Defer production Asya/Hermes integration until the standalone MVP is accepted.

## Vendor-neutral provider wire import and export

In addition to the ChatGPT app-export importer, `owl-interop` supports
strict offline ingestion of **text-only provider API message JSON** from
OpenAI/OpenRouter, Anthropic and Gemini, and projection of OWL v2 to the
other providers. This is independent of source chat application, but does
not equal native consumer account/history migration. See
`docs/WIRE_INTEROP.md` and `tests/test_wire_interop.py`.
