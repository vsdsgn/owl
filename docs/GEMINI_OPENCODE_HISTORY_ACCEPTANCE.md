# Gemini / OpenCode history-only continuation acceptance — 2026-11-13

## Results

| Client | Offline encrypted bulk migration | Real history consumption + independently tested edit |
| --- | --- | --- |
| OpenCode 1.19.5 / `opencode/beam-free` | Passed | **Passed**: successful history read event, only tickets.py changed, 3 output checks passed |
| Gemini CLI 0.67.0 / `gemini-3.8-flash` | Passed | **Passed**: successful history read event, only tickets.py changed, 3 output checks passed |

Both paths use the existing product import. No product archive/adapter change was
necessary: the project history link worked when the native tool policy permitted
its intended reads. This is a new agent task using historical context, **not**
vendor-native session restoration. The prompt explicitly requests the local
instruction file; automatic instruction discovery is not claimed.

## Reproduce

Install the existing `secure` extra. From the repository:

```sh
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent opencode
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent opencode --live
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent gemini
# Set an authorized personal key privately in the environment first; never in argv.
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent gemini --live --gemini-api-key-env GEMINI_API_KEY
# Alternatively, explicitly select the trusted installed Gemini core module:
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent gemini --live \
  --gemini-native-core /path/to/gemini-cli/bundle/core-MODULE.js
```

The model and timeout can be specified with `--model` and `--timeout` (10–240
seconds, default 180). Each invocation creates a new private temporary fixture,
uses mock stores only for **source discovery**, encrypts real OWL backups, and
verifies two recipient projects. Native clients and live model responses are not
mocked. No model requirement/answer is supplied in the continuation prompt or in
visible source/tests: the randomized prefix and numeric formatting decisions exist
only in transferred history. Independent checks run after the client finishes.

OpenCode runs with clean HOME/XDG, no provider credentials, `--pure` and the free
model by default. Gemini runs with clean HOME/XDG/GEMINI_CLI_HOME, an API-key auth
profile, disabled extensions, no inherited corporate Cloud Project or user MCP
configuration. An explicitly selected environment key reaches only the child
process, never generated config, command arguments, archive or receipts. Native
stored keys need the explicit `--gemini-native-core` bridge: it loads `loadApiKey`
from the installed CLI under the original auth home, then spawns Gemini with the
isolated environment and key in memory. No credential store is copied. This loader
export is version-specific (tested with 0.67.0), not a stable public API. Tool policies
are restrictions, not OS sandboxes. Read permissions name only fixture files; edits
name only `tickets.py`; shell, network tools, MCP and other tools remain denied.

## Problems found and fixed

- Gemini 0.67.0 interprets `GEMINI_CLI_HOME` as a home root and reads
  `.gemini/settings.json` beneath it. Initial QA placed settings one level too high.
  The corrected profile reaches auth validation. A further live run showed that
  isolating HOME also hides the native stored key; the explicit native-loader
  bridge restores access without importing user configuration or copying secrets.
- The API rejected `gemini-2.5-flash` with 404 and zero reported tokens, suggesting
  `gemini-3.8-flash`. A fresh run on that model passed; it is now the QA default.
  No automatic model fallback or retry was added.
- OpenCode 1.19.5 normalizes macOS `/var` to `/private/var`. Its read/edit tools use
  paths relative to the worktree; for a non-Git fixture, the worktree is `/`.
  Exact absolute-path permissions therefore did not match. QA now uses canonical
  paths plus their exact root-relative form, without broadening file access.
  The older static OpenCode task probe receives the same edit-path correction.
- A process exit of zero, a requested/denied read, or a tool-call-only completion
  does not prove history consumption. Event validation requires a successful read
  of this project's exact history and a successful terminal result. Gemini results
  are correlated by tool ID. Changes and expected behavior are checked separately.
- Timeouts now terminate the client's process group, including wrapper children.
  Failed live probes retain a structured failure result and source-integrity status.

Tests cover environment filtering, credential non-persistence, exact permissions,
canonical paths, rejected/uncorrelated reads, incomplete/error responses, and actual
child-process termination on timeout, native-loader isolation and sanitized loader
failures. Full suite: 658 tests, OK, 22 skipped; focused QA guard suite: 9 passed. No new technologies or production integrations added.

## Evidence and outstanding work

The successful OpenCode run has a local unsigned summary and artifact hashes in
[the recorded evidence](../tests/evidence/bulk-history-opencode-20261113.json).
Earlier live probes were rejected by the mismatched file permissions; their exits
were not accepted as successes. The accepted run reported $0 across its step costs.

Gemini subsequently passed after the owner confirmed personal authorization.
[Recorded Gemini evidence](../tests/evidence/bulk-history-gemini-20261113.json)
contains native log/archive hashes, the implemented function, and native token
statistics. Four successful file reads (including the exact project history) and
one successful replacement preceded three independent passing output checks.
Native telemetry reported 28,396 total tokens, 25,857 input tokens (13,177 cached),
and 593 output tokens; these are vendor-reported fields, not a billing estimate.
No dollar cost was returned, so cost remains unknown rather than zero.

The successful probe is one native CLI invocation with multiple internal model/tool
turns; the legacy `model_invocations` field counts CLI processes, not provider HTTP
requests. Original source/history hashes remained unchanged. Initial missing-auth
and retired-model attempts are recorded as failures, not acceptance. The pre-existing
Cloud Project and unrelated home credentials were not used. No live acceptance
remains blocked on Gemini authentication for this fixture.
