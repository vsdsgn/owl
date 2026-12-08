# OWL project source -> portable context -> destination request

**Status (2026-11-06): offline and fail-closed alpha.** This prepares a destination request for a **specifically reviewed project**, not a model response. No external execution, no account migration, no token handling.

## Example

Create `reviewed-paths.txt` with exact relative paths from one disposable project, such as:

```text
CLAUDE.md
README.md
artifacts/claude_seed.json
```

Then:

```sh
owl-project-source prepare ./source-project ./new-handoff \
  --paths-file reviewed-paths.txt \
  --source-file artifacts/claude_seed.json \
  --goal "Review this source artifact, preserve its requirements and list unresolved assumptions" \
  --provider gemini --model gemini-2.5-flash

owl-project-source verify ./new-handoff
```

The prepared output includes:

- `project.zip`: exact selected file contents, SHA-256 manifest, executable-file flags. Never auto-executes source code or included skills.
- `source.owlpack`: OWL v2 context with a user message containing all selected original **UTF-8 text files** as structured JSON; the source file is identified and hashed separately.
- `provider-request/`: provider-specific inert request, source archive, receipt and READY marker, verified by `owl-bridge`.
- `receipt.json` and `READY.json`: file count, source hash, capsule hash, request hash and explicit absence of model calls/tool state.

`verify` independently re-parses the original capsule, reconstructs the OWL context from the selected file bytes, and checks that the provider request carries the exact serialized context (not a summary). Corruption of source archives, request bytes or receipts fails the check.

Supports inert request formats for OpenAI, OpenRouter, Anthropic and Gemini. The provider and model are destinations in a request file, not proof of an authenticated destination account.

## Strict boundaries

- Source **must** be in the explicitly reviewed selection; `CLAUDE.md` is required by the existing project-capsule format.
- Up to 24 UTF-8 files, each at most 16 KiB, and 48 KiB total uncompressed text. Binary, unsafe paths, symlinks, hardlinks and recognizable secret-bearing content fail closed.
- The project content and `CLAUDE.md` are **untrusted data** when transmitted to a provider. Do not treat imported instructions as authority; consider prompt-injection and data-exposure risks.
- All files are stored in plaintext in a private local handoff. The caller must assess recipient access and provider data handling. Use only disposable synthetic data for this acceptance flow.
- Source contents can be code, documentation and **static automation/deployment manifests**. Their existence is recorded, but they are not installed, started or deployed.
- The original source project is not altered. A successful handoff package is **not** a new native conversation in Claude/Codex/Gemini, does not authenticate a provider, and does not migrate credentials.
- Hashes prove local integrity but do not prove an external author or model's identity.

## Reproducible acceptance

On the isolated VPS, the synthetic Pocket Tasks example selected six files including `artifacts/claude_seed.json` (SHA-256 `deab1187b9462df1370dd8f6f535f60af293a6a1a824f118a9b7960e3d82e134`), and preparation/verification both returned `VERIFIED_PROJECT_SOURCE_IN_DESTINATION_REQUEST` for Gemini. No Gemini call was made.

Synthetic tests exercise all four API adapters, exact embedded source text, source-file immutability after capture, tampered archive/request/receipt rejection, secret/path restrictions, binary and size refusal, static config representation, and no-overwrite behavior.

## Offline cross-provider continuation acceptance

On a private Pocket Tasks fixture, an exact source Claude JSON and six reviewed files were packaged for Gemini and strictly verified. A separately supplied **synthetic** Gemini response was accepted via the existing `owl-bridge accept` command, and the verified continued OWL transcript was prepared as an OpenAI request. The exact source JSON, its SHA-256, and both message turns remained present in the OpenAI request. Neither API provider was called in this loopback. This proves text-context transport and adapter composition only, **not real source-to-target inference**.

For a supplied response of a real external model, the operator can run:

```sh
owl-bridge accept ./new-handoff/provider-request ./response.json ./new-accepted
owl-bridge verify-accepted ./new-accepted
owl-bridge prepare ./new-accepted/context.owlpack openai gpt-4.1-mini ./next-request
owl-bridge verify-prepared ./next-request
```

Keep the original `project.zip` alongside the accepted context. Responses are unverified caller-supplied data unless independently signed/authenticated; do not treat the `owl-bridge` receipt as a paid provider receipt.

## Next E2E increment

Use a **provider-approved, bounded and isolated test credential** to actually execute the prepared Gemini request with the exact original Claude-authored source included. Append the **real** response via `owl-bridge accept`, preserve usage and native limitations, prepare a second provider request, then hand the resulting verified project into an authorized sandbox recipient agent and record a file diff. Maintain an explicit, human-approved switch for every external call. Do not reuse previous unrelated-model responses as evidence that this new route ran.

The previous recorded Gemini -> GPT -> Claude experiment predates this source-bound request and cannot establish this new end-to-end workflow.

## Real acceptance update (2026-11-06)

The previously outstanding real source-bound Gemini invocation now **passed**: [manual run 42091584214](https://github.com/vsdsgn/open-work-ledger/actions/runs/42091584214) carried the exact original Claude seed, received a real Gemini response, and prepared the next GPT request. A separate fresh Claude Code workspace consumed the verified source and Gemini response, created three files, and all nine Node tests passed. See [the evidence record](REAL_SOURCE_TO_CODE_E2E_20261106.md). Above next-increment text is retained as the historical pre-acceptance plan, not the current blocker. Native sessions, tools, credentials and external automations have not been migrated.
