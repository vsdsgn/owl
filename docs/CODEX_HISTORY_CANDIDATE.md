# Experimental Codex history-event candidate — 2026-11-03

**Status: official Codex 0.153.0 read-only session discovery and history hydration VERIFIED on a synthetic disposable profile; actual native task continuation NOT verified.**

The previous pinned Moirai v0.1.2 Codex JSONL contains ordinary
`response_item` text records. Codex 0.153.0's legacy history builder expects
`event_msg` `user_message` and `agent_message` to hydrate the conversation.
This isolated experiment constructs a **new, distinct file** containing both
streams, in corresponding order, without touching Moirai or a Codex profile.

## Commands

```sh
# Input is an existing verified OWL native export (Codex, not Claude Code).
owl-route stage-codex-candidate ./native-codex-file ./new-candidate
owl-route verify-codex-candidate ./new-candidate
```

The output is a **private, no-overwrite directory** containing
`original-native.jsonl` (exact original bytes),
`candidate-session.jsonl` (supplemented events), `source.owlroute`
(original verified source and loss receipt), `candidate-report.json`
(non-sensitive metadata and explicit capability disclaimers) and
`READY.json` (integrity checks).

The verification:
- Rechecks source `.owlroute` and independently reimports the original and
  proposed Codex JSONL through OWL's strict reader.
- Reconstructs candidate bytes deterministically from the preserved original
  rather than trusting a modified manifest or receipt.
- Confirms all visible roles, text, sequence and goal match the original OWL
  handoff; rejects tool, reasoning, media, unexpected original events, or
  invisible content rather than synthesizing unknown semantics.
- Explicitly records `native_resume_verified=false`,
  `target_runtime_invoked=false`, `model_inference_performed=false` and
  `tool_calls_replayed=false`.

## Official Codex read-only acceptance — passed

The candidate was copied only into a fresh **disposable CODEX_HOME**, with a
private synthetic `session_index.jsonl` entry. The official Codex CLI 0.153.0
app-server was initialized with isolated HOME/CODEX_HOME and contacted over
local stdio using **only `thread/list` and `thread/read includeTurns=true`**.
Observed: `thread/list` returned the imported thread ID, `thread/read`
returned **2 turns / 3 user and assistant items**. The SHA256 of all three
texts returned by official Codex matched the original OWL target chat in
exact order. No model API calls, tool execution, `thread/resume`, `turn/start`
or state changes in real Codex accounts took place.

The test was independently automated in
`tests/test_codex_native_readonly.py` with `OWL_TEST_CODEX_READONLY=1` and the
pinned test-only Moirai build. It is skipped by default on other hosts.

**This proves native read-only discovery and text hydration, not actual agent
continuation.** Imported sessions with tools, files, hidden reasoning, multiple
branches or different Codex versions still have no corresponding proof.
The real task resume blocker remains open. Do not modify production agent
profiles or claim universal native compatibility.

The proposed event payloads are specific to the inspected pinned Codex
0.153.0 history builder; another version may change the format. SHA256
integrity is not digital signature or authentication. Plaintext JSONL and
portable archive may contain secrets; encrypt before transmission.

Acceptance tests are in `tests/test_codex_history_candidate.py`: byte-for-byte
original retention, user/assistant event pairing, fail-closed format checks,
data tampering with recomputed hashes, false claims, no-overwrite and CLI.
The installed wheel's optional pinned Moirai test generates and independently
verifies the candidate.

## Update 2026-11-04 — official Codex offline thread/resume PASSED

The same deterministic synthetic candidate now also passes actual JSON-RPC
`thread/resume` inside a disposable **bubblewrap network-disabled** Codex
0.153.0 profile. The thread ID matches; `thread/resume` returns 2 turns / 3
hashed user/assistant messages, and the subsequent `thread/read` returns the
same 2 turns / 3 hashes. No model generation (`turn/start`) or tool execution
was requested. See [CODEX_RESUME_ONLY.md](CODEX_RESUME_ONLY.md) and the opt-in
`tests/test_codex_resume_only.py`. This does not yet satisfy the full
new-task-continuation and return-to-OWL release gate.
