# Recorded losses on the first continuation

The first **4. Continue task** and **6. Migrate and continue** wizard paths now
show the same verified export-time loss categories as recovery and saved-task
inspection. This closes a gap where the first model approval could appear
without the history omission/redaction counts already available in the archive.
No menu numbers, private-history consent or model/edit approvals change.

For a local project, `from_project` now also returns the prepared `loss_summary`.
For an existing archive the summary comes from the verified transfer. In either
case the wizard displays it after preparing the workspace and before asking to
run a native model. No live source or recipient is called to compute the report.

In **Migrate and continue**, the existing private `MIGRATION_REPORT.txt` retains
its pre-transfer preview for all selected projects and gains a separate
**Verified selected-task losses** section next to the actual task workspace.
These counters describe the one project selected for continuation, not every
project in the batch. No message text, goal, password or omitted contents are
added. Zero recorded losses still do not imply lossless migration; folder and
history-block counters keep the [documented meaning](RECOVERY_LOSS_REPORT.md).

An empty or oversized goal is rejected before allocating the continuation root
or decrypting the verified backup. The migration stays intact and the same
continuation request can be retried with a valid goal, without clearing a partial
output. If the report update fails after preparation, no model approval is asked
and no model is called. OWL keeps the verified task and prints its exact menu-7
path. A later execution requires fresh approval.

Report append requires an ordinary private single-link file. Symlinks, hardlinks
and group/world-readable reports are refused before writing; nonblocking open
also refuses a FIFO without waiting for a reader. An unsafe report is left
unchanged. Existing source projects, encrypted backups and prepared task data
are preserved. This does not add automated retries after uncertain model calls.

Human comprehension, live receiving-model completion and the broader release
gates remain separate. No native session identity, tools, credentials, MCP
connections or running automations are restored by this reporting change.

## Frozen candidate and installed acceptance — 2026-11-23

Product source: `fc8a16d4bbfded4ef6cc572892085a65e5ff21b3`.
Wheel SHA-256: `d841e18ba526914ba2371d6fa450b99b7ae7a4f32725dfa6fbac65a7df85d379`.
Sdist SHA-256: `90cc3dd3fefc014c8e2c6430760e7eeb0e809f42b94610f0074781407db1a290`.
The extracted sdist rebuilds the identical wheel. Matching cached secure wheels
are reused offline; the product still has **113 payload files** and no new
dependency, version label or technology. Earlier artifacts remain retained.

The reusable sidecar `qa/rc_review/initial_loss_acceptance.py` first runs existing
cold-backup recovery/saved-task QA, then exercises the installed initial flows.
It accepts the same delivery/sealed/passphrase/PTY-driver arguments, with optional
`--require-native-linux-x86_64`; no live/model flag is accepted. The root must be
new and the QA passphrase file private. This script is newer than the frozen
product; it does not replace the original payload or build manifest.

The Mac installed trial uses a preserved genuine Codex backup. Independent
AES-GCM/Scrypt/ZIP/hash checks verify 377 archived files and six visible messages.
The installed menu-4 archive trial prepares an identical workspace to the
independently verified Gemini reference and shows **one excluded project entry
and 65 omitted history records/blocks before model approval**. It declines the
model, creates no call evidence and leaves the original archive unchanged.

The separate installed menu-6 trial uses an explicitly **synthetic** project and
native-history fixture, not a new genuine native session. It prepares without
invoking a client, displays its one omitted history record before approval and
persists exactly those archive-derived counters in the 0600 migration report.
Original source/project-store hashes are unchanged. This trial establishes UI
and persistence behavior, not real receiving-agent task completion.

Six new regressions cover both direct sources, main migration/report ordering,
invalid-goal retry, saved recovery after report-write failure, public-report
preservation and bounded FIFO refusal. Initial test logs are retained; two QA
fixture setup mistakes (missing project marker and colliding config/file path)
were corrected before the passing run. **952 checkout tests OK, 23 skipped** and
**11 release gates PASS** on macOS arm64/Python3.11.16.

Already existing partial/attempted outputs are not automatically deleted or
unlocked. Use a fresh output/recovery from the retained encrypted backup when an
older preparation is unusable. The early-goal fix prevents new partial outputs;
it does not retroactively reset prior attempts.

The same frozen wheel/sdist now also passes clean installation and both installed
first-run trials on **native Linux x86_64/Python3.12.16 without QEMU**. A fresh
ordinary-user container has network none, zero host mounts, all capabilities
dropped and no-new-privileges, with 1 CPU, 1 GiB memory and 256 PIDs. Source is
extracted by UID 1000 for test fixtures. Base Python has no OWL/crypto; installation
uses the platform-matching cached wheels. Native CPU/process guards pass before
and after acceptance; Python, cryptography and cffi report ELF machine 62.

Native extracted sdist: **952 tests OK, 27 skipped**; **11 release gates PASS**.
Mac checkout: **952 OK, 23 skipped**, plus six focused regressions and 11 gates.
Both installations match all 113 wheel payload files. No product/test assertion
was weakened for Linux. The new container is stopped with data retained; prior
environments, encrypted input and earlier evidence are preserved.

Local unsigned Linux bundle:
`dist/owl-initial-losses-linux-20261123-bundle.tar.gz` (6,204,840 bytes).
SHA-256: `5d8f879c8a5d265d16802287bf143558e7518f8ba2c162f1f2dd287d6cc8f9c3`.
Two deterministic local assemblies match. The manifest keeps Mac build
provenance and declares Linux delivery separately; its build-time suite flag
stays unset. Test results are recorded in the sidecar, not retroactively added to
the frozen manifest. No private backup, password or profile is in this bundle.

[Sanitized acceptance, independent comparisons and log hashes](../tests/evidence/initial-continuation-losses-20261123.json).
No actual source/recipient model invocations or hosted CI. The synthetic main
wizard case and genuine archived-history case are explicitly separate. Historical
live-route coverage remains 14/20, human acceptance NOT_RUN. No merge, release,
deploy, access/secret change or new RC label.
