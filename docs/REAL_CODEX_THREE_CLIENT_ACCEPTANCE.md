# Real Codex task → Gemini CLI, OpenCode and Hermes CLI (2026-11-16)

All three recipients completed the same real OWL development task through a clean
installed **Migrate and continue** terminal wizard. The source was the preserved
genuine Codex session and isolated OWL copy from the [Codex/Claude acceptance](REAL_OWL_CROSS_AGENT_ACCEPTANCE.md),
not fabricated JSONL or a synthetic ticket function. Its hashes still matched, so
no additional Codex invocation was needed.

| Recipient | Native model | Source tests | Independent history criteria | Verified recipient copies |
| --- | --- | --- | --- | --- |
| Gemini CLI 0.67.0 | personal `gemini-3.8-flash` | 2 passed | 3 passed | 3 |
| OpenCode 1.19.5 | `opencode/beam-free`, isolated without provider credentials | 2 passed | 3 passed | 3 |
| Genuine Hermes CLI | personal Gemini 3.8 Flash through its custom provider | 2 passed | 3 passed | 3 |

## Real task and workflow

Codex had inspected the real `inspect_pending` bug and written two failing
regressions on an isolated copy of OWL revision `54b907237518d1a2406a5018f7fc915edf0c5656`.
The source snapshot intentionally remains unfinished. The agreed error format and
privacy requirements existed only in its native conversation, absent from all
copied source files/tests and the new goal.

Each new attempt used a separate `install.sh`/venv installation and actual installed
`owl` driven over a PTY. Menu 6 selected the one-project source library and all
three recipients (3,4,5), one passphrase pair, the intended continuation client and
local edits, with no new files approved. The current goal asked it to finish the
agreed integrity task and change only `workledger/native_continuation.py`.

Each successful native CLI returned normally, changed exactly that file and added
no files. Independently run Codex regressions passed. Three additional cases checked
mixed/changed/added counts, exact historical error text, omission of private paths
and preservation of the user's unfinished edits. The installed package reverified
the encrypted backup, all three recipient copies, one imported genuine source
session (five visible messages) and the continuation workspace after implementation.
Original source copy, its copied native history and the new original Codex session
retained their hashes. Passwords were not echoed.

## Problems uncovered and fixed

1. **Long-line history loss at the native read boundary.** Canonical context was
   5,569 bytes on one line. Source instructions occupied its prefix; actual task
   agreements followed later. Gemini reported shortened lines, and OpenCode's read
   omitted the agreed error format. Correct archives alone did not make that text
   available to a model. The new protected `OWL_HANDOFF_HISTORY.md` losslessly splits
   messages into bounded JSON string fragments, leaving canonical JSON unchanged.
   Verification derives the view from the immutable import before calls. All three
   successes consumed it. See [readable history contract](READABLE_HANDOFF_HISTORY.md).
2. **Ambiguous mode and excessive context exploration.** The launch prompt now names
   the approved mode, distinguishes historical requirements from old stop requests,
   preserves exact agreements and names available file tools. It avoids duplicate
   history reads and optional-file guesses. An automatic initial file focus derives
   from the current goal/latest source user requests and verified inventory; no
   manual file selection or broader permissions are introduced. Gemini's final
   success used the implementation and source regression file as its initial scope.
3. **Bounded budgets too small for real source trees.** Gemini exhausted 8/12 turns;
   one readable-history attempt implemented the correct fix but stopped before its
   final answer, so it remained a partial CLI failure. A 16-turn ceiling plus focused
   context completed a fresh attempt. Hermes now permits 12 turns. Process timeouts
   remain 150 seconds overall / Hermes CLI 140 seconds.
4. **Detailed event logs exceeded the answer-oriented cap.** OpenCode emitted about
   486 KB, including a large denied directory-read rule explanation. The old 256 KiB
   cap prevented a receipt and the wizard returned to its menu. Protocol logs now
   have a 4 MiB ceiling; final answers retain their separate 256 KiB ceiling. No
   terminal/search/directory grant was added to bypass a denial.

Earlier attempts were retained, including plan-only Hermes responses, the OpenCode
patch that passed generic regressions but missed the historical error format, and
Gemini's turn-limited partial edit. A nonempty native response is not task completion;
none of these were counted as successful acceptance. Retries used explicitly named
fresh migrations and never removed evidence or replayed an existing run.

## Reproduce

The existing genuine Codex source can be reused only if its state describes the
same task and source/native hashes still match. Alternatively, generate a new real
Codex source on the pinned pre-fix OWL revision:

```sh
python3 tests/qa_real_owl_handoff.py --live --direction codex-gemini --phase source
# Reuse the printed source root for the three independent handoffs:
python3 tests/qa_real_owl_handoff.py --live --direction codex-gemini \
  --phase handoff --evidence-root /private/source-root --attempt gemini
python3 tests/qa_real_owl_handoff.py --live --direction codex-opencode \
  --phase handoff --evidence-root /private/source-root --attempt opencode
python3 tests/qa_real_owl_handoff.py --live --direction codex-hermes \
  --phase handoff --evidence-root /private/source-root --attempt hermes
```

`--gemini-auth-home` selects the personal native key loader's credential home;
`--hermes-runtime` selects installed runtime code. Secrets are passed only through
child memory, not copied into profiles or archives. Hermes has a separate generated
HERMES_HOME and exact file-dispatch policy. Neither Asya nor corporate sources were
selected. OpenCode uses a clean HOME/XDG and pure mode. No native source session ID,
tool execution/state, hidden reasoning, auth or automation is restored.

Validation: the complete final local suite passed **745 tests (22 skipped)**.
Twelve added offline regressions cover readable history, tamper rejection, focus,
budgets, evidence/answer bounds and exact routing/source compatibility. Live
acceptance added nine independent historical-requirement cases across the three
successes. Actual installed hashes are recorded per attempt: OpenCode/Hermes passed
before the Gemini-only focus/ceiling adjustment, and all integrated code passed the
final local suite. `git diff --check` passed.

[Local unsigned evidence and hashes](../tests/evidence/real-codex-three-clients-20261116.json)
record the successful runs and failures. Eleven recipient native task invocations
occurred (five Gemini, three OpenCode, three Hermes); each may make multiple model
requests. No source invocation was repeated, and dollar costs were unavailable.
This is real-client acceptance on a preserved real OWL task, not an independent
external-user trial or a claim of lossless/native session restoration. Only supported
static files and visible history transfer; fresh continuation folders get the new
readable view, while older/plain bulk folders retain their existing JSON references.
