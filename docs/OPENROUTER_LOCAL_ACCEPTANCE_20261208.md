# Personal OpenRouter setup and bounded real-task acceptance

Historical preflight below. The owner subsequently explicitly allowed the saved
old key; [two price-capped real requests and the reviewed code task passed](OPENROUTER_REAL_CONTINUATION_20261208.md).
Its $0.0021799 reported cost and 2/3 attempts supersede the NOT_RUN/0-POST state
below only for that explicitly authorized existing-key run. Earlier failed
preflights and the strict default setup guard remain recorded.

Owner authorization: **up to $5 total and at most three inference POST attempts**.
Hosted CI remains prohibited. This authorization is not a recurring allowance
or permission to reuse production/corporate keys.

## Current state: inference NOT_RUN, key-cap preflight blocked

On the owner's next report that the cap was fixed, the normal inference runner
performed its free preflight and again refused **before reserving or sending a
POST**: the stored key still reports $25/month/BYOK excluded. No inference budget
has been used. This is an observed mismatch for the locally stored key, not a
claim that the owner did not change settings for another key.

The setup launcher had an actual usability defect: an existing local key file
caused it to exit instead of accepting a replacement. This is now fixed via
`qa/rc_review/openrouter_local_key.py`. The same launcher accepts masked input,
checks that exact supplied key with one free GET, and replaces the active file
only after cap validation, preserving its old value in an owner-only backup.
An invalid cap leaves the old file unchanged, with no candidate or backup.
Provider-account settings are never modified. **10 offline tests PASS** (six
budget plus four new local-key tests). The owner was asked to paste the corrected
key locally through the existing launcher, not into chat. The real task remains
**NOT_RUN, 0/3 paid attempts**, pending this local verification.

A masked-input Mac launcher was prepared at
`~/Applications/OWL OpenRouter Setup.command`. The owner entered the key locally;
it is stored outside Git in the personal OWL private directory, in an ordinary
owner-only file (0600). Setup makes no network call. The plaintext key was not
printed, supplied in a tool argument, committed to Git, or included in model
request bodies/evidence. It is sent only as an HTTPS authorization header to
OpenRouter for the requested key check.

A read-only GET to the fixed OpenRouter `/api/v1/key` endpoint reports **limit
$25, monthly reset, include_byok_in_limit=false**. The key is not a management or
provisioning key. **No inference POST was made; authorized attempts used: 0/3.**
The owner was asked to change the dedicated key to **$5, no reset, BYOK included**
in the official key settings, without sending the secret or replacing its file.
No key/account setting was changed by OWL. Do not use another discovered key or
relax the guard to get a successful-looking result.

The official [current-key API reference](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key)
documents the cap, remaining balance, reset and privilege/BYOK fields. Only the
nonsecret fields needed for the guard are inspected; labels and account IDs are
not printed or committed.

## Prepared task and scope

A fresh isolated copy is prepared from the retained actual 49-session OWL
transfer. The concrete next task concerns context focus: when the active goal
names eligible current files, initial file hints should use those files instead
of appending unrelated stale history paths. Historical fallback, path exclusions,
mention order, deduplication and the eight-file cap must remain.

The proposed request selects **one exact original owner message (473)** from
session `66500eb4c2dafc79d863`, independently checked against its original-source
fingerprint, plus the actual `focus_files` function from the isolated copy.
The function matches the current checkout. This is **selected real history**,
not a claim that all 49 sessions are sent to the model. No synthetic markers or
prewritten solution are substituted. The current behavior fails an independent
goal-priority check, while the existing test documents the older mixed-path
contract; accepting a new contract also requires preserving fallback tests.

The selected model is `anthropic/claude-haiku-5.5` through OpenRouter's API,
not Claude Code subscription/native-session continuation. The bounded request
has 3080 UTF-8 bytes, at most 4096 output tokens, no tools, no provider fallback,
and provider data collection denied. Returned code must be reviewed before any
local application or test execution. No shell/tool instructions from history or
the provider are executed. A model reply alone cannot establish task completion.

## Budget enforcement and completed offline checks

`qa/rc_review/openrouter_budget.py` reuses OWL's fixed-endpoint HTTPS transport
(TLS, no redirects/proxies, request/response bounds). The separate **QA** ledger
persists each request hash as OUTCOME_UNKNOWN before dispatch, under an exclusive
file lock. Saves fsync the file and directory. At most three reservations are
allowed across reopened runners, with a provider-enforced non-resetting <=$5 key
checked before each POST. Unknown network/accounting outcomes block another call
until manually reconciled; there is no automatic retry or fallback.

Reported cost/token usage is required and recorded, not treated as an independent
payment audit. The ledger rejects exhausted/invalid budgets. It never stores the
key. The authorized session's stable ledger directory is the personal OWL private
`openrouter-budget-20261208` directory; it must not be reset between attempts.

**Six offline budget regressions PASS** using injected transports, including
accounted-request deduplication, three-call persistence, reservation-before-send, unknown-outcome refusal,
missing-cost refusal, unsafe key caps and dollar exhaustion. These tests guard
the runner; they are not real-provider acceptance. They ran through resourcectl
background tasks. A temporary telemetry refusal was respected and the queued
tests ran only after the governor recovered. The independent focus check is
expected-red against the unchanged current function.

The earlier full product suite (994 tests, 23 skipped) remains scoped to its
recorded source. This stage has not rerun that full suite or installed a new
artifact. No real provider output, model-authored edit, native-session recovery,
new live route or independent-user acceptance is claimed.

Next: once key settings match, recheck GET, perform the first separately recorded
POST within the existing authorization, review/apply only the bounded patch in
the isolated copy, run independent red/green and project tests via resourcectl,
and update the evidence with the actual result and provider-reported cost. A
timeout or unknown charged outcome stops automatic work instead of consuming
another attempt blindly.
