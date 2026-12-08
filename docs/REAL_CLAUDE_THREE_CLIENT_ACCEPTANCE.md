# Real Claude task → Gemini CLI, OpenCode and Hermes CLI (2026-11-16)

All three actual recipients completed the same genuine Claude Code task through
separate clean installed **Migrate and continue** terminal wizards on isolated OWL
copies. The preserved Claude source project, original native session and copied
native history still matched the recorded hashes from the
[Codex/Claude acceptance](REAL_OWL_CROSS_AGENT_ACCEPTANCE.md), so no new source
invocation was needed.

| Recipient | Source regressions after continuation | Independent history criteria | Verified recipient copies | Changed files |
| --- | --- | --- | --- | --- |
| Gemini CLI | 14 passed, unchanged | 10 passed | 3 | `workledger/quickstart.py` only |
| OpenCode | 14 passed, unchanged | 10 passed | 3 | `workledger/quickstart.py` only |
| Hermes CLI | 14 passed, unchanged | 10 passed | 3 | `workledger/quickstart.py` only |

## Real task and evidence of historical context

The source is actual OWL revision `54b907237518d1a2406a5018f7fc915edf0c5656` with
fourteen regressions written by a real Claude session, intentionally leaving the
implementation unfinished. `_choose` used to silently accept valid pieces from
mixed-invalid numeric input such as `1,999`. Rejection/re-prompt/cancellation tests
genuinely failed before each transfer. The exact error hint/privacy agreement was
only in the two-message native visible conversation, absent from every source file
and the receiving goal.

Each receiver implemented the fix and preserved the regression file byte for byte.
Ten independently executed cases per receiver checked single/multiple selection,
invalid/out-of-range/empty tokens, the exact historical hint on its own line and
absence of echoed invalid input. All thirty passed. The working implementation
already exists on the base branch; these receiver variants were not integrated as
duplicate rewrites.

Each attempt used `install.sh`/venv, the installed `owl` driven by a PTY, menu 6,
one-project source library, recipients 3,4,5, one passphrase pair, its intended
client, model/edit consent and no new-file grants. Installed OWL reverified all
three recipient contexts, encrypted backup, one native source history and changed
working copy. No new files or original source/history changes occurred; passwords
were hidden. Independent checks, not native success receipts alone, established
task completion.

## Problems found and fixed

**Gemini initially spent its time browsing.** It made fifteen source/history reads,
including unrelated caller/test-suite exploration, then timed out without editing.
The original attempt, receipt, encrypted backup and recipient contexts were
retained and reverified, not counted as success. The file-client write prompt now
reserves the bounded call budget for the edit and final answer, suggests at most
four source/test reads for a small function fix, reuses already-read ranges and
limits extra exploration to a concrete blocking question. A named fresh Gemini
attempt passed with no increase to its turn, time or permission limits. This is
guidance, not a hard guarantee of task completion.

**Hermes lacked its native small-edit primitive.** OWL exposed `read_file` and
whole-file `write_file`, hiding native `patch`. Its first attempt paged through
tests and timed out without editing. Added a unique literal single-file `patch`
behind the existing write-path allowlist; the prompt explains that the unread
remainder remains intact. The model can edit a local function without generating a
replacement for the entire large file. A new Hermes attempt used one such patch,
changed only `quickstart.py`, completed normally and passed all checks.

The patch gate rejects native multi-file/V4A payloads, `replace_all`, unknown
parameters, empty match strings and replacements over 100,000 characters before
native dispatch. Only `path`, `old_string`, `new_string` are advertised. Read-only,
metadata, outside-root and unapproved paths retain the same denials as existing
file writes. No command/search/browser tool or broader file access was granted.
The native patch handler retains unique-match validation. Existing process limits
remain 150 seconds overall and Hermes CLI's 140-second run budget / 12 turns.

OpenCode passed its first attempt using its existing free-model pure profile.
Gemini/Hermes used personal Gemini auth with isolated runtime profiles. Neither
corporate data nor Asya was selected. There were **five receiving task invocations**
(two Gemini, one OpenCode, two Hermes), each potentially making multiple provider
requests; dollar costs were unavailable. The Claude source was never reinvoked.

## Reproduce and validation

```sh
# Generate a real Claude source only if a preserved matching source is unavailable:
python3 tests/qa_real_owl_handoff.py --live --direction claude-codex --phase source

python3 tests/qa_real_owl_handoff.py --live --direction claude-gemini \
  --phase handoff --evidence-root /private/claude-source-root --attempt gemini
python3 tests/qa_real_owl_handoff.py --live --direction claude-opencode \
  --phase handoff --evidence-root /private/claude-source-root --attempt opencode
python3 tests/qa_real_owl_handoff.py --live --direction claude-hermes \
  --phase handoff --evidence-root /private/claude-source-root --attempt hermes
```

Each named attempt must be fresh. Source compatibility checks distinguish the
Claude selection task from the Codex pending-workspace task. `--live` remains
mandatory before install/model work; local `--phase check` runs independent tests
without a model. Personal auth/runtime overrides are documented in the shared
runbook. Failed evidence is never removed or automatically retried.

Final full local suite: **776 tests OK (22 skipped)**. Seven new regressions cover
Claude source compatibility/consent, write-only budget guidance and Hermes patch
schema/path/read-only/payload boundaries. `git diff --check` passed. Gemini/OpenCode
succeeded before the later Hermes-only patch addition; recorded installed module
hashes distinguish these runs, and their effective prompts match the final code.
Hermes ran with the final patch handler. Final offline verification of the retained
artifacts made no model calls.

[Unsigned results and hashes](../tests/evidence/real-claude-three-clients-20261116.json)
include both timeout attempts and three successes. Only supported static project
bytes and visible history transfer; new sessions do not recreate original native
identity, hidden reasoning, tool execution/state, credentials, MCP or automations.
These are local real-client tests, not an independent external-user trial.

This brings qualifying installed-wizard real OWL task coverage to **14 of 20**
cross-client directions. See [current stage and remaining release gates](BETA_READINESS.md);
route coverage is not overall product completion.
