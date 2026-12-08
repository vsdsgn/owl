# Real OWL continuation through OpenRouter — reviewed patch accepted

This is the earlier two-request checkpoint. The subsequent
[main CLI/wizard acceptance](OPENROUTER_MAIN_CLI_ACCEPTANCE_20261208.md) consumed
the remaining request: cumulative **3/3 POSTs, $0.0032128 provider-reported**.
The phase-specific numbers and limitations below are retained as historical evidence.

The owner explicitly authorized the already saved key after the strict dedicated
key preflight remained blocked. Authorization stayed **$5 total / three POSTs**.
No provider-account setting or key value was changed for this run.

## Outcome

**PASS for one bounded real OWL development task on an isolated transferred copy.**
Two accounted requests to `anthropic/claude-haiku-5.5` cost **$0.0021799 total,
provider-reported** ($0.001123 + $0.0010569). The third request was unused.
Both reported `is_byok=false`. No unknown POST outcome or automatic retry occurred.

The concrete task improves continuation context: initial source-file hints now
prefer eligible paths named in the active goal instead of appending stale paths
from historical conversations. When the goal names none, the latest USER paths
from each session remain the fallback. Mention order, deduplication, exclusions
and the eight-file limit remain. This directly addresses unnecessary source
exploration observed during the earlier large-history continuation attempt.

The provider received one exact original owner message (**473**, portable session
`66500eb4c2dafc79d863`), source-fingerprint checked, and the actual `focus_files`
function from the fresh isolated copy of the real 49-session transfer. That
function matched the current checkout before editing. The request supplied the
concrete next subtask; the citation itself was supplied, not independently
discovered by the model. **One selected historical message was sent, not all 49
sessions**, and no synthetic marker replaced it. The provider had no file or shell
tools. Its JSON replacement function was reviewed and then applied locally.

The first reply's tests imported a nonexistent placeholder module. The initial
review also suspected a regex-escaping error; the offline check showed the regex
was valid, so that suspicion is not recorded as a model defect. A second bounded
request corrected the test integration. Its function was applied exactly,
normalizing only the final newline. One model-test expectation incorrectly
dropped the first of two historical sessions; the supervising agent corrected it
to preserve the existing per-session fallback contract. The previous mixed-focus
test was also updated for the newly specified explicit-goal priority, while
retaining a direct assertion for historical fallback. These test corrections are
not attributed to the provider.

## Independent verification

- The new suite against the original function: **six tests, one expected failure**
  showing the stale historical file incorrectly appended to explicit goal paths.
- Same six tests after the model function: **PASS**. Independent goal-priority,
  fallback and metadata/entrypoint/path-exclusion checks: **PASS**.
- Isolated new plus existing readable-history contracts: **12 tests PASS**.
- Current checkout: **1012 tests OK, 23 skipped; 11 release gates PASS**, on macOS
  arm64 / CPython 3.11.16. All heavy checks used resourcectl background tasks;
  test environments excluded API credentials and live-test opt-ins.
- Isolated diff is limited to the function's module, the legacy contract test and
  one added regression module. Protected history/index/task files are unchanged.
  All **553 entries** of the earlier original preparation remain unchanged, as
  does the original native Codex journal prefix. The current PR receives only the
  reviewed function/test changes, not the copied older project or private history.

Private requests, replies and logs stay in the owner's private OWL directory.
Exact canonical request/reply hashes match the persistent budget ledger. Public
[sanitized evidence](../tests/evidence/openrouter-real-continuation-20261208.json)
contains scoped results, counters, costs and hashes, never the key or full dialogue.

## Existing-key budget mode

The default QA policy still requires the dedicated capped key. The owner's
explicit existing-key override uses a separate reviewed mode: single plain-text
message, request <=16 KiB, output <=4096 tokens, no tools/plugins/fallback, and
server-side `provider.max_price` (prompt $1/M, completion $2/M, request price $0).
It reserves $0.05 before each dispatch and rejects accounting above that amount.
The persistent total-$5/three-attempt/unknown-outcome/deduplication guards remain.
The strict setup policy was not silently disabled for other callers.

OpenRouter documents [maximum-price provider filtering](https://openrouter.ai/docs/guides/routing/provider-selection#max-price),
including rejection when a suitable price is unavailable. The old key's $25/month
cap is **not** claimed as a server-enforced $5 task cap. Costs here are reported
by OpenRouter, not independently audited payments. Two added offline cases test
existing-key price/text guards; **12 related budget/key tests PASS**.

This is reviewed API-response code application with real selected transferred
context, **not native Claude Code session restoration or an installed wizard
execution**. The earlier native large-history edit attempt remains FAILED_MAX_TURNS
in its own scope. No new native-client matrix direction or independent-human
acceptance is claimed. Installed dce727a, earlier bundles and educational copy are
unchanged. No hosted CI, merge/release/deploy, production, Asya/Paperclip or
corporate-data operation occurred. Source commits: **2cbc359**, **e7a3271**.
