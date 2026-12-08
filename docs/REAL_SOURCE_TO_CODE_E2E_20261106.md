# OWL: real source project → real Gemini → fresh Claude Code → verified files

**Date:** 2026-11-06 (Thailand). **Result:** Successful **synthetic-project**, cross-provider *artifact handoff* with a real model completion and a separate real coding-agent task. This is **not** native session migration.

## Original source

- Pocket Tasks source JSON was generated in an earlier, independent Claude Code experiment.
- Exact source file SHA-256: `deab1187b9462df1370dd8f6f535f60af293a6a1a824f118a9b7960e3d82e134`.
- Two explicitly selected static input files were bundled with OWL (`CLAUDE.md`, `artifacts/claude_seed.json`). The original source JSON was included in the real provider-native request. No credentials or private/corporate history.

## Real destination #1: Gemini via OpenRouter

- Manual-only GitHub Action: [Run 42091584214](https://github.com/vsdsgn/open-work-ledger/actions/runs/42091584214), status **success**.
- Exact model: `google/gemini-3.1-flash-lite`.
- Recorded cost: **$0.000459**; one paid POST, no retries.
- Original source SHA verified in the source archive and returned conversation.
- Gemini visible response SHA: `52f25508aa3ecad534adb8c7d3c79e6d9ac35ea28993e8dc3f570db8eb89cd7d`.
- Gemini response described an offline task tracker with persistent UUIDs, localStorage and idempotent completion. OWL accepted the response and prepared a second provider request offline.
- Private nonsecret GitHub evidence was downloaded to the isolated VPS and independently checked against the archive/response/usage hashes.

## Real destination #2: fresh Claude Code coding task

- A **new disposable Claude Code workspace** received the unchanged source seed plus the exact model response (same SHA). Only Read, Edit and Write tools were allowed; no Bash/MCP tools or deployment.
- Claude Code (Haiku) created exactly 3 files: `src/task_store.js`, `tests/task_store.test.js`, `index.html`.
- The original `CLAUDE.md`, `artifacts/claude_seed.json` and `artifacts/gemini_plan.md` were not changed.
- Independent `owl-workspace` before/after verification: **3 created, 3 unchanged, 0 modified, 0 deleted**. Receipt READY SHA-256: `cf73e89b654f04c0ba725b1ce8f523e516f6ba71fc47449899327c83fac76e8b`.
- Actual Node built-in test execution: **9/9 passed**, covering persistent IDs, duplicate rejection, idempotency, storage failure rollback and absence of network APIs.
- Claude Code provider-reported cost: **$0.00915629**. Combined Gemini + Claude reported cost: **$0.00961529**.
- Local receipt: `/opt/owl-isolated/staging/owl-pocket-real-e2e-receipt-20261106.json` (owner-only, synthetic, original output remains private).

## What this does and does not establish

This establishes that a *previously Claude-authored project artifact* can be transported by OWL into an actual different LLM request, preserved in its real reply, passed into a fresh coding agent and converted into test-passing files with verifiable provenance. It does **not** establish that the same Claude user account, native conversation UUID, hidden reasoning, previous tool executions, API credentials, skills execution, automations, deployments or connected service authorizations migrated.

The original source Claude session was **not resumed**. The coding agent started fresh and read supplied files. The real Gemini and Claude provider reports are not cryptographically vendor-signed; hashes establish integrity of saved local evidence. No corporate Design Bro data was exported, and production Asya was not changed.

## Next product gates

1. Package this chain as an explicit user-facing source/target selection and acceptance operation, with capability/loss preview, permissions and portable signed receipts.
2. Test independent source adapters (Codex, Gemini CLI, OpenCode and Hermes native sessions), not just one reviewed source JSON.
3. Migrate static skills/automation descriptors with clear consent, then test authenticated recipient integration and **idempotent** external side effects separately. Never replay credentials or jobs implicitly.
4. Add independent security/recovery tests, supported platform matrix and release gating. Universal native agent portability remains a longer objective.
