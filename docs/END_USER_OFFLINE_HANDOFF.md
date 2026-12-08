# Offline OWL handoff: installation and safe first use

**Pre-release documentation, not a production release.** The standalone text-only
CLI does not invoke an LLM, contact external providers, read account memory, or
modify Asya. The PR branch includes synthetic fixes for blockers
[#20](https://github.com/vsdsgn/open-work-ledger/issues/20) and
[#21](https://github.com/vsdsgn/open-work-ledger/issues/21), but it is still
**unreleased** and not validated against real private exports. Use only
disposable synthetic fixtures until independently reviewed and accepted.

## Install without runtime network access

Requires Python 3.11+ and an already-built local wheel. Build from a reviewed
checkout with local `setuptools >= 68` and `wheel` installed; build tools must be
installed in advance. This build step uses no package index:

```sh
python3 -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir ./dist-offline .
```

Move the wheel to the target machine through a trusted channel. In an empty
working directory on that machine, create an isolated virtual environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps ./dist-offline/open_work_ledger_bootstrap-*.whl
.venv/bin/owl-handoff --help
```

The package has no runtime Python dependencies. These Unix-style commands are
not a verified Windows install guide. `0.1.0a8` is an unpublished alpha, not an
endorsed stable release. The `dist-offline` directory should not be committed.

## Synthetic-first handoff

Prepare a `context.json` with **fabricated data only**:

```json
{
  "schema": "owl-context-envelope-1",
  "goal": "Continue this synthetic example",
  "source": "local-fixture",
  "messages": [{"role": "user", "content": "Hello, synthetic world"}],
  "tool_events": [],
  "attachments": []
}
```

```sh
.venv/bin/owl-handoff pack context.json example.owlpack
.venv/bin/owl-handoff inspect example.owlpack
.venv/bin/owl-handoff text example.owlpack handoff.txt
.venv/bin/owl-handoff request example.owlpack anthropic model-placeholder request.json
```

The resulting `handoff.txt` is the **plain text you can manually paste** into a
supported model interface. `request.json` is a non-executable API request body
for tooling you operate separately. Neither command sends data, executes tools,
or performs a paid inference. Keep archives and handoff text private; they may
contain full prompts and responses.

## ChatGPT official export: pre-release, synthetic validation only

`conversations.json` must be an export JSON list no larger than 32 MiB. The
current CLI requires selecting one conversation ID; it does **not** bulk-import
a ChatGPT account. Never upload an actual export to a public CI job or issue.

```sh
.venv/bin/owl-handoff list-chatgpt conversations.json index.json
.venv/bin/owl-handoff audit-chatgpt conversations.json CONVERSATION_ID audit.json
```

`list-chatgpt` omits titles and message bodies by default. The audit reports
skipped branches and metadata. Import is limited to a single selected ancestry
chain of supported plain-text turns; alternatives, tools, attachments,
multimodal data, hidden memory, projects, custom instructions and account state
are **not** transferred. Provider adapters may reject incompatible roles and
turn order, rather than synthesize a false lossless conversion.

**Safety status:** synthetic regressions for hidden/tool-directed messages
(#20) and output replacement (#21) now pass on this PR branch. Release safety
and genuine export compatibility are **not yet independently certified**.
Use fresh, non-synced disposable folders for testing. Integrity hashes are
not a guarantee of sender authenticity. No production Asya integration is
part of this procedure.

The reproducible local acceptance script is `ops/owl-offline-wheel-smoke.sh`.

## Release-gate verification

`ops/owl-release-gate.sh` runs the explicit safety acceptance checks, which
are also included in ordinary Python CI for regression prevention. The
current synthetic gate passes, but end-user release approval is still pending.
See `docs/RELEASE_SECURITY_GATE.md`.

## Cross-provider preflight

Use `.venv/bin/owl-compat example.owlpack` to view a metadata-only, offline
compatibility report before choosing a provider. See
`docs/OFFLINE_COMPATIBILITY.md`. This is **not** a provider connection test.

## Multiple ChatGPT conversations and large exports

Use `owl-handoff batch-chatgpt conversations.json ./owl-chatgpt-export` to
process the source JSON array incrementally and create per-conversation archives
with an explicit skipped-item report. See `docs/CHATGPT_BATCH.md`. The older
`list-chatgpt`, `audit-chatgpt` and `import-chatgpt` single-conversation
commands still have a 32 MiB source limit; batch mode uses its own explicit
per-record and output limits. This does not migrate account memory or projects.

For exports that include `conversations-000.json`, `conversations-001.json`,
etc., point `batch-chatgpt` at the **extracted folder** instead of a single
JSON file. See `docs/CHATGPT_BATCH.md`.
