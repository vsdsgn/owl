# Recorded losses when recovering or opening a saved task

Recovery verifies what is in a backup; it cannot recover content that was never
included. The installed wizard now makes the archive's recorded losses visible
after decryption, and again before asking to run a saved task.

**9. Restore backup** displays the supported file/session/message totals, then:

- unsupported, private or ignored project entries;
- linked or special project entries;
- redactions in exported visible history;
- omitted native history records or blocks;
- unexported compressed Codex sessions and other unexported sessions.

It saves a private **`RECOVERY_REPORT.txt`** in the new recovery root, alongside
`source.owltransfer`. The report gives the actual task workspace path, recorded
loss counts and the limitations. It includes no goal, message contents, omitted
filenames, session IDs, credential values or passphrase. Its mode is 0600 inside
the existing 0700 recovery root. If report creation fails, recovery removes only
its newly created root and leaves the encrypted input untouched.

**7. Run prepared task** displays the same categories before any new execution
approval. It computes the summary from the verified collocated archive, even for
older preparations without this text report. It does not trust or recreate a
missing/edited `RECOVERY_REPORT.txt`, prompt for a password, scan original stores,
change prepared files or invoke a client just to show the summary.

CLI JSON from `owl continue from-backup`, `prepare`, `verify` and `pending`
includes `loss_summary`; recovery also returns `report`. These are additive
result fields. Existing archive/continuation formats, menu numbers, model/edit
approval and no-repeat behavior stay unchanged.

## What the counts mean

These are **recorded at export time**, not a new scan of the original source.
An excluded directory counts once, not once per descendant. History omissions
count records/blocks, not necessarily messages. Unexported-session counters are
the discovery counters saved by that export, not a complete audit of all native
stores. The backup might predate later source work.

Zero recorded counts never mean lossless recovery. Native session identity,
credentials, tool/MCP state, running tools and active automations remain outside
this recovery contract. Historical permissions are not replayed. The structured
summary explicitly sets `complete_loss_inventory: false`.

Project exclusion metadata is checked before it can reach an operator report:
only the two supported categories and nonnegative integer values are accepted.
Unknown categories, booleans, negative numbers and text values are refused,
even inside a ZIP with otherwise correct hashes. This is local integrity and
format validation, not proof that a vendor authored the archive's counters.

The summary becomes available only after authenticating/decrypting the backup;
the unencrypted header cannot preview these private details. The original
private-history consent is still required before decryption. Prepared content
and the report are private plaintext, not encrypted storage.

This improves the technical P0 loss-reporting boundary. It does not replace
independent human comprehension, actual receiving-model task acceptance or
owner-deferred hosted CI and promotion.

## Artifact acceptance — 2026-11-23

Frozen development source: `d7a1f0ed0497cee668efc08276c2a4d4dc24c0fe`.
Wheel SHA-256: `c095abc9e5e6e9ae07af48d42bccfca4cf270b35d251b8e429805434957574dd`.
Sdist SHA-256: `ca694da11c279a39db5a47e66ea8e203012eeac762d74fa34ee6914301728461`.
The sdist reproduces the identical wheel. Local unsigned offline delivery:
`dist/owl-recovery-loss-report-20261123`; secure dependency wheels are reused,
not downloaded. Earlier frozen bundles remain unchanged.

A fresh macOS arm64/Python3.11.16 installed environment matches all **113 product
payload files**. QA uses only the retained encrypted genuine Codex backup from
the earlier acceptance, without copying original projects or native profiles.
Both installed menu-9 restores (Gemini/Hermes) preserve **377 exact source files
and six exact visible messages in one session**, checked by the separate
AES-GCM/Scrypt/ZIP/CRC/SHA oracle with no OWL imports. Saved menu-7 inspection
declines execution with no second password, unchanged recovery bytes and no call
evidence. Read-only encrypted input stays unchanged; edited copies and a
separate corrupted encrypted backup are refused with exit 2 and edits preserved.

A separate installed-interpreter check reads the nested project and transfer
manifests directly, without OWL imports. Each private report and both PTY views
match **one excluded project entry and 65 omitted history records/blocks**.
Other recorded counters in this backup are zero. The saved view shows these
counts before model approval; the report is 0600 and names the actual workspace.
These observed nonzero losses were previously absent from recovery output.

Six new regression tests pass. Full checkout: **941 tests OK, 23 skipped**;
eight existing PTY tests and 11 separate release gates PASS. The initial full run
caught a warning phrase that looked like a repeat-password prompt to established
tests; the phrase was clarified and those tests kept. Eight existing localhost
tests also needed sandbox permission for loopback binding. The final complete
checkout run passes with loopback allowed and no external provider calls.

The extracted sdist also passes **941 tests OK, 23 skipped**, plus **11 release
gates**, in a fresh HOME using the newly installed interpreter rather than the
checkout. An initial minimal QA PATH selected system OpenSSL without ED25519
and hid existing Node/age tools. Keeping only those already installed tool
locations in the isolated test PATH resolves the eight signature errors and
extra skips; no dependency, access or source change was made. Initial logs are
retained. The frozen manifest leaves its build-time suite flag unset; this
post-build acceptance is recorded separately in the sidecar.

[Sanitized observations, counter oracle and log hashes](../tests/evidence/recovery-loss-report-20261123.json).

That initial checkpoint was macOS technical acceptance only. Prior native Linux
evidence for `f229499` and earlier real-client results keep their original boundaries;
the follow-up below adds native acceptance of d7a1f0e.
Human comprehension remains **NOT_RUN** and historical live-route coverage
**14/20**. Zero model invocations/hosted CI; no merge/release/deploy or new RC label.

## Native Linux follow-up — same frozen product

The unchanged d7a1f0e wheel/sdist now also passes [native Linux x86_64/Python3.12.16
installed report acceptance](NATIVE_LINUX_LOSS_REPORT_20261123.md), without QEMU,
network, host mounts or native profiles. Both Gemini/Hermes saved preparations
preserve 377 exact files and six exact genuine messages; the report and both
views match the recorded one exclusion and 65 omitted records/blocks. A forged
human report in separate QA copies is ignored without rewriting it, and losses
remain visible before model approval. No second password or inference occurs.

Native frozen sdist: **941 tests OK, 27 skipped**; **11 release gates and 12
current QA tests PASS**. Current Mac checkout: **946 tests OK, 23 skipped**.
Five new QA regressions and clean-interpreter/ownership setup corrections are
separate from product code; earlier failed QA artifacts are retained. The new
container is stopped with data retained. Broader model/human acceptance and
owner-deferred hosted CI/promotion remain open.

## First-run completion

The [fc8a16d follow-up](INITIAL_CONTINUATION_LOSSES.md) applies this same verified
summary to the initial Continue task and Migrate and continue approvals. The
existing migration report gains the selected task's actual counters, alongside
its workspace, while retaining the preview for the whole batch. It also repairs
invalid-goal retry and report-update recovery, with bounded refusal of public or
FIFO reports. Six regressions, clean installed Mac/native Linux trials and
952-test suites pass; real receiving-model/human acceptance remains separate.
