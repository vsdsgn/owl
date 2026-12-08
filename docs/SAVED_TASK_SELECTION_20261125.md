# Find a saved task without remembering its output path

The remaining P0 first-use/recovery work includes making a prepared task usable
after the wizard exits. Menu 7 previously required copying a long private output
path. The new catalog offers explicit selection of already verified preparations,
using the existing pending-task verifier and fresh execution approval.

```sh
owl continue list
owl continue list --json
```

In `owl`, choose **7. Run prepared task**, press Enter at the existing folder
prompt, then select a number. Supplying an exact folder still works and does not
scan the catalog. After selection OWL verifies the preparation again, shows its
actual workspace and archive-derived losses, and asks separately about model
execution and file edits. Declining leaves the preparation unchanged. No backup
password, native authentication or original source scan is needed for inspection.

The default JSON schema is `owl-saved-tasks-1`. It contains verified task paths,
recipient, layout kind, session count, directory modification timestamp, fixed
status and generic issue codes. It omits task goals, message text, credentials,
workspace filenames and raw exception messages. Directory mtime is only a sort
hint, not an authenticated creation time or migration journal. Verification does
read the private prepared archives and copies; it is not metadata-only discovery.

## Scope and failure handling

- Only direct children of the configured OWL `transfers` directory named
  `run-` plus 12 lowercase hexadecimal characters are considered. No recursive
  search of the home directory or native client stores. Missing config is not
  created or chmodded. Custom locations continue to use explicit paths.
- Existing migration (`continuation/run`), backup/direct-project (`continuation`)
  and collocated explicit (`run`) layouts are supported. Only preparations with
  an adjacent archive can be verified. The kind describes the folder layout,
  not proof of its origin.
- Canonical attempted-call evidence, changed imports/workspaces, ambiguous or
  damaged preparations are never offered as reusable. Known pre-start setup
  failure recovery continues under the existing rules; no attempt marker is reset.
- Linked stores, parents/layouts/manifests and special files are rejected.
  Automatic tree checks reject links, special and multiply linked files before
  the existing verifier reads them. There is no overwrite, cleanup or retry.
- Enumeration stops at 500 entries and verifies at most 20 most recently modified
  candidate directories among those enumerated. Each automatic verification is
  limited to 20,000 tree entries / 256 MiB across workspace and verified import;
  the manifest is limited to 1 MiB. Existing archive-format bounds also apply.
  A scan limit makes `scan_complete` false and is reported explicitly. An exact
  folder can still be inspected using `owl continue pending` for diagnosis.

The shared workspace verifier also now compares the local preparation's session
and visible-message counters with the verified archive. Previously edited local
counts could be accepted/returned without that comparison. Wrong types or values
are rejected before a native call, including through explicit `pending` paths.

## Validation boundary

Thirteen new offline regressions cover discovery across the three layouts,
read-only/missing stores, no goal/history/credential output, menu selection and
fresh approvals, edited/attempted/corrupt preparations, links/FIFOs, bounded scans,
forged history counters, cancellation, exact-path compatibility and changes made
between catalog display and selection. These use synthetic fixtures and are not
real-model or independent-human acceptance.

Product snapshot **9794bfd73012454b09e77e51ef674d242e842e1c** passes **969 checkout
tests, 27 skipped** on macOS arm64/CPython3.11.16. The first full run had 16
environment errors: restricted loopback sockets and system LibreSSL selected by
a minimal PATH. Its log is retained. A fresh empty profile, isolated tool links
to existing OpenSSL/Node/age and loopback-enabled fixture execution pass the full
suite; real native clients are excluded from PATH. No test expectation was weakened.

The wheel reproduces byte-for-byte from its source distribution:

| Artifact | SHA-256 |
| --- | --- |
| Wheel | `c677e6c7b3945aef005840e077212c4fef5570b4b153a76b167f767ca1ad3be1` |
| Sdist | `05611ef9ba41d1b206b03af7b4c44007380a38c0c1be96ec53b1039eab86b527` |

Retained platform-matching encryption wheels make the local bundle installable
without downloads. A fresh private installation matches all **114 product files**.
Thirteen focused tests and **11 release gates** taken from the extracted sdist
pass against that installed package using `python -I`; there is no new full-sdist
suite claim. Build-time suite flags remain unset; acceptance is a separate sidecar.

Two actual sandboxed PTY wizard processes select by number, decline model execution
and show losses for **copies of the owner's retained genuine OpenCode practice
preparations** (original migration and recovered task). Independent archive/crypto/
history checks verify two exact visible messages; copied trees are byte-equal
before interaction and unchanged after inspection. The copied recovery report
retains its old path, so its independent report oracle runs on the unchanged
original fixture, with copied-tree equality checked separately. OWL's selected
workspace and losses come from verification, not that text report. Edited QA
workspace copies disappear from the catalog and are refused by explicit `pending`;
edits and original fixture trees remain unchanged. Network and external execution
probes are denied by the actual macOS sandbox. No native client is invoked.

Reproduce with the retained bundle and two explicit, previously authenticated QA
preparations (use a new acceptance directory, never the participant directory):

```sh
python qa/rc_review/saved_task_selection_acceptance.py \
  --root /private/new-qa-directory \
  --bundle /private/retained-bundle \
  --fixtures /private/retained-qa-config/transfers \
  --passphrase-file /private/retained-qa-passphrase
```

The QA command accepts no live/model flag and retains private raw logs outside
Git. [Sanitized result and hashes](../tests/evidence/saved-task-selection-20261125.json).
The prior frozen fc8a16d bundle and the owner's Mac practice environment remain
unchanged. No native Linux or new receiving-client/human acceptance is claimed
for this patch. Broader P0 groups remain open; hosted CI, live models and promotion
remain owner-deferred.
