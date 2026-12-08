# Pocket Tasks — verified OWL cross-agent example

This is the **synthetic, non-production** output of a real artifact handoff:

1. An earlier Claude Code session authored a bounded Pocket Tasks JSON specification.
2. OWL included that exact JSON in a real Gemini Flash Lite request through OpenRouter. [GitHub Actions run 42091584214](https://github.com/vsdsgn/open-work-ledger/actions/runs/42091584214) succeeded; provider-reported cost **$0.000459**.
3. A **fresh** Claude Code Haiku session received that original JSON and Gemini's exact visible answer and wrote the local app and tests, with file writes only. Claude reported cost **$0.00915629**.
4. The owner-run Node tests passed 9/9. OWL before/after receipts verified **3 created, 3 unchanged, 0 modified/deleted**.

## Try locally

Open `index.html` directly in a modern browser to use the offline tasks interface. It uses only browser `localStorage` and local JS; **no server or network**.

Run tests with Node.js 22 or newer:

```sh
node --test tests/task_store.test.js
```

The original Claude-authored source remains in `artifacts/claude_seed.json` (SHA-256 `deab1187b9462df1370dd8f6f535f60af293a6a1a824f118a9b7960e3d82e134`). The real visible Gemini answer is in `artifacts/gemini_plan.md` (SHA-256 `52f25508aa3ecad534adb8c7d3c79e6d9ac35ea28993e8dc3f570db8eb89cd7d`).

## Scope and limitations

The five files here are intentionally **shareable, synthetic test content** with no account data, private session files, API credentials or corporate project information. This example demonstrates transport of reviewed artifact content into new model and coding-agent contexts, **not** native session/account migration, hidden reasoning, OAuth, tools, skills execution, automations or production deployment. Historical private receipts are retained on the isolated owner-controlled VPS, not committed to the repository.

See [the exact acceptance evidence and limitations](../../docs/REAL_SOURCE_TO_CODE_E2E_20261106.md).
