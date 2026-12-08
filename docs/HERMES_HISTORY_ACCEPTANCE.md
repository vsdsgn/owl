# Real Hermes continuation from bulk-transferred project history

On 2026-11-13, the **installed Hermes AIAgent engine** completed a history-only
coding task in a disposable local profile with a real Gemini model. This extends
the prior scripted loopback proof; it does not exercise the Asya gateway or native
Hermes CLI startup/resume.

## Observed result

- Encrypted OWL bulk migration created verified Codex and Hermes recipient projects.
- The randomized prefix and formatting rule were available only in transferred
  `OWL_PROJECT_HISTORY.json`, not the current prompt, source code or visible tests.
- Real Hermes file tools successfully read the history and wrote `tickets.py`.
  Three earlier out-of-policy reads were denied before native dispatch; the model
  then used permitted project paths and completed normally.
- Only `tickets.py` changed; three independently executed output cases passed.
  Original source and synthetic native-history hashes stayed unchanged.
- The new isolated Hermes session was persisted in a fresh SessionDB. No original
  vendor session identity was resumed.

Runtime: Hermes-reported v0.21.3, source commit
`14efb46089250e8b9e56e59b74291cf8dce8b207`, Python 3.11.16, OpenAI SDK 2.24.0.
Model: `gemini-3.8-flash` through Google's OpenAI-compatible endpoint. Owner-approved
personal Gemini auth was reused in child memory via the existing native-key bridge.
No dollar cost was returned; it is unknown. One CLI-process invocation may contain
several internal model requests.

[Local unsigned evidence and artifact hashes](../tests/evidence/bulk-history-hermes-20261113.json).

## Reproduce

Install OWL's existing `secure` extra and supply an already installed Hermes source
checkout with its venv (the probe does not install or update Hermes):

```sh
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent hermes
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent hermes --live \
  --hermes-runtime /path/to/hermes-agent \
  --gemini-native-core /path/to/gemini-cli/bundle/core-MODULE.js
```

Alternatively select an explicitly authorized key environment variable with
`--gemini-api-key-env GEMINI_API_KEY`. No key value belongs in argv. The endpoint is
fixed to Google; the default model can be changed explicitly with `--model`.

The outer probe creates a private temporary directory, clean HOME/XDG and
HERMES_HOME, new config and session DB, and caps the process at 180 seconds (including
children). Hermes gets at most 8 iterations, 1500 output tokens per turn, a 150-second
run budget, and one application-level attempt. These are not provider-side spending
caps. Credentials/config/session state from Hermes or Asya are not opened or copied.
The installed runtime is imported as code only. No existing runtime is modified.

Only `read_file` and `write_file` schemas are exposed. A QA dispatch gate validates
each path before delegating to the **real native handler**; reads name fixture files,
write names only existing `tickets.py`, and symlinks/outside files/other tools fail
closed. Memory, context auto-injection and background review are disabled. This is
a tool-level boundary, not an OS sandbox. Policy denials are recorded separately
and cannot count as successful history reads. Acceptance also requires terminal
success, persisted session, exact file inventory/diff and independent outputs.

## Compatibility fix and scope

The existing OWL loopback scripts target an older Hermes constructor accepting
`cwd`. This installed runtime rejects it before inference. The new probe relies on
the child process working directory instead; the older pinned CI scripts remain
unchanged. No product archive or import change was needed: the existing AGENTS.md
history link worked.

Four offline regressions check path/tool restrictions, symlink/missing-file rejection,
clean profile construction and successful-read/session requirements. Existing
Gemini/OpenCode/Codex probes remain available. Full local suite: 662 tests, OK,
22 skipped. Native logs and disposable DB remain at the printed QA evidence path.

This proves task continuation in a new Hermes engine session with synthetic history
and a specific real provider. It does not prove CLI autodiscovery, arbitrary native
session restoration, full tool/MCP state migration, or deployed Asya interoperability.
