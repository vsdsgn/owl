# Claude uses the real transferred OWL history — scoped read-only acceptance

The owner confirmed the active Team subscription is personal and authorized one
read-only check. **One real Claude Code 2.1.323 invocation completed successfully**
through `claude.ai` / `firstParty` / `team`, with native `apiKeySource: none`.
Model: `claude-opus-5-5`. It took nine native turns (~22 seconds); this was one
bounded CLI process, not a claim of one model request. No automatic retry,
API-key route, paid API or hosted CI was used.

The check ran on the already prepared real 49-session OWL workspace using the
checkout's corrected `fb65033` native prompt builder. The challenge supplied the
session ID and two topics, **without the answers or message numbers**. Claude had
only `Read`, `Glob`, `Grep`, restricted/plan/safe mode, permission prompts denied,
strict MCP isolation, no Chrome, skills or session persistence. The environment
contained only ordinary OS variables and traffic-disable settings, no API keys
or provider overrides. `--bare` was not used because it excludes subscription
OAuth. No authentication/access setting was changed.

Claude returned these exact owner answers:

| Topic | Portable session | Message | Exact quote |
| --- | --- | --- | --- |
| Guaranteed free Gemini/Hermes route | `66500eb4c2dafc79d863` | 341 | Нет — продолжай доступные проверки без модельных вызовов |
| Preferred Mac practice acceptance method | `66500eb4c2dafc79d863` | 441 | Через чат: вводи ответы за меня и объясняй результат |

Native structured evidence shows eight tool calls: index and task reads, three
searches in the transferred readable history, and three bounded history-range
reads. The relevant reads include Message 341 at lines 46792–46801 and Message
441 at lines 47236–47249. The client read the index first. It did not read source
code, README, GOAL or other documentation to answer the questions.

An independent offline checker, with **no OWL imports or client invocation**,
requires successful native completion, the read-only tool list, no API-key source,
index-first access, completed tool results containing both quoted answers and
their message headers, exact canonical citations and quotes, no answer in the
prompt, and unchanged before/after fingerprints. All checks **PASS**. Both
messages also match the retained original-source fingerprints, and rehashing
the original native journal prefix confirms it is unchanged.

All **553 files/directories** in the prepared workspace retain their original
content/mode fingerprints, with no added/deleted entries. Native authentication
may maintain its own CLI caches; this is not a claim that the native client made
zero OS writes. Private logs remain in the personal OWL private directory, outside
Git and the prepared workspace. Public evidence includes only scoped results,
the two owner quotes and log hashes, not the full history or account identifiers.

**46 current targeted tests PASS**, including three new offline checker
regressions. They reject missing tool returns
despite a correct final answer, changed files, prompt answer leakage, write tools,
wrong citations and reads without the historical answer. These fixtures guard
the checker; **the real-client result comes from the retained native trace**.
The prior full checkout run (982 tests, 23 skipped), 41 targeted tests and 11
release gates remain scoped to the unchanged product source; no new full-suite
or frozen-artifact build is implied by these three additional QA tests.

[Sanitized real-run evidence](../tests/evidence/claude-history-readonly-20261130.json).
The [earlier preflight](CLAUDE_HISTORY_READONLY_20261130.md) is retained as history;
its pending-account status is superseded by this owner-confirmed run.

This proves **retrieval and use of two facts from the selected transferred
history**. It does not prove that all 49 sessions fit in the model context, an
editing task was completed, a native Claude session was restored, or independent
human usability passed. The historical 14/20 receiving-client matrix is unchanged.
This was a separate read-only challenge on the prepared workspace, not the
original development task or a new installed-wizard run. Its original task and
pending-task metadata remain unchanged. The installed dce727a runtime, bundles,
backup and educational copy remain retained. Merge/release/deploy and hosted CI
remain unperformed.
