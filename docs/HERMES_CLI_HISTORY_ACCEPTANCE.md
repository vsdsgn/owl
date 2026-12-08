# Real Hermes CLI startup and continuation — 2026-11-14

The installed Hermes CLI passed an isolated two-process acceptance on a project
created by encrypted OWL bulk migration. This extends the earlier AIAgent-only
proof in [HERMES_HISTORY_ACCEPTANCE.md](HERMES_HISTORY_ACCEPTANCE.md).

## What was observed

1. The genuine launcher `hermes chat --oneshot --quiet --safe-mode` created a fresh
   session and used real native file handlers to read the project's transferred
   history. The randomized formatting rule was absent from current source/tests
   and the continuation prompt. Only `tickets.py` changed; three independent output
   checks passed. Original source and source-history hashes stayed unchanged.
2. A separate invocation of the same launcher with `--resume SESSION_ID` recovered
   an unrelated random marker from the previous user request. That marker was not
   in the second prompt or project files. No file/tool call occurred during recall.
   The isolated database still contained exactly one session and its last assistant
   message contained the marker. The workspace did not change.

The resumed session is the **new recipient Hermes session**. This does not restore
an original Claude/Codex session identity. The test explicitly asks the CLI to read
AGENTS.md, so it does not prove automatic instruction discovery under safe-mode.

Runtime: Hermes v0.21.3, commit `14efb46089250e8b9e56e59b74291cf8dce8b207`;
personal Gemini `gemini-3.8-flash` via Google's OpenAI-compatible endpoint.
[Local unsigned evidence and hashes](../tests/evidence/bulk-history-hermes-cli-20261114.json).
No dollar cost was returned; it remains unknown. Two native CLI processes can each
make several internal provider requests.

## Reproduce

With OWL's `secure` extra and an existing local Hermes installation:

```sh
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent hermes-cli
PYTHONPATH=. python3 tests/qa_bulk_history.py --agent hermes-cli --live \
  --hermes-runtime /path/to/hermes-agent \
  --gemini-native-core /path/to/gemini-cli/bundle/core-MODULE.js
```

The existing `--gemini-api-key-env GEMINI_API_KEY` option is an alternative to the
native-loader bridge. Credentials remain in process memory and are not placed in
argv, generated config or OWL archives. HOME/XDG/HERMES_HOME are fresh private test
directories; no Asya configuration, state, gateway or processes are used.

## Instrumentation and problems corrected

The command executes the installed `hermes` launcher and its normal CLI main,
argument parsing, provider resolution, session creation and resume. It does not
construct AIAgent directly. A QA-only `sitecustomize` module filters advertised
file tools and checks each dispatch before delegating to the actual native handler.
It permits fixture reads and writing only existing `tickets.py`, denying other
paths, symlinks and tools. The hook records events separately from native CLI output.
This is an instrumented real CLI test with a tool-level boundary, not an unmodified
CLI/OS-sandbox certification. Import failure exits the interpreter with code 78
before the CLI can start without its guard.

The first attempt exposed a routing mismatch: current Hermes ignores
OPENAI_BASE_URL. It requires CUSTOM_BASE_URL and derives the credential name
GOOGLEAPIS_API_KEY for googleapis.com. Both are now set in child memory for the
fixed Google endpoint; initial 401/400 failures are not acceptance evidence.

After the successful task and resume checks, collecting `--version` inherited the
guard without its credential bridge and failed closed. The metadata environment is
now stripped of credentials and PYTHONPATH instrumentation. The recorded task,
resume transcript and DB were independently reverified offline to recover the
result receipt; no additional inference was made solely to collect metadata.

Regression tests cover startup failure before CLI main, native-handler delegation,
route/key mapping, metadata isolation and persisted resume recall in exactly the
same session without tools. Earlier engine/Gemini/OpenCode tests remain in place.
Other providers, interactive TUI behavior and original-vendor session restoration
remain outside this acceptance.

Validation: the full local offline run passed 665 tests (22 skipped). After the
last resume-verifier addition, all 8 focused Hermes tests passed and the retained
real CLI database/transcript passed that verifier again. `git diff --check` passed.
