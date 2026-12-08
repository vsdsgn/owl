# Native agent interoperability acceptance — 2026-11-02

Status: **alpha; no native runtime resume proved**. All evidence below uses synthetic
test fixtures on the isolated personal VPS. No model API calls, real user session
stores, corporate accounts, or production Asya changes.

## Directional capability matrix

| Destination | Third-party file writer + reader | OWL reimport | Official runtime recognition | Real resume |
| --- | --- | --- | --- | --- |
| Codex CLI 0.153.0 / SessionPort 0.3.2 | 3/3 PASS | 3/3 PASS after explicit text format normalization | **FAIL** (invalid UUID) | Not attempted |
| Codex CLI 0.153.0 / unmodified pinned Moirai v0.1.2 | 3/3 PASS | 3/3 PASS | **PARTIAL:** `thread/read` recognizes UUID, but 0 turns; `thread/list` returns 0 | Not attempted |
| Codex CLI 0.153.0 / OWL experimental event candidate | 3/3 PASS | 3/3 PASS | **PASS (read-only):** `thread/list` discovers session; `thread/read` returns 2 turns and 3/3 text items, all SHA256 hashes match | Not attempted |
| Claude Code 2.1.302 / SessionPort 0.3.2 | 3/3 PASS | **3/3 PASS** after strict allowlisted metadata validation, with loss receipt | Not tested | Not attempted |
| Claude Code 2.1.302 / pinned Moirai v0.1.2 | 3/3 PASS | 3/3 PASS | Not tested | Not attempted |
| OpenCode | Not tested here | Restricted source adapter only | Not tested | Not attempted |
| Hermes | Prior local fake-LLM loopback | Restricted projection | No actual portable resume proof | Not attempted |

Source->OWL->destination success is not implied by source-side import plus
third-party exporter self-consistency. An actual target must independently
accept an imported native session before marking it supported.

## Codex negative result — confirmed by official app-server

With explicitly isolated HOME and CODEX_HOME, launched Codex app-server over
local stdio and invoked **read-only** JSON-RPC: initialize, thread/list,
thread/read. No tool calls, agent turn/start, resume, auth or inference.
Initialize worked, thread/list had **zero** matches. Thread/read returned:

    -32600 invalid thread id: invalid character:
    expected an optional prefix of urn:uuid: followed by [0-9a-fA-F-],
    found m at 6

The SessionPort 0.3.2 Codex ID is partly base36 and not a valid UUID for
Codex 0.153.0. Its own reader previously accepted the file, proving only
third-party file symmetry. An attempted adjustment to the isolated writer
was blocked by platform safety checks. Those changes were reverted; no
alternative tool/channel is used to circumvent that block.

Reproduce ONLY on the synthetic path, no external model calls:

    python3 qa/native_reuse/codex_appserver_probe.py /opt/owl-isolated/staging/native-bridge-sandbox/codex-native2-20261102/codex 01900mvzcgz75-363a-e828-b15d-be3837d7f4b3 --timeout 12

Expected at current state: nonzero exit and precise JSON-RPC failure.
Blocking issue: https://github.com/vsdsgn/open-work-ledger/issues/22

## Claude Code: writer/reader pass, OWL source importer refuses

SessionPort 0.3.2 generated synthetic Claude Code JSONL under an explicitly
isolated projects directory; its ClaudeReader rediscovered the session and
recovered all 3/3 user and assistant turns in order. Claude Code itself was
not launched; this is NOT verified native runtime recognition.

    node qa/native_reuse/claude_sessionport_probe.mjs /opt/owl-isolated/staging/native-bridge-sandbox/unpacked/package /opt/owl-isolated/staging/native-bridge-sandbox/owl-out-20261102/chat.json /opt/owl-isolated/staging/native-bridge-sandbox/NEW-CLAUDE-TEST-DIRECTORY

The independent OWL source importer initially rejected the third-party JSONL
with ValueError: unsupported Claude Code record type. Observed record types:
mode, permission-mode, ai-title, user, assistant, last-prompt. Subsequent
isolated implementation now validates only the known metadata types and exact
field sets, counts all omissions in a private loss report without echoing
conversation text or title, and refuses unknown/hidden/tool content.
**Verified 3/3** exact visible text/role/order after importing the generated
Claude Code file back into OWL. Added three regression tests in
`tests/test_claude_native_metadata.py` (including adversarial metadata cases).
The actual Claude Code 2.1.302 runtime was NOT invoked, so native resume is
still unverified. Tracking issue (partial fix):
https://github.com/vsdsgn/open-work-ledger/issues/23

## Required gates before calling a native destination supported

1. Preserve authorized original source, lineage, content and metadata with
   independently verified hashes and explicit loss inventory.
2. A version-pinned, tested exporter and importer with no implicit tool replay.
3. Actual target app-server/CLI independently recognizes synthetic native
   session under a disposable, nonproduction profile, without model inference.
4. Explicitly authorized, constrained real task resume in an isolated target,
   then reexport to OWL with independently checked content and loss report.
5. Safety CI for malformed records, roles, symlinks, corrupt data, permissions,
   native format drift, and unauthorized credential or network access.

Official **read-only Codex 0.153.0 discovery and text hydration** now pass on the separately synthesized event-stream candidate (2 turns, 3 text messages, exact SHA256 comparison). The official `thread/resume` now also succeeds inside a network-disabled disposable profile, returning 2 turns / 3 exact-hash items and the same after a new `thread/read`. That earlier check established session-object resume without inference. A newer **isolated Codex agent loopback** separately proves an actual `turn/start` with a **scripted local Responses API** and an independently verified new 5-message OWL archive; see [CODEX_AGENT_LOOPBACK.md](CODEX_AGENT_LOOPBACK.md). External LLM inference, native Claude continuation and arbitrary native agent migration remain unverified. See [CODEX_HISTORY_CANDIDATE.md](CODEX_HISTORY_CANDIDATE.md) and [CODEX_RESUME_ONLY.md](CODEX_RESUME_ONLY.md).

Pinned Moirai research/proof details: [MOIRAI_PINNED_REUSE.md](MOIRAI_PINNED_REUSE.md). Additional [official Codex 0.153.0 parser inspection](NATIVE_RUNTIME_DIAGNOSTICS.md) confirms the Moirai generated JSONL has `response_item` text but **no** persisted `event_msg` visible history events. That accounts for the prior 0 hydrated turns, but it does not by itself explain why `thread/list` also returned no entries. The staged file export is now accessible via `owl-route export-native` + `verify-native` with a pinned external binary, mandatory Linux bubblewrap isolation and independently checked source evidence; see [NATIVE_FILE_EXPORT.md](NATIVE_FILE_EXPORT.md). This alone does **not** prove complete new-task continuation in Codex or official Claude runtime acceptance. Codex read-only history and offline `thread/resume` now pass only for the separate verified synthetic event-stream candidate.

This is release blocking for advertised universal native agent continuation.
