# PR #41 review and clean-artifact acceptance — 2026-11-16

**Result:** two P1 defects reproduced on the original delivered RC1 and fixed.
The replacement `0.2.0rc1-review1` artifact passes clean offline installation,
transfer and actual Claude Code task continuation through the installed wizard.
A separate Gemini attempt timed out and is **not** a successful task handoff.
Hosted CI remains deferred by the owner. No merge, tag or public release occurred.

This is an independent technical acceptance path: fresh operator profiles,
delivered artifacts rather than checkout imports, a new native source task, and
separate contract/crypto/archive oracles without the previous QA harness. It is
not a trial conducted by an unfamiliar external user, nor exhaustive security
certification of the 315-file aggregate PR.

## Review findings

Reviewed PR head: `a3000326c7cd6a397feb38dafcd9d0495d57ec62`. Integration
provenance remains in [the frozen PR ledger](../tests/evidence/rc-pr-stack-20261116.json).
Review concentrated on installer updates, transfer integrity and the boundary
between imported work and writable recipient code. Both findings were reproduced
against the original installed wheel, outside this checkout.

| Priority | Defect and user impact | Resolution and regression |
| --- | --- | --- |
| P1 | Changing `AGENTS.md` or `OWL_HANDOFF_TASK.json` still passed workspace verification. A native run could consume changed instructions/task metadata or report a successful receipt after changing them. | `verify_workspace` rejects missing, added or changed protected instruction/`OWL_` files before model access and before a success receipt. Edits and failure evidence remain available. Tests cover pre-call, post-call and added/deleted paths, while ordinary source edits remain allowed. |
| P1 | Installing another local wheel with the same version exited successfully while pip retained the old payload. The previous update smoke checked successful exit rather than replacement. | Explicit local wheels use `--force-reinstall`. A real offline pip/venv regression installs two distinct same-version payloads and checks the executable output. Artifact QA now alters an isolated installed file and requires reinstallation to restore its exact bytes. |

Fix commit: `617d2ad93146db5ea59a1418547116b42a704a33`. No duplicate recipient-generated
implementation was copied into the product; the existing architecture is retained.

## Frozen replacement artifact

The unpublished package version remains `0.2.0rc1`; `review1` identifies this local
delivery revision. The original bundle is preserved as historical evidence and
should not be selected for new acceptance.

| Item | Value |
| --- | --- |
| Source commit | `617d2ad93146db5ea59a1418547116b42a704a33` |
| Bundle | `dist/owl-0.2.0rc1-review1-macos-arm64-py311-bundle.tar.gz` |
| Bundle SHA-256 | `1f80bdd8c102acced20a323803644c4cf626e562d4fb4a0909ad612b21025c90` |
| Wheel SHA-256 | `6766c9026797df6f16df5a64f846a9ee952bab7c3316275322cebb1e4f18e9d4` |
| Extracted-sdist suite | 826 tests OK, 22 skipped; Python 3.11.16/macOS arm64 |
| Reproduction | Extracted sdist produces a byte-identical wheel |
| Installed payload | All 110 product files match the frozen wheel and current product tree in both fresh installations |

Full manifest, hashes and sanitized receipts are in
[machine-readable evidence](../tests/evidence/rc41-review-acceptance-20261116.json).
Later QA/documentation commits do not replace this frozen build. Binaries are
local ignored artifacts; there is no signed origin or cross-platform claim.

## Clean installation → transfer → continuation

1. Unpacked the original checksummed bundle, installed it offline into a fresh
   HOME/venv/bin/config and reproduced both defects. Installed the reviewed bundle
   at the same version and verified the actual old-to-new payload replacement.
   A second fresh operator profile installed the reviewed bundle independently.
2. Created an isolated copy of the actual original OWL source distribution. A
   genuine new OpenCode session (`opencode/beam-free`) wrote an unfinished
   protected-metadata regression task with narrowly scoped read/edit permissions.
   Its native SQLite history was the only selected source store. No existing
   personal or corporate project/history was discovered or selected.
3. Used the installed `owl` PTY wizard, menu **6. Migrate and continue**: one
   project, two recipients, encrypted backup, one hidden passphrase pair and a
   confirmed model/write action. The receiving goal omitted an agreed exact error
   message; that requirement existed only in the native transferred conversation.
4. Actual Claude Code, using authorized personal native authentication, consumed
   the transferred history and completed the fix with the history-only message.
   It changed two permitted files, added none, and retained all four original
   test methods. A preservation/clean-workspace test brought the total to five.
5. Independently ran those five tests and a separate 12-case contract oracle
   against the recipient result. The same oracle passes against the installed
   reviewed product. Source project and native store hashes remained unchanged
   during the successful flow. No credentials were copied into the migration.
6. A separate parser, importing no OWL module, authenticated/decrypted the backup
   with AES-GCM/Scrypt, checked ZIP CRC and SHA-256 manifests, and compared every
   static project byte against both recipient copies. The documented appended
   history reference preserved the complete original instruction prefix. Both
   visible source messages survived. This oracle also verified the retained
   backup/copies from the unsuccessful Gemini attempt.

The native receipt says `NATIVE_AGENT_RESPONDED`, not independently proven task
completion; the extra tests/oracles supply the task proof. This is a fresh
recipient context session, not restored native identity, hidden reasoning, tool
state, credentials or automation.

### Negative results and acceptance corrections

- Gemini made no workspace edits before `NATIVE_AGENT_TIMED_OUT` under the existing
  time/turn budgets. Its verified backup, context and evidence were retained. No
  uncertain call was automatically repeated; this attempt adds no route coverage.
- The source agent initially produced four fixture `KeyError` errors rather than
  valid failing regressions. An independent fixture-only correction established
  four `ValueError not raised` failures against the original implementation. The
  receiving goal explicitly requested fixture correction; Claude retained every
  original test method/assertion and added checks. Passing malformed tests was
  never treated as acceptance.
- The local operator script initially expected exactly four successful tests and
  rejected the successful five-test result. The receipt, diff and independently
  rerun tests established success without another model call.
- The separate archive oracle initially required identical instruction-file bytes.
  It was corrected to recognize the documented appended history reference while
  still requiring an exact original prefix. No product data or model result was
  altered to satisfy the oracle.

Provider usage: one free-model OpenCode source invocation, one Gemini recipient
attempt and one Claude recipient attempt. Each native invocation can include
multiple provider requests; dollar cost is unavailable. Existing personal native
authorization was used without exposing credentials. No Asya/production Paperclip
or existing user project/session was modified.

## Reproduction and remaining gates

Build and ordinary installed-artifact/update/recovery commands are in
[the RC guide](RELEASE_CANDIDATE_0.2.0rc1.md). The strengthened offline fixture smoke
passes four recipient contexts, three independent task cases and menu-7 recovery;
it is recorded separately from the real Claude task.

The independent oracles are retained for inspection and rerunning against fresh
private synthetic acceptance data. From outside the checkout, using the installed
venv, with absolute paths substituted:

```sh
/private/operator/app/venv/bin/python -I /checkout/qa/rc_review/contract_oracle.py
/private/operator/app/venv/bin/python -I /checkout/qa/rc_review/verify_delivery.py \
  /private/operator/config/transfers/run-ID --passphrase-file /private/operator/qa-passphrase
```

The passphrase file is private synthetic QA input, never a real user's secret and
never committed. To check a recipient's own implementation, run its Python from
the recipient workspace with `-B` and load the contract oracle through `runpy` so
that the workspace, rather than the installed product, supplies `workledger`.
Raw native logs/profiles and source/recipient copies remain private local QA
artifacts; their hashes and sanitized results are recorded in the evidence JSON.
Regenerating a live source/receiver session is explicit provider usage, not part of
offline tests or an automatic retry.

The existing real-task matrix remains **14/20 directions**: OpenCode → Claude
was already represented, and the Gemini attempt failed. Hosted Linux/Python
3.12/Node22, broader platform/setup checks and unfamiliar-user/loss acceptance
remain open. No hosted job was requested; new commits use `[skip ci]`. Review and
local technical acceptance do not authorize main/release promotion.

## 2026-11-23 — native Linux backup-only recovery follow-up

The unchanged `f229499` product now passes clean offline installation and installed
wizard backup recovery → saved-task inspection on native Linux x86_64/Python3.12.16,
without QEMU. Gemini and Hermes preparations each preserve 377 exact files and
six genuine Codex messages from a retained encrypted backup, with no original
project or vendor profile. Independent crypto/archive/history checks, read-only
input, no repeated password, edited-copy refusal and corrupted-input refusal pass.
Frozen sdist: **928 tests OK, 27 skipped**; 11 release gates and 7 new QA tests
PASS. Current Mac checkout: **935 tests OK, 23 skipped**. No product defect or new
product build; the Linux dependency bundle is separate and reproducible locally.
[Report and exact artifact boundaries](NATIVE_LINUX_BACKUP_RECOVERY_20261123.md),
[sanitized evidence](../tests/evidence/native-linux-backup-recovery-20261123.json).
No inference, hosted CI, human-usability claim or RC promotion. Earlier live
results remain attached to their original artifacts; live route coverage is 14/20.

## 2026-11-23 — recorded losses in recovery and saved tasks

Development `d7a1f0e` closes a technical P0 reporting gap: the wizard previously
showed recovered counts without the archive's recorded exclusions/redactions and
omissions. Recovery now displays and saves them privately; saved inspection
rederives them from the verified archive before new model approval. Zero does
not mean lossless; native sessions/tools/credentials remain unsupported.

The new wheel reproduces from its sdist. Clean macOS/Python3.11.16 installed
menu-9 and menu-7 flows for Gemini/Hermes preserve 377 exact files and six genuine
Codex messages. A separate checker with no OWL imports confirms one excluded
entry and 65 omitted records/blocks in both reports and views. **941 checkout
and 941 extracted-sdist tests OK, 23 skipped**; six new regressions, eight PTY
tests and 11 release gates PASS. No new native Linux/model/human acceptance.
[Behavior, frozen artifacts and test boundaries](RECOVERY_LOSS_REPORT.md),
[sanitized evidence](../tests/evidence/recovery-loss-report-20261123.json).
Hosted CI stays deferred; no merge/release/deploy or new RC label.

## 2026-11-23 — native Linux loss-report verification

The unchanged d7a1f0e wheel/sdist now passes native Linux x86_64/Python3.12.16
offline install and installed recovery → saved-task wizard, without QEMU. Both
Gemini/Hermes preparations retain 377 exact files and six genuine messages;
independent archive parsing matches one excluded entry and 65 omitted records/
blocks in the private report and pre-approval views. Forged report copies are
ignored without writes. Native frozen suite: **941 tests OK, 27 skipped**;
11 release gates and 12 current QA tests PASS. Current Mac: **946 OK, 23 skipped**.
Five QA regressions and setup corrections; no product defect/new product build.
Initial ownership failures and data retained; new container stopped. No model,
hosted CI or human-usability claim. [Report and artifact boundaries](NATIVE_LINUX_LOSS_REPORT_20261123.md),
[sanitized evidence](../tests/evidence/native-linux-loss-report-20261123.json).

## 2026-11-23 — first-run disclosure and setup repair

Source fc8a16d finishes verified loss display before initial menu-4/menu-6 model
approval and records selected-task counters in the private migration report.
Invalid goals now fail before allocation/decryption; report-update failure
retains a ready task with its menu-7 path. Public/linked/FIFO reports are refused
without modification or blocking. Six new regressions; **952 Mac checkout tests
OK, 23 skipped; 952 native Linux/Python3.12 extracted-sdist tests OK, 27 skipped**;
11 release gates PASS on each. Frozen wheel/sdist reproduce; 113 installed
payload files match in both clean installations.

Installed menu 4 reuses a genuine retained Codex archive and matches an
independently verified workspace, showing one excluded entry/65 omitted blocks
before approval. A separate explicitly synthetic main-wizard source proves
report persistence with no receiving client invocation. No model, hosted CI or
human-usability claim; native container stopped with data retained. [Report and
artifact boundaries](INITIAL_CONTINUATION_LOSSES.md), [sanitized evidence](../tests/evidence/initial-continuation-losses-20261123.json).
