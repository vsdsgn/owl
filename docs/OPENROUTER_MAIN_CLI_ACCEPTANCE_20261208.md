# Main CLI and wizard OpenRouter continuation — 2026-12-08

**PASS within the bounded API function-patch contract.** This connects the prior
reviewed QA scenario to the shipped package: `owl continue openrouter` and wizard
menu 10. [Usage and limits](OPENROUTER_CONTINUATION.md) describe preparation,
explicit disclosure/payment consent, review and separate application approval.
Native transfer targets and wizard menus 1–9 remain unchanged.

## Real task and accounting

The agent supplied answers to the installed wizard on a fresh preparation from
the owner's actual OWL archive: 49 sessions and 2276 visible messages. The request
included exactly one original USER message (473, session `66500eb4c2dafc79d863`)
and the actual `focus_files` function, with the concrete current task. It did not
upload all history or independently discover the next task. The task restores
explicit-goal file priority with per-session historical fallback, ordering,
deduplication, exclusions and an eight-file cap.

Exactly **one POST** to `anthropic/claude-haiku-5.5` was made in this phase:
879 prompt / 1890 completion tokens, **$0.0010329 provider-reported**,
`is_byok=false`. The shared ledger now has **3/3 accounted POSTs**, cumulative
**$0.0032128**, against the owner's $5/three-POST authorization. No retry or further
model request is authorized. These are provider receipts, not an independent
payment audit. The existing-key price/text/output constraints and $0.05 reserve
remain enforced; no account/key setting was changed.

The wizard retained the reply without applying it. After reading its untrusted
diff, the agent used the installed main CLI review/apply route with review hash
`14231d578cf75c5d6289c39bd6b37011fde38f25a54b1f10a34a5d61b7f00cf9`.
Only `workledger/native_continuation.py` and the new
`tests/test_openrouter_focus_cli.py` changed in the copied workspace. All eight
model-authored tests passed unchanged after application; the same tests produce
one expected failure on the baseline. An independent goal/fallback/exclusion
oracle also passed. No tests were executed by the product itself. The old frozen
copy's entire suite was not accepted: its legacy mixed-focus expectation still
describes the previous contract. The full-suite result below is for current source.

All 553 original preparation entries match the retained before-map, including
hashes/modes. The copied history/index/task are unchanged. Raw requests/replies,
private logs and keys stay outside Git; [sanitized evidence](../tests/evidence/openrouter-main-cli-20261208.json)
contains results and fingerprints only.

## Product tests and clean installation

- Nineteen new offline product regressions cover CLI/wizard preparation, consent,
  response reuse, review hashes, scope/drift/signature/secret/size checks,
  unknown-outcome no-repeat, exclusive two-file publication and rollback. Existing
  budget/key contracts continue to pass.
- Final current-source suite: **1031 tests OK, 23 skipped; 11 release gates PASS**
  on macOS arm64 / CPython 3.11.16, with credentials/live opt-ins excluded. All
  heavy checks/builds used `resourcectl run ... background`.
- The real request and installed review/application used wheel A, SHA-256
  `36fcc511d1f2414ecb2227168a7f6a0d679d5e6731365264e2de044d66f41692`.
- Final wheel B, SHA-256
  `935c415fc0a51dfba5c2e54a66c8c5e5334ecc292cb7eeb67f65cdd4a5cf26a4`,
  adds only raw-key detection in the key-file path field, so a pasted key is not
  echoed as a missing filename. This guard passes offline tests; no second live
  call was made for this final difference. Both wheels retain version 0.2.0rc1.
- Wheel B installs offline into a new ordinary venv without inherited packages,
  using retained compatible dependency wheels. The actual fresh `bin/owl`
  prepares the real-history task outside the checkout without API access.
  All **114 Python module files** equal wheel B and checkout. This count is only
  Python modules, not the prior artifacts' broader 116-file payload definition.

An initial build-tool invocation failed because `build.__main__` was unavailable;
the wheel was built with existing pip/setuptools, no network/new dependency.
One focused test invocation named a nonexistent module; the corrected module and
final full suite pass. Failed logs remain private alongside final results.

## Acceptance boundaries

This is agent-operated installed-wizard/API and main-CLI acceptance, not an
independent human usability or real-PTY test. The fresh executable was separately
tested offline. It is a selected-message, single-function/new-test workflow,
not a general agent, full-history ingestion or native session restoration.
Original daily Mac launcher remains on dce727a; new wheels/venv are separate test
installations, not a silent daily update, RC promotion or stable release.

Prior native Claude lookup PASS, native large-history editing FAILED_MAX_TURNS,
historical native matrix 14/20, earlier artifact-scoped Linux results and the
independent-human/owner-deferred hosted-CI/promotion gates remain unchanged.
No hosted CI, Asya/Paperclip/corporate access, merge, release or deploy occurred.
