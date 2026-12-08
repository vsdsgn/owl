# Real OWL development through Codex ↔ Claude wizard handoff

Both directions passed on isolated copies of OWL revision
`54b907237518d1a2406a5018f7fc915edf0c5656` (2026-11-15). These were real fixes in
OWL, with regression tests written by a real source client, genuine native source
history, a clean installed terminal wizard and implementation by the other client.
No synthetic ticket function or fabricated JSONL was used.

| Source → recipient | Real pending development task | Source tests after continuation | Independent checks |
| --- | --- | --- | --- |
| Codex → Claude Code | Reject modified prepared workspaces before any model call, preserving user edits and reporting private counts | 2 passed (failed before transfer) | 3 count/privacy/preservation cases |
| Claude Code → Codex | Reject an entire mixed-invalid numeric selection instead of silently choosing valid pieces | 14 passed (failed before transfer) | 10 rejection/hint/privacy cases |

## What happened

Each direction started with a separate `git archive` copy of the real repository,
outside the developer checkout. The source agent inspected existing implementation
and nearby tests and added only a new regression test file. It left the implementation
unfinished, as requested. Independently run tests confirmed a behavioral failure
before transfer, rather than a missing dependency or import failure.

The source CLI persisted a new native session for this copied project's exact cwd.
Only that newly created session was copied byte for byte into an isolated discovery
store, with matching SHA-256. Codex used its emitted thread UUID plus bounded date
directories; Claude used an explicit new UUID and its exact cwd-derived directory.
Existing native histories and credential files were not read, copied or removed.
The native clients used their personal auth stores themselves; their new source
session records remain available.

A separate `install.sh` installation per attempt drove the installed `owl` over a
PTY: **6. Migrate and continue**, one project library, both Codex/Claude recipients,
one passphrase pair, the opposite client and a short request to finish the agreed
task. No individual file/chat selection was needed. The automatic project-scoped
import contained one genuine source session per direction (5 visible messages
from Codex, 2 from Claude). The source tree, original new native session and its
isolated copy retained their hashes after continuation.

The receiving agent changed exactly the intended implementation file and added no
files. Independently executed source regression tests passed. Installed OWL then
reverified the encrypted backup, both recipient contexts and the prepared workspace.
Each migration preserved the source's regression test file. The small resulting
patches and their source-written tests were reviewed and integrated into this PR.

To establish use of historical context, each real source conversation contained a
specific UX decision not written into the source tree or receiving goal. Pending
workspace errors must report changed/added counts without filenames; rejected
selections must show the agreed exact hint without echoing input. Separate checks,
outside the transferred project, verified the exact decisions after continuation.
The harness checks that these agreements are absent from all original source files
and the new goal; they were present in the unmodified native source history.

## Problems fixed

- `inspect_pending` previously verified the immutable import but accepted a modified
  working copy. It now fails before invocation when existing files changed or new
  files appeared. The error reports counts, not paths, and preserves all edits.
- `_choose` previously accepted `1,999`, `1,0` or empty comma tokens by discarding
  invalid pieces. Every token must now be valid; otherwise the entire selection is
  rejected. Whitespace, valid defaults, duplicate rejection and cancellation retain
  coverage.
- Claude exhausted the previous five-turn limit while reading the real project
  context, before editing. Its receipt and unchanged workspace were preserved. The
  bounded limit is now 12 turns, with the same 150-second overall timeout and file
  restrictions. A new migration from the same unchanged source session succeeded;
  the failed call was never replayed or its evidence removed.

## Reproduce

Use a Python with OWL's secure dependencies and personally authenticated native
clients. Each source/handoff phase requires `--live` and can incur native usage.
The pinned revision deliberately predates these fixes and the QA harness, so the
source regressions fail and the history-only criteria cannot leak from the harness
into the copied source tree.

```sh
python3 tests/qa_real_owl_handoff.py --live --direction codex-claude --phase source
# Use the private root printed by that command:
python3 tests/qa_real_owl_handoff.py --live --direction codex-claude \
  --phase handoff --evidence-root /private/source-root

python3 tests/qa_real_owl_handoff.py --live --direction claude-codex --phase source
python3 tests/qa_real_owl_handoff.py --live --direction claude-codex \
  --phase handoff --evidence-root /private/other-source-root

# Local independent recheck only; no model or auth invocation:
python3 tests/qa_real_owl_handoff.py --direction claude-codex \
  --phase check --evidence-root /private/other-source-root
```

Existing attempts are not overwritten. If a failed attempt justifies another paid
invocation, explicitly provide a fresh `--attempt NAME` with `--phase handoff`.
Source generation and recipient execution are separate so fixing a local verifier
does not rerun an agent. Credentials are never copied: Codex uses its personal
CODEX_HOME with user config/rules and external features disabled; Claude uses the
personal OAuth child environment, restricted/safe/strict-MCP file tools. Source
sessions deliberately persist for export; recipient invocations retain ephemeral /
no-session-persistence settings. No corporate sources or Asya state were selected.

[Local unsigned evidence and artifact hashes](../tests/evidence/real-owl-cross-agent-20261115.json)
include the failed five-turn attempt. Five native task invocations occurred: two
source tasks, two successful recipients and that one bounded failure. Each may
contain multiple model requests; dollar costs were unavailable. Only supported
project files and visible history are transferred; hidden files, original native
session identity, tool execution/state, secrets and automations are not restored.
This is real installed-client development acceptance on a local OWL copy, not an
independent external-user trial or universal session restoration.

Validation: all 733 local tests passed (22 skipped). This includes the 16 new
source-client regression tests and five QA/independent-decision tests; the external
live acceptance additionally checked 13 history-only decision cases. Loopback HTTP
fixtures ran with permission. `git diff --check` passed. The evidence records actual
installed module hashes per attempt; the integrated product also includes the
reviewed recipient patches and was checked by the complete local suite.
