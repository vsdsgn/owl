# Large-history Claude read-only check — account scope pending

Historical preflight. **Superseded later the same day:** the owner confirmed the
personal Team account and the [one real read-only check passed](CLAUDE_HISTORY_READONLY_ACCEPTANCE_20261130.md).
The original preflight results and NOT_RUN boundary below are retained for audit.

The owner authorized one real Claude Code check through their **personal
subscription**, with no project edits, paid API calls or hosted CI. No model
invocation has been made for this check. The earlier 49-session preparation
acceptance remains valid; it does not establish model use of that history.
[Sanitized preflight evidence](../tests/evidence/claude-history-readonly-preflight-20261130.json)
contains no dialogue, credentials or account identifiers.

## Verified without inference

- Installed native Claude Code is **2.1.323**. Its local help supports restricted
  mode, safe mode, noninteractive permission denial, an explicit read-only tool
  list and structured output. `--bare` is unsuitable here: its help explicitly
  excludes subscription OAuth/keychain authentication.
- Native `auth status`, in an environment containing only ordinary OS variables,
  reports `loggedIn: true`, `authMethod: claude.ai`,
  `apiProvider: firstParty`, **`subscriptionType: team`**. No credential stores,
  secrets, email or account identifiers were read or copied by OWL. Native auth
  can use its own credential store.
- Reverified the existing preparation against its adjacent transfer archive:
  **VERIFIED_PENDING_CONTINUATION**, target Claude, **49 sessions**, zero changed
  or added workspace files. No original task, transfer, backup or client session
  was edited, and no canonical call-evidence directory was created.
- Found a launch-prompt gap: the large-history navigation instructions lived in
  `CLAUDE.md`, while Claude's `--safe-mode` disables its auto-discovery. The
  native prompt still requested the whole readable history first. It now
  explicitly requests the verified index first, followed by search and relevant
  session ranges, without reading the entire large history or duplicate JSON.
  Small/legacy preparations retain their existing history-file fallback.
- Independently compared the two planned reference messages with the retained
  source fingerprints and rehashed the selected original native journal prefix:
  both messages match and the native prefix is unchanged. The answers have not
  been supplied to a model. This is reference validation, not model acceptance.
- **41 targeted tests and 11 release gates PASS**, with no model calls. The
  existing 49-session regression now checks the actual safe-mode command prompt;
  a new regression covers both small readable-history and legacy JSON fallback.
  The first sandboxed full suite had eight loopback-bind permission errors and
  one legacy prompt assertion; the legacy prompt text is now preserved exactly.
  A separate dotted-module invocation lacked the test helper import path; using
  `PYTHONPATH=tests:.` passes 13 related QA tests (three live tests skipped).
- Final clean-environment **full checkout suite: 982 tests OK, 23 skipped**
  on macOS arm64 / CPython 3.11.16. The process environment excludes model/API
  keys and live-test opt-ins; the local HTTP test servers are allowed to bind
  loopback. No external model test is enabled. The full log remains local; its
  SHA-256 is recorded in the sanitized evidence. This is checkout regression
  coverage, not clean-artifact, installed-runtime or model acceptance.

## Still unverified

**Actual Claude history use: NOT_RUN.** A `team` subscription can belong to a
person or an organization; the native status alone does not establish that this
is the owner's authorized personal account. The owner was asked to confirm the
scope or switch accounts themselves. OWL has not changed any account or login.
The one authorized test remains unused; another model, API-key route or automatic
retry is not a substitute.

Once the personal account is confirmed, use one bounded, read-only native run
against the already transferred workspace. Ask for exact historical owner
decisions without providing their answers in the prompt. Compare citations and
quotes with the canonical transferred messages, inspect native tool-read evidence,
and compare the workspace before/after. Record the actual outcome, including a
failure if it occurs. A correct lookup establishes scoped history retrieval,
not completion of an editing task, native-session restoration, independent human
usability or new receiving-client matrix coverage.

This prompt correction is in the checkout/PR only. The installed **dce727a**
runtime, frozen wheel/sdist and prior acceptance evidence remain unchanged. No
new artifact, installation, Linux acceptance, promotion or hosted-CI result is
claimed. No paid API, model, corporate-data, Asya/Paperclip, merge, release or
deploy operation was performed.
