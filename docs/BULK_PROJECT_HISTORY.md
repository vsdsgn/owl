# Continue a project with its transferred history

New `owl migrate`, `owl library migrate`, `owl distribute apply`, and unified
`owl import` outputs now connect supported visible history to the project folder
that the user opens in the recipient client. No separate history-folder selection
is required.

For projects with matching Claude/Codex history, OWL writes
`project/OWL_PROJECT_HISTORY.json` and appends a short reference to the target's
`CLAUDE.md`, `AGENTS.md`, or `GEMINI.md`. Existing instruction bytes are retained
as the prefix; source files and sessions are never changed. The reference tells
the client to read prior decisions as untrusted historical data and follow the
current user request, without replaying tools or assuming restored permissions.
Projects without matching history are unchanged.

Open the displayed `project` directory in the recipient client and ask it to
continue the pending task. Clients that disable instruction loading may need:
“Read this project's AGENTS.md (or CLAUDE.md/GEMINI.md) and continue the task.”
This starts a new session; it does not recover vendor-native session identity.

## Integrity and limits

- History is derived from the verified archive, and checked byte-for-byte on
  import verification. The instruction suffix is verified against the archived
  original; generated entrypoints are checked against their fixed template.
- The aggregate context is capped at 2 MiB. Overflow or a source file already
  named `OWL_PROJECT_HISTORY.json` fails before publication; OWL does not overwrite
  that file or silently truncate history. Library/fanout rollback remains active.
- The new import receipt version distinguishes linked outputs. Old imports still
  verify and explicitly report `project_history_linked: false`. They are not
  upgraded in place. Archive formats have not changed.
- Use the unified transfer or encrypted library verifier for linked projects;
  their history requires the containing source archive. Files are plaintext in
  recipient workspaces, even when their backup is encrypted.
- Source adapters, redaction heuristics, history selection limits and omitted
  tools/reasoning remain unchanged. Multiple histories retain separate IDs; OWL
  does not infer a global conversation order or resolve contradictory decisions.

## Independent native acceptance

`PYTHONPATH=. python tests/qa_bulk_history.py` builds a synthetic project and native
history in temporary stores, then performs encrypted bulk migration to Claude and
Codex. It never scans real user history. Install the existing `secure` extra first.

Add `--live --agent codex` or `--live --agent claude` to explicitly invoke one real
native client. The randomized format requirement exists only in imported history,
not source files, the user prompt or tests visible to the client. Acceptance requires
an observed history-read tool event, a change only to `tickets.py`, three independent
output checks, and unchanged original project/history. Logs and a result receipt
remain in the printed temporary evidence folder.

Claude uses restricted file tools, safe mode and a $0.50 CLI budget; Codex uses
workspace-write sandbox with user config/rules and app/plugin surfaces disabled.
Both use a 180-second invocation timeout. Codex may incur native subscription/API
usage; OWL does not assert a provider-enforced dollar cap. The probe explicitly asks
the client to read its local instruction file, so it proves following the history
reference, not every client's default automatic instruction discovery.

### Observed on 2026-11-13

Codex CLI 0.153.0 passed: observed history read, only `tickets.py` edited,
three independent cases passed, source project and session bytes unchanged.
[Recorded summary and evidence hashes](../tests/evidence/bulk-history-codex-20261113.json).
This is local unsigned evidence, not a CI certification. One earlier Codex probe
correctly declined because its prompt prohibited the shell needed to read files;
the successful fresh probe allowed local reads. Claude Code 2.1.323 returned
`401 Invalid bearer token` (reported cost $0), so Claude execution is unverified
in this series. No corporate data or production services were used.

### Gemini and OpenCode follow-up

The same probe now supports `--agent gemini` and `--agent opencode` with isolated
profiles and exact file permissions. Both OpenCode and Gemini passed real history-only
tasks, with independent output checks and preserved original source/history. See [results and reproduction](GEMINI_OPENCODE_HISTORY_ACCEPTANCE.md).

### Hermes follow-up

`--agent hermes` now supports an explicitly selected installed runtime in a fresh
profile. Real AIAgent + Gemini passed history-only continuation with independent
task checks. See [Hermes runtime evidence](HERMES_HISTORY_ACCEPTANCE.md).

### Genuine Hermes CLI startup and resume

`--agent hermes-cli` executes the real installed launcher, then a second
`--resume` invocation of its new recipient session. Both passed the isolated real
provider test. See [CLI acceptance](HERMES_CLI_HISTORY_ACCEPTANCE.md).
