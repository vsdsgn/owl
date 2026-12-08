# Agent-operated bundle walkthrough

2026-11-17: **PASS for the scoped technical scenario**. The owner asked the agent
to perform the task. This is a scripted developer/agent walkthrough, not an
independent human or blind first-use session. Familiarity with implementation and
previous acceptance work is explicit; human usability acceptance remains NOT_RUN.

The frozen 0049647 product and exact bundle
`a92febcfb3e47819a810003fa1d966d8a790234c77718ed50ee1aa83e02e874a`
are unchanged. A separate isolated copy of the stopped, prepared owner environment
is used on native Linux x86_64/Python3.12.16. The owner's environment remains stopped
and untouched. No personal profile, credentials, production service or corporate
source is involved. Container resources are bounded, capabilities dropped and no
host directories mounted.

## Performed checks

- Read the task card, validate the bundle and all payload checksums, install from
  adjacent wheels with `--no-index`, and compare all **110 installed product files**
  with the frozen wheel. The initial explicit compressed-archive hash check found
  a root-only archive permission in the clone; only that clone's archive read
  permission was corrected before installation. The unpacked product payload was
  already readable. No product bytes or owner files were changed.
- Run the installed PTY wizard, choosing the one real practice project and OpenCode.
  Preview actual omissions before consent, enter one hidden throwaway backup
  passphrase, migrate and continue in the same flow. This is planned scripted input,
  not evidence of a new user's ability to discover the flow without assistance.
- Invoke **one new real OpenCode 1.19.5 recipient**, using the fixed anonymous
  `opencode/beam-free` route through the session-only zero-cost catalog guard. The
  genuine source history is reused from the preserved earlier trial; no source
  invocation is repeated and no uncertain call is replayed. The catalog is not a
  billing receipt. No paid model route is used.
- Verify the history-only agreement is present in transferred context but absent
  from the new goal. Only `workledger/native_continuation.py` changes, no files are
  added, and **four unchanged task tests pass**. Original source/store hashes match.
- Verify **12 installed + 12 recipient contract cases** and an independent
  AES-GCM/Scrypt/ZIP/SHA-256/history parser. There is **one recipient copy and two
  exact visible messages**. Disconnect the agent container's network and repeat
  these checks without any additional native invocation.
- Verify omission examples appear before consent, the saved report is **0600**,
  records the actual editable workspace, and contains no backup passphrase. Close
  the wizard, open/exit a new installed CLI terminal, then read the saved report in
  a separate process. Report persistence does not rely on the original terminal.

No further OWL product defect was reproduced in this scoped run. The task edit is
inside the isolated original-RC1 practice copy; it is not another change to the
current product. The full 862-test frozen-product suite was already accepted in
the earlier report and was not rerun/relabelled here. New evidence is the complete
owner-style bundle flow through the guarded real native client and subsequent
offline verification.

## Meaning and limits

The omission report identifies the skipped CI folder and separates verified data
integrity, static recipient copies and the editable task workspace. These properties
are checked mechanically. Human interpretation, language comfort, ease of discovery
and recovery from a blocked setup are not measured by this successful run. Earlier
setup-recovery evidence remains separate; no blocker is injected into this live call.

Continuation uses a fresh native session. It does not restore native session
identity and adds no new cross-client direction; coverage remains 14/20. The owner
does not need to repeat this technical run to let development proceed. The separate
human-usability gate remains honestly open for a later session.

[Sanitized evidence and log hashes](../../tests/evidence/agent-bundle-acceptance-20261117.json).
Private passphrase, source/native database and raw history remain only in isolated
QA storage. The agent container is stopped after verification with its data retained.
Hosted CI, paid APIs, access changes, merge, release and deploy were not performed.
