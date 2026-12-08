# Offline cross-provider compatibility preflight (alpha)

The **`owl-compat`** command reads and verifies a local OWL v2 `.owlpack`,
then reports whether its *plain-text conversational structure* can be expressed
by the currently implemented request adapters for OpenAI, OpenRouter,
Anthropic and Gemini. It never calls a model or sends a network request.

```sh
owl-compat context.owlpack
# From a source checkout instead:
python -m workledger.compat_cli context.owlpack
```

The JSON report includes an archive integrity hash, counts of messages,
attachments and tool events, and per-provider `text_request_supported` status.
It intentionally **never prints conversation content, goals or binary assets**.
An unsupported structure returns `reason: unsupported_source_structure`.
The command fails when the local archive itself is invalid.

## What this does *not* mean

- `text_request_supported=true` means only that an inert JSON request body can
  be built for that provider. It does not verify current live API acceptance,
  authentication, pricing, performance, model equivalence, or response handling.
- This command does **not** migrate ChatGPT/Claude/Gemini user accounts,
  personal memory, tool states, tasks, hidden reasoning, or provider sessions.
- An OWL v2 archive may retain opaque events and local binary attachments,
  but none of the four text-only provider request adapters accept these
  structures automatically. In that case the report is **unsupported**, not
  silently lossy.
- The report always says `release_ready: false`. Actual release readiness
  requires passing `ops/owl-release-gate.sh`, resolving issues #20 and #21,
  a reviewed release, and explicit acceptance on authorized real exports.
- This reads local private archives; keep them in a trusted local environment.
  The output hash and structural counts should also be handled as metadata.

To validate without uploading an actual conversation, run
`ops/owl-offline-wheel-smoke.sh` using its fabricated fixture.
