# OWL — source-bound Gemini live acceptance (manual-only)

**Purpose:** verify that the exact original synthetic Pocket Tasks JSON artifact authored in the earlier Claude Code pilot (SHA-256 `deab1187b9462df1370dd8f6f535f60af293a6a1a824f118a9b7960e3d82e134`) is included in a **real** OpenRouter request to `google/gemini-3.1-flash-lite`. This closes the source-artifact-input gap in the older Gemini → GPT → Claude experiment if a real run succeeds.

## Controlled invocation

**Live result — passed:** The restricted `PROJECT_SOURCE_BOUND_GEMINI` workflow was published through the authorized GitHub connector (the VPS OAuth token itself lacked workflow scope). The manual-only [GitHub Actions run 42091584214](https://github.com/vsdsgn/open-work-ledger/actions/runs/42091584214) completed successfully with one real Gemini call (provider-reported cost **$0.000459**) and independently verified OWL context, next-model request, and original Claude seed SHA-256. The saved evidence was downloaded and reverified on the isolated VPS. The commands executed were:

```sh
python -m unittest -q tests.test_project_source_live_probe
python -m workledger.project_source_live_probe \
  "$RUNNER_TEMP/owl-source-bound-evidence" --confirm-one-paid-call
python -m workledger.project_source_live_probe \
  "$RUNNER_TEMP/owl-source-bound-evidence" --verify-only
```

The script makes one **free key-cap GET** followed by exactly **one paid POST**, with a 512-token maximum and fixed synthetic two-file source. It requires a provider-side key cap of at most $50 for the current period, BYOK-included charging, non-management privileges and at least $0.01 remaining. **This $50 cap is not a $0.05 hard cap.** The $0.05 per-call cost check is post-response accounting, so it cannot prevent an unexpected larger charge. The user previously authorized use of the $50-limited test key. No automatic retries on unknown outcomes.

## What the acceptance records

- A durable `attempt.json` is written *before* the POST. If the provider response is interrupted, the attempt remains `POST_OUTCOME_UNKNOWN` and must not be blindly retried.
- The provider response must report the exact requested model ID and token/cost usage.
- The response is imported through strict `owl-bridge accept` with explicit hidden-reasoning loss handling. Raw provider JSON is deleted after projection; the private evidence package contains only synthetic visible text and redacted shape/hash receipts.
- A **new inert OpenRouter request for GPT-4.1 mini** is prepared with the original source + Gemini's returned text.
- `--verify-only` independently reruns OWL archive and request continuity checks without another model call. Provider origin is supported by the authorized TLS request and CI logs, **not by a cryptographic vendor signature**.

## Not proven

This is neither a transferred Claude account/session nor an active recipient coding agent. Tool state, OAuth accounts, skills execution, production automations, and deployment side effects remain untransferred. A successful Gemini response must be followed by independently checked target-agent file edits, return mapping and explicit side-effect/cutover approvals.

The test may use only the **fixed synthetic Pocket Tasks seed**. Never replace it with live Design Bro, corporate project data, personal history or private credentials.
