# Real Claude continuation attempt and an independently completed index fix

## Real-client result: editing acceptance FAILED

After the successful read-only lookup, the owner authorized **one additional
personal-subscription Claude invocation with workspace edits**. A new isolated
workspace was prepared from the retained transfer of all 49 real OWL Codex
sessions. The existing preparation, native stores, daily installation and practice
copy were not used as edit destinations.

Task selection followed the owner's actual Message **473** in portable session
`66500eb4c2dafc79d863`: continue the full-history transfer work. The scoped
remaining defect was independently reproduced: invalid SQLite bytes in a
temporary Codex index raise `sqlite3.DatabaseError: file is not a database`,
which the wizard's ValueError/OSError/RuntimeError handler does not catch.
No real native index was corrupted for this test.

Claude Code **2.1.323**, model **claude-opus-5-5**, used the owner-confirmed
`claude.ai` / `firstParty` / `team` route, native `apiKeySource: none`.
Only Read/Glob/Grep/Edit/Write were exposed, in restricted safe mode with
acceptEdits, permission prompts denied, strict MCP configuration, no Chrome,
skills or session persistence. The environment excluded API keys, provider
overrides and live-test opt-ins. Native shell/test tools were unavailable;
the task explicitly requested added tests and independent offline execution.

**The invocation failed with `error_max_turns` (exit 1), before any edit.**
Configured limit: 12; native result reports 13 turns. It spent about 75 seconds
reading/searching history and source. Native evidence contains a successful
read of the exact original Message 473, absent from the prompt, independently
matched against canonical context and the retained source fingerprint. It also
contains one search of the client's own cached tool output. No Edit/Write tool
was invoked and the entire workspace file map is unchanged at process exit.
The original native journal prefix remains unchanged. No retry was performed.

This is evidence of **history retrieval followed by unsuccessful task execution**.
It does not pass write continuation, test completion by Claude, native-session
restoration, a new installed wizard, human usability or another live route.
The earlier read-only PASS remains valid in its own scope. The next real-client
editing trial needs fresh owner authorization; this invocation is consumed.
Navigation/read budgeting remains an observed continuation limitation.

## Product fix completed by the supervising agent

After preserving the failed native output and unchanged-workspace fingerprints,
the supervising Codex agent implemented the fix in that isolated copy and ported
only the reviewed source/test changes into the existing PR branch. **These edits
and test results are not attributed to Claude.**

`project_files` converts SQLite connection/query errors to an actionable,
sanitized ValueError that the wizard already handles. It neither repairs the
database nor selects another store. SQL/private error details are suppressed.
The read-only immutable connection is explicitly closed even on failure.
Existing table/schema, path, selected-project, authorizer, bounds and duplicate
checks remain, including specific refusals for unsupported schemas and views.

Four new offline tests cover corrupt bytes without mutation/sidecars, connection
and query errors without leaking private detail, connection cleanup, preserved
schema refusal, and returning to the wizard without a password, archive or other
store scan. The red check against the original source has four error cases
(corruption, connection, query, wizard); the schema guard already passes.
The isolated fixed copy passes **14 large-history tests**; the current checkout
passes **15**, retaining the later small/legacy prompt regression. The genuine
49-session preparation regression remains enabled. **11 release gates PASS**.
The final current-checkout offline suite passes **989 tests, 23 skipped** on
macOS arm64 / CPython 3.11.16, with only ordinary OS environment variables and
temporary loopback test servers. API credentials and live-test opt-ins are not
forwarded. No further model invocation was involved.

Private native traces, prompts and before/after maps stay outside Git. Public
[sanitized evidence](../tests/evidence/claude-edit-attempt-20261130.json) separates
the failed native attempt from the agent-authored repair. No paid API, hosted CI,
account/access change, corporate/Asya/Paperclip change, merge/release/deploy or
new installed artifact is claimed.
