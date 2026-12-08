# Gemini/Hermes auto migration: preparation accepted, live continuation blocked

2026-11-22: **the requested real-model continuation is BLOCKED**. Available OWL
adapters use the personal Gemini API-key route for both clients. Local Gemini
settings select `gemini-api-key`; no OAuth cache was present, and no verified
zero-cost inference route was established or supplied. The key's billing/quota
tier was not inspected or assumed. The owner's prohibition on paid APIs remains
in force. There were **zero new source or recipient model invocations**.

The owner subsequently confirmed that no guaranteed free route is available and
requested further checks **without model calls**. Live Gemini/Hermes acceptance is
therefore owner-deferred; no new login, key or budget action is being requested.

Actual installed Gemini CLI **0.67.0** and Hermes Agent **0.21.3**, upstream
`14efb460`, both start successfully for `--version` in empty isolated profiles.
Help/version probes are not inference acceptance. No login, access, key or provider
configuration was changed. A native key loader was not invoked by these trials.

## Reproduced product defect and fix

The installed wizard previously required model approval before creating a
continuation workspace. Declining after migration retained the backups but left
no prepared task to inspect or run later. Two new regressions reproduce this
failure on `f8f9c53`, then pass with the fix.

`continue_migrated` now prepares and verifies the fresh workspace and records its
path in the private migration report before asking to start a model. A declined
confirmation returns the existing ready-workspace status, requests no edit/new-file
grants, creates no native-call evidence and prints the menu-7 handoff path. Gemini
and Hermes disclose that API cost/free quota has not been verified. The existing
explicit-YES path retains its model/write approvals and checks.

This reuses the existing prepare/run and pending-task architecture. It does not
add a provider, auth mechanism, dependency, session-restore claim or billing bypass.

## Clean installed acceptance without inference

Frozen development source: **8ff0660d2a71b7a19d69b6ee0aeb10a1db62e7f8**.
Wheel SHA-256: `d13c0225c9157a6cf117b969f35ca5b110d0eb0e22c3c0cc4a7dba0f7527a4f2`.
Sdist SHA-256: `eeaaac1d99e1201e624fd5b636f71c02d6119243dbeee7b632eb403acb7be921`.
The extracted sdist rebuilds a byte-identical wheel. This is a local development
artifact; the formal reviewed label remains review3 and no release is promoted.

Two fresh macOS arm64/Python3.11.16 venv installations use that wheel and retained
matching secure dependency wheels without network resolution. All **112 installed
product payload files** match the wheel in each installation. The source is the
unchanged genuine isolated Codex session/project from the earlier
[Codex/Claude acceptance](AUTO_PROJECT_REAL_CODEX_CLAUDE_20261122.md), not a newly
fabricated Gemini/Hermes source session. No source model was called again.

Each installed PTY wizard selects **auto**, the exact discovered project number,
the existing three-recipient batch, then respectively Gemini or Hermes for the
task. No source folder is entered. After preparing the task, the operator declines
the model call; both trials finish as **PREPARED_NO_INFERENCE**, never live PASS.

| Check, per trial | Result |
| --- | --- |
| Installed catalog / recorded auto selection | Exact project and Codex provenance verified |
| Recipient contexts and encrypted backups | Three copies verified |
| Independent AES-GCM/Scrypt/ZIP/CRC/SHA-256 oracle | Six exact visible messages in all copies and continuation |
| Original project/native history | Hashes unchanged |
| Prepared task changes / native-call evidence | Zero changes/additions; no evidence directory |
| Practice task tests | Still fail as expected: the task has not been implemented |
| Report / passphrase | 0600 report with actual task path; passphrase hidden |
| Installed menu 7, inspect then decline | Verified target, no second passphrase, all transfer bytes unchanged |
| Recheck saved artifacts | PASS without installing or invoking a model |

The first auxiliary saved-task hash snapshot overlapped a library verifier's
temporary scratch directory. Evidence collection was serialized and rechecked;
final comparisons pass with identical transfer bytes. That collector failure
did not attempt inference or require a model retry. Original logs are retained.

The real source task deliberately reproduces an old OWL bug already fixed in the
current product. Its remaining failing tests are not failures in the new product
test suite, and no implementation/task-completion success is claimed for either
recipient. This trial proves neither automatic discovery from a genuine Gemini/
Hermes source store nor live continuation in those clients.

## Tests, reproduction and remaining requirement

Five new regressions cover auto-deferred Gemini/Hermes history/report/source
preservation and later pending inspection, safe prepare-only plans, source-phase
consent refusal and no-live deferred handoff. The previous terminal cancellation
test now asserts the intentional ready-workspace behavior. **48 focused tests**
and **8 PTY tests PASS**. Complete local suite: **914 tests OK, 23 skipped**.
This initial checkpoint claimed no new Linux, extracted-sdist full-suite or
hosted-CI result. The subsequent source-artifact check below closes only the
macOS extracted-sdist gap.

The existing QA helper supports `--prepare-only` without `--live`, cannot create a
native source session in that mode, omits native auth overrides, and records both
`provider_call_attempted: false` and `task_continuation_verified: false`.

```sh
python3 tests/qa_real_owl_handoff.py --direction codex-gemini --phase handoff \
  --auto-source --prepare-only --attempt fresh-deferred \
  --evidence-root /private/preserved-genuine-source \
  --wheel /private/bundle/open_work_ledger_bootstrap-0.2.0rc1-py3-none-any.whl \
  --wheelhouse /private/bundle/wheelhouse
python3 tests/qa_real_owl_handoff.py --direction codex-gemini --phase check \
  --evidence-root /private/preserved-genuine-source --attempt fresh-deferred
```

Use a separate attempt with `codex-hermes` for Hermes. Wait for verifier completion
before taking transfer-wide byte snapshots. Never use `--live` while the cost
constraint remains unresolved. A confirmed zero-cost route compatible with the
client/adapter is needed to finish the requested real-model task; secrets do not
belong in chat or the PR. Existing prepared tasks remain eligible for a later
explicitly approved call without repeating migration.

[Sanitized results and log hashes](../tests/evidence/auto-project-gemini-hermes-deferred-20261122.json).
Asya, corporate sources, existing user sessions, access configuration and the
owner's prepared human-acceptance environment remain untouched. Distinct real-task
coverage remains **14/20**, and independent human usability remains **NOT_RUN**.

## Owner-directed follow-up: extracted artifact without models

The owner confirmed the absence of a guaranteed free route and asked to continue
the available checks without inference. The unchanged `8ff0660` local bundle
above was used again; every artifact and manifest checksum was checked before
testing. Its frozen manifest remains unchanged, including the original
`source_test_suite_passed: null`: new acceptance is recorded separately rather
than rewriting previously pinned delivery bytes.

A fresh macOS arm64/Python3.11.16 venv and empty HOME/XDG/client profiles receive
the declared secure extra from the retained wheelhouse using `--no-index`.
The sdist is extracted outside the checkout, without `.git` or inherited API-key/
live-opt-in environment variables. Its **112 product payload files** match the
wheel. The full test suite runs from that extracted source: **914 tests OK, 23
skipped**. The skips are explicit pinned-client/sandbox/platform gates, not
failures hidden by the collector. Separately, all **11 release-gate tests pass**;
these checks are not a comprehensive security certification.

The QA runner and installer used for two new deferred Gemini/Hermes trials also
come from the sdist. Both fresh installations match all **112 installed product
files**. The source remains the prior genuine isolated Codex session, with no
new generation or fabricated chat. Installed `auto` selection, three-recipient
transfer and task preparation pass. Independent crypto/history checks again
verify **six exact visible messages in three copies and continuation**.

Installed menu 7 inspects both tasks and declines execution: no repeated backup
passphrase and no changed transfer bytes. On additional QA-only copies, editing
one implementation file causes installed `owl continue pending` to exit **2**
with the agreed count-only error. The edit remains intact, no model evidence is
created and the pristine preparations remain untouched. This is an installed
integrity check, not execution of the unfinished task.

No new product defect was found, so no implementation change, runtime dependency
or new wheel was introduced. **Zero model invocations**, no login/key/access
changes, no hosted CI, Linux rerun, release/deploy or human-usability claim.
Live Gemini/Hermes task acceptance stays **DEFERRED_BY_OWNER_NO_FREE_ROUTE**;
there is no pending owner action for this verification batch.

[Separate frozen-artifact acceptance and log hashes](../tests/evidence/offline-sdist-deferred-20261122.json).
