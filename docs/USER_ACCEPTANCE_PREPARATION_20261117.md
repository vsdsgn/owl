# Bundle walkthrough and preparation for independent user acceptance

2026-11-17. **Technical operator checks PASS; independent human acceptance NOT_RUN.**
No participant unfamiliar with OWL implementation has been designated. A scripted
PTY, developer walkthrough or an AI pretending to be a user cannot close that gate.
The owner has been asked to designate a participant; no answer is assumed.

Frozen product source: **0049647771df5fa14bc4042e3d53164cde2d0ecd**. Existing
branch and draft PR #41 continue. Frozen review3 and the earlier e1fc392 native
acceptance remain historical records. No new RC label or release is promoted.

## Reproduced problems and changes

The previous ready e1fc392 bundle's unpacked installer, wheel, sdist, dependency
wheels and metadata were checked against its shipping SHA256SUMS on native Linux.
The native reconstruction of its compressed archive has a different checksum;
this was checksum-identical unpacked payload acceptance, not a claim that the
original compressed archive was executed byte-for-byte. Installed PTY execution
reproduced these gaps:

- The preview exposed JSON exclusion counts but no concrete omitted names. An
  unsupported PDF and a nested CI folder were easy to miss. Folder counts also
  gave no indication that descendants were not scanned.
- The summary disappeared with the terminal: there was no saved loss report.
- The static recipient copies were printed, while the agent edited a separate
  task workspace. There was no durable summary identifying the editable copy.

The current wizard uses the existing scanner to show bounded examples before
consent. Sensitive/generated/control-character names remain hidden; excluded
folders count once and are not traversed. Counts and transferred file selection
are unchanged. The report records the **preview**, not an exhaustive loss manifest.
It explains that native IDs, logins, running tools and automations are not restored.

After verification, `MIGRATION_REPORT.txt` is saved privately (0600), outside
recipient/backup payloads. It distinguishes encrypted backups from plaintext
working copies, data integrity from task completion, and reference copies from
the actual task workspace. The workspace path is appended before native launch,
including setup-blocked runs. A response alone does not establish task completion;
the wizard asks the user to run project checks. Report-write failures retain the
verified transfer and stop before calling a model.

These are reproduced technical UX issues, not measured participant confusion.
Product UI remains English; the participant task is provided in Russian. Language
comfort and any translation assistance must be recorded during human acceptance.

## Verification of the fixed artifacts

Native Linux x86_64, CPython **3.12.16**, no QEMU. Disposable ordinary-user
containers have no host mounts, dropped capabilities, bounded resources and
no-new-privileges. Installation, suites, fixture workflows and separate completed
task re-verification run with network disabled. No personal credentials are copied.

| Check | Result |
| --- | --- |
| Full native extracted-sdist suite | **862 tests OK, 26 skipped** |
| Same frozen source on macOS/Python3.11.16 | **862 OK, 23 skipped** |
| Native sdist → wheel reproduction | Exact wheel SHA-256 matches macOS build |
| Clean offline install and real same-version replacement | PASS, automatically discovered adjacent wheels |
| Installed ordinary wizard with omission samples | PASS, four recipient contexts and three fixture task cases |
| Actual OS exec refusal → saved-task menu recovery | PASS, same verified transfer, retained diagnostics, no new backup password |
| Installed report checks in both fixture runs | PASS: examples before consent, hidden sensitive sample, 0600 report, actual task path |
| Real OpenCode history → installed wizard → fresh real OpenCode | PASS, one scoped implementation edit and no added files |
| Unchanged real-task tests | **4 PASS** |
| Separate contract oracles | **12 installed + 12 recipient cases PASS** |
| Independent AES-GCM/Scrypt/ZIP/SHA-256/history parser | PASS, two exact messages in two copies and continuation |
| Separate network-none re-verification | PASS without another model invocation |
| Independent human usability session | **NOT_RUN**, participant required |

The eight new regressions cover bounded samples without reading exclusions,
unchanged inventory defaults/counts, private/control-character names, report
privacy, consent refusal, retained data on report error, setup-blocked task paths
and refusing symlink report append. The native suite's 26 skips remain explicit
legacy opt-ins and optional age cases. This does not accept skipped functionality.

The real-client trial reuses the **preserved genuine source history** from the
earlier native acceptance on the original OWL RC1 task snapshot (`9a6c97d`). A new
recipient attempt runs OpenCode 1.19.5 once, using `opencode/beam-free` after its
current catalog advertises active zero input/output/cache costs. This catalog is
not a billing receipt. No paid route or uncertain replay is used.

The receiving goal omits the history-only agreement. The client applies it to
`workledger/native_continuation.py` and passes the four unchanged task tests.
Source files and original native store hashes remain unchanged. The newly saved
report shows the actual omitted `public/.github` folder before consent and records
the agent's task workspace. All 110 installed product files match the tested wheel.
The receipt correctly retains `task_completion_independently_verified: false`;
the separate task/oracle results establish the scoped technical acceptance.

This remains **fresh-session context continuation**, not native session identity
restoration, independent human UAT, or additional cross-client route coverage.
The cross-client count stays **14/20**. The previous restored-Node acceptance is
separate evidence; it has not been rerun or relabelled as this trial.

## Retained delivery and human session kit

The ignored local delivery is `dist/owl-user-acceptance-linux-x86_64-py312-0049647`;
the compressed archive adds `-bundle.tar.gz`. It contains an installer, wheel,
exact tested sdist, Linux/Python3.12 dependency wheels, SHA256SUMS, Russian install
notes, technical evidence and the participant/evaluator kit. Source history and
credentials are **not** included in the distribution.

| Artifact | SHA-256 |
| --- | --- |
| Bundle archive | `a92febcfb3e47819a810003fa1d966d8a790234c77718ed50ee1aa83e02e874a` |
| Product wheel | `228aff9e2ec0691a44b3f7456087a7bf131ffc69c1007e0ef4fe7f05208085f6` |
| Exact source archive | `a6fc965c5c57c4e770075bc46149f4be407d1e950387e98e7f1125f5116e3390` |

Installer, product archives and all three dependency wheels match the native-tested
payload by checksum. The final bundle is packaged deterministically and reproduced
on native Linux with the **exact same compressed SHA-256**. All 12 payload checksums
pass after extraction there. Another offline fresh-profile install, actual
same-version replacement and installed PTY workflow pass from that unpacked bundle:
four contexts, three fixture cases and omission/report assertions. This final
archive run is a local process fixture, not another model call. The real-client
trial above uses identical product/dependency bytes. The embedded technical evidence
is the preceding technical snapshot; the repository evidence adds this final check.

Give the real participant only the [task card](user-acceptance/PARTICIPANT_TASK.md),
shipping instructions and neutral environment locations. Keep the
[evaluator guide](user-acceptance/EVALUATOR_GUIDE.md) separate until the session.
Record findings in the [blank session record](user-acceptance/SESSION_RECORD_TEMPLATE.json).
Actual unfamiliar-user actions, assistance and teach-back answers are still needed.
The trial must receive a fresh task/source copy, without replaying a completed or
uncertain native attempt. Do not contact another person without owner instruction.

Technical data: [sanitized evidence](../tests/evidence/user-acceptance-preparation-20261117.json).
For native task reproduction, use the existing explicit-live
`qa/rc_review/linux_acceptance.py` source/handoff/verify phases with new attempt
paths and the provided offline delivery; see the earlier
[native report](NATIVE_LINUX_X86_64_PY312_20261117.md). Verification starts no model.

Hosted CI remains deferred. Paid APIs, merge, release, deploy and personal access
changes were not performed. Independent human acceptance, broader client/auth
coverage, the six unverified routes and owner decisions on CI/promotion remain open.
