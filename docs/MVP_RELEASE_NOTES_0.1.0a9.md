# OWL 0.1.0a9 — standalone offline MVP

**Prerelease / alpha.** This is a **working offline text interoperability MVP**.
It is **not** a production agent runtime, native account exporter, automatic
tool replay engine, or universal live LLM router.

## What can actually be used

- New `owl-mvp demo`, `prepare` and `verify` commands.
- Supported source format adapters (subject to loss/capability rules) →
  validated OWL v2 context → inert OpenAI/OpenRouter/Anthropic/Gemini JSON.
- Independently checked single-file `.owlroute`, human-readable quoted
  transcript, SHA-256 manifest, explicit model/metadata loss receipts.
- Non-overwriting private local output; zero network requests and zero
  paid inference from `owl-mvp`. No Asya or production project changes.
- ChatGPT selected-conversation import now recognizes both `id` and
  `conversation_id`, rejects conflicting identifiers.
- Human-readable text quotes untrusted message/goal text as JSON strings
  so a multiline message cannot forge a standalone role header.

## Acceptance evidence

- Isolated personal VPS staging (2026-11-05).
- 376 Python unittest cases **OK** (22 skipped/conditional).
- 11 explicit release security gates **OK**.
- Offline dependency-free wheel build/install on fresh venv **PASS**
  using system Python 3.12 with preinstalled build tools.
- One-command synthetic demo, all four provider shapes, loss refusal,
  tampered files and concurrent/existing output protections tested.
- Node v2 independent interoperability remains covered by hosted CI;
  new prerelease head must pass its own GitHub Actions jobs.
- First-party real **redacted** OpenRouter text transport run
  `41893133980` verified independently previously; it is **not**
  proof the new standalone `owl-mvp` command does live inference.

## Known limits / deferrals

1. `owl-mvp` creates provider-ready **inert requests**; no model API
   invocation or automatic second-agent turn is made by this command.
2. Native Claude/Codex/Gemini account/session state, memory, tool effects,
   workspace files, hidden reasoning, and executable permissions are not
   migrated. Missing representable content fails closed.
3. Genuine private account exports and arbitrary vendor agent versions have
   not all passed independent end-user conformance tests.
4. Sender authenticity requires separately trusted signatures, not SHA-256.
   Plaintext conversation archives should be encrypted at rest and in transit.
5. The real Claude 14-turn history -> OpenRouter -> second agent paid E2E
   remains blocked by authorized key/runner access constraints; no bypass
   was made and no private session was uploaded to GitHub.
6. Existing PR #19 review threads include unresolved findings for broader
   experimental adapters. This prerelease should not be interpreted as a
   broad security audit or a stable API contract.

## Start

See [MVP quickstart](MVP_QUICKSTART.md). After installing the package:

```sh
owl-mvp demo ./owl-demo --provider anthropic --model claude-sonnet-4-5
owl-mvp verify ./owl-demo
```

`./owl-demo` must be a new path. Exported text/ZIP contains the original
conversation; use private storage. Release tag identifies this functionality
only, not the entire larger /goal roadmap.
