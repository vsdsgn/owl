# Codex native runtime history diagnostic (2026-11-03)

## Root cause confirmed from version-pinned source

Codex CLI installed: **0.153.0**. Official source `openai/codex`, tag
`rust-v0.153.0`, commit
`41e22fee981a63b3698df7ed36bad393cda24715`, inspected in a
read-only sparse clone at
`/opt/owl-isolated/staging/codex-parser-investigation-20261103/source`.

The legacy `thread/read includeTurns=true` view calls
`build_legacy_api_turns_from_rollout_items`. That path passes events to
`ThreadHistoryBuilder.handle_rollout_item`. The builder hydrates visible
conversation from **`event_msg`** with `user_message` and `agent_message`
payloads. A generic `response_item` containing user/assistant text does
not, by itself, become a visible history item: the builder's
`handle_response_item` handles only special hook prompts.

Grounding:
- `codex-rs/app-server/src/request_processors/thread_processor.rs`:
  `load_persisted_thread_for_read`, `thread_read_response_inner`.
- `codex-rs/app-server/src/request_processors.rs`:
  `build_legacy_api_turns_from_rollout_items`.
- `codex-rs/app-server-protocol/src/protocol/thread_history.rs`:
  `ThreadHistoryBuilder.handle_rollout_item`,
  `handle_response_item`, `handle_user_message`, `handle_agent_message`.

The pinned Moirai v0.1.2 file exporter generates three
`response_item` messages but **zero** matching `event_msg` visible
history events in our 3-message synthetic fixture. Earlier independent
official read-only Codex app-server results were consistent:
`thread/read` recognized the UUID; `includeTurns=true` returned
**zero turns**, and `thread/list` found **zero threads**. The session list
failure may have additional indexing/state-store causes, so it is **not**
claimed to be completely explained by missing history events.

## Read-only OWL CLI diagnostic

```sh
owl-route diagnose-native ./verified-codex-native-directory
```

Requires a previously verified OWL native export directory; does not mutate
or rewrite it. First verifies original `.owlroute`, independent OWL reimport,
source evidence and checksums. Then counts role-bearing `response_item`
versus persisted history `event_msg` records. It reports no conversation
content, only counts, role-sequence equality and limitations.

Observed fixture result:

```text
verified_portable_messages: 3
response_item_messages: 3
event_msg_visible_messages: 0
required_history_event_stream_present: false
readiness: blocked_missing_history_events
native_resume_verified: false
```

An output of `requires_official_runtime_confirmation` would mean only that
the required static event pattern is present. It is **never** proof of
Codex acceptance or real task continuation. The separate Claude Code
diagnostic remains `not_verified`; its runtime history format has not
been audited with the same method.

## Experimental event-stream candidate

`owl-route stage-codex-candidate` and `verify-codex-candidate` now create
and inspect an **independent** file derived from the verified Moirai text
JSONL, inserting corresponding `user_message`/`agent_message` events while
preserving the exact original JSONL and source bundle. A static 3/3 event
count is not proof of actual Codex acceptance, listing or task resume.
See [CODEX_HISTORY_CANDIDATE.md](CODEX_HISTORY_CANDIDATE.md).

## Next acceptance gates

1. Review upstream Moirai codec and target Codex 0.153.0 rollout format
   compatibility; do not bypass earlier blocked third-party adapter edits.
2. Establish safe source provenance and exact portable message -> official
   history correspondence, including no hidden tool/reasoning replay.
3. Independently prove `thread/read` hydrates every expected user and
   assistant message and `thread/list` discovers the session.
4. Only then conduct a separately authorized **disposable** real-agent
   continuation with independent OWL reexport, explicit cost/tool boundaries,
   and loss reporting. Real account stores and production Asya out of scope.

The source-level analysis and tests have **not** executed a model call or
shown native runtime resume success.
