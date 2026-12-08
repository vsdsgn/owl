# OpenRouter one-shot paid inference probe (manual, capped, synthetic only)

**This stage does NOT automatically spend credits.** Default CI runs only mocked tests and `owl-openrouter dry-run`. The paid GitHub workflow is **workflow_dispatch-only**, has no push/PR/schedule trigger and requires an explicit choice `ONE_CAPPED_PAID_CALL`.

## Purpose

Prove that a real OpenRouter HTTPS inference response can be recorded as a new OWL v2 text checkpoint with token/cost evidence, after the provider has confirmed an **enforced per-key lifetime limit**. This is separate from Hermes/Asya production. The earlier Hermes native loopback tests used only a scripted local model.

Official documentation:
- [Key information: GET /api/v1/key](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-key)
- [Limits and budgets](https://openrouter.ai/docs/api/api-reference/limits)
- [Usage accounting](https://openrouter.ai/docs/guides/administration/usage-accounting)

## OpenRouter API details verified

OpenRouter’s official support documentation explicitly requires `usage: {include: true}` when the caller needs usage data in the completion response. The OWL probe requests this, and rejects successful-looking model replies if cost or token accounting is missing. This data is reported by OpenRouter, not independently audited.

## One-time prerequisite, outside this repository

Create a **new dedicated OpenRouter API key** for OWL. This is not an existing personal/production key and must NOT be a management or provisioning key.

Set the key properties:
- **Lifetime spending cap:** `$0.25` or less (not a daily/monthly reset).
- At least `$0.01` remaining before the test.
- **Include BYOK usage in the limit** enabled (even though this test does not request BYOK).
- Do **not** give it access to additional vendor credentials, production data or ongoing bot traffic.

OpenRouter enforces per-key spending limits server-side. `GET /api/v1/key` reports `limit`, `limit_remaining`, `limit_reset` and `include_byok_in_limit`; OWL checks all of them before permitting one paid POST. The local runner's estimated token cap alone is **not** a provider-enforced monetary cap.

Add this single dedicated key to repository **Actions secret** named `OWL_OPENROUTER_TEST_KEY`. **Never paste it into chat, Vault, Git commits or workflow inputs.**

No management key or key-creation API permission is required by OWL.

## Running

```sh
# Safe; no environment variables or network:
owl-openrouter dry-run

# Read-only OpenRouter GET /api/v1/key with the isolated env-key (no charge):
OWL_OPENROUTER_TEST_KEY=... owl-openrouter verify-key

# Paid, explicitly opted in, one request only, new output directory:
OWL_OPENROUTER_TEST_KEY=... owl-openrouter execute \
  --output-dir /absolute/new/owl-openrouter-probe \
  --confirm-paid-one-shot
```

Prefer running via GitHub → **Actions** → **OWL OpenRouter One Paid Probe** → **Run workflow**, with `ONE_CAPPED_PAID_CALL`. The default is `NO_PAID_CALL`, which **only validates the key cap with a free read-only GET**, then skips the paid job. The manual workflow runs the key-readiness job before any possible paid request. A missing or uncapped key fails closed before payment.

The code selects exactly one reviewed low-cost model, `google/gemini-3.1-flash-lite`, a fixed harmless synthetic OWL prompt and `max_tokens=48`, no tools, non-streaming response. There is no general-purpose user prompt CLI and no model override for a more expensive model.

## Controls and records

1. Verify `GET /api/v1/key` returns a non-management, non-provisioning key with lifetime `limit <= $0.25`, `limit_reset == null`, BYOK included in the cap and `limit_remaining >= $0.01`.
2. Create a **new** output directory (0700) and durable `attempt.json` marker (0600) **before** the paid POST. Reusing the same output directory is forbidden.
3. Send **one and only one** POST to `https://openrouter.ai/api/v1/chat/completions`, over verified HTTPS and without redirects or implicit proxies. Request **`"usage": {"include": true}`** to receive provider-reported cost/token accounting; disable reasoning and tool use. The **exact canonical POST payload SHA256** must match the preflight digest already recorded in `attempt.json`. No retry, no fallback, no automatic tool call, no private data.
4. Require a single completed plain-text assistant reply, exact synthetic expected marker, nonnegative reported cost **<= $0.25**, reported input and output token counts.
5. GET the key status again for *postflight* usage reconciliation. Credit settlement may lag; do not assume immediate exact delta.
6. Create a self-contained OWL v2 `returned.owlpack` (synthetic transcript only) and `receipt.json` containing request/response SHA256, reported model and cost, token counts and cap before/after. Neither file contains credentials, full request headers, private conversation data or the plaintext key.

On a network timeout, HTTP error, missing usage, or missing postflight status, leave `attempt.json` in **unknown paid outcome** state and **never retry automatically**. Investigate OpenRouter Activity/key usage manually first. If the model's actual reply differs, no successful receipt is claimed, even if the request was billed.

GitHub stores a 7-day Actions artifact containing the **nonsecret attempt marker** even if the paid call fails, plus the synthetic OWL bundle and receipt on success. If a POST times out, review this marker and OpenRouter Activity; never blindly rerun. It does not publish any key or change the deployed Asya/Hermes environment. Provider-reported cost is not an independently audited financial transaction. OpenRouter can also enforce an organization/workspace budget that may be stricter than the key cap.

## Acceptance and next milestone

A successful paid run confirms only **one real paid HTTPS inference plus OWL return checkpoint**, not a real deployed Asya/Hermes session resume. After this, a separate sandbox-only Hermes provider route can be tested with the same spend controls; never enable unattended recurring paid runs without a separate review.
