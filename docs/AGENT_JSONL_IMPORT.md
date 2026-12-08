# Local agent JSONL -> OWL v2 (conservative alpha)

**These importers require an explicit local source file path.** They do not
discover files from a home directory, access cloud accounts, connect to the
internet, call providers, replay tools, or modify running agents or Asya.

## CLI

```sh
owl-agent import-jsonl codex /path/to/approved-codex-session.jsonl "Continue task" ./codex-owl-output
owl-agent import-jsonl claude-code /path/to/approved-claude-session.jsonl "Continue task" ./claude-owl-output

owl-handoff inspect ./codex-owl-output/context.owlpack
owl-compat ./codex-owl-output/context.owlpack
owl-interop project anthropic ./codex-owl-output/context.owlpack fixture-model ./anthropic-request.json
```

Use a **new directory** for every import. The command outputs an independently
validated, private `context.owlpack`, metadata-only `loss-report.json`, and
last-write `READY.json` with SHA256 digests. Existing directories and symlinks
are never overwritten. Archives contain source conversation text; protect them.

| Agent | Selected supported records | Rejected |
|---|---|---|
| Codex local JSONL | `session_meta`, user/assistant plain-text `response_item` messages and `event_msg` user/agent messages. Duplicated streams must agree | function calls/results, reasoning, compaction, non-final phases, tool-directed messages, unknown events |
| Claude Code local JSONL | User/assistant plain text, a single text block, and previously seen parent UUID references | tool use/results, thinking, sidechains, compacted summaries, non-message content, unresolved, forked or disconnected branches, hidden or structured messages |

Every unsupported content shape **fails closed** rather than silently
flattening it. Known non-conversational metadata (usage, session details,
progress, supported system events) is counted in `loss-report.json` without
printing private messages. All results are labelled **lossy source-session
projections**. Agent tool state, workspace state, attachments, chain of thought,
session routing, memory, and filesystem effects are not recreated.

This is a limited compatibility subset of evolving local JSONL shapes, tested
with **synthetic** records. A current real Codex/Claude Code session may
contain additional records and fail completely; full native agent-session
portability must not be claimed. Provider API message wire adapters are a
separate module (`docs/WIRE_INTEROP.md`).

The offline importer has an explicit 128 MiB input budget, 100k line limit,
and 2 MiB maximum per record, plus the OWL v2 context limits. Never upload
raw personal or corporate sessions to CI or public issues. Corporate export
restrictions are not bypassed. Imported tool events must never run by default.
