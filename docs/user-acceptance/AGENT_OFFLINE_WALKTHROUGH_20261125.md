# Agent walkthrough of the current owner task — 2026-11-25

**PASS_TECHNICAL_NO_INFERENCE.** The owner asked the agent to perform the prepared
task instead of requiring terminal access. The agent used a separate fresh copy;
the original participant environment remains pristine, stopped and available.
This is a scripted technical walkthrough by an agent with implementation
knowledge, not independent human usability acceptance. Human status is NOT_RUN.

The Personal 2 VPS is only the isolated Linux testing environment. OWL itself can
be installed locally on macOS or Linux; normal use does not require a VPS.

## Frozen inputs and isolation

- Product: `fc8a16d4bbfded4ef6cc572892085a65e5ff21b3`, unchanged.
- Exact Linux bundle SHA-256:
  `5d8f879c8a5d265d16802287bf143558e7518f8ba2c162f1f2dd287d6cc8f9c3`.
- Preserved genuine practice project/OpenCode history snapshot SHA-256:
  `22f2b02753e9eea4cc4cafff8841e2477fb1da0c58facd2029cc598dc145551b`.

The fresh agent and setup-control containers retain network none, zero host
mounts, UID/GID 1000, dropped capabilities and no-new-privileges. Native
x86_64/Python3.12.16 guards pass, without QEMU. No native client executable,
credentials or placeholder model was installed. Earlier owner/control
environments and original source data were not modified or reset.

## Completed actions

The clone started without OWL installed or a prepared answer. Through the actual
installed CLI and PTY wizard, the agent:

1. Checked bundle payload hashes and installed offline; all 113 product payload
   files match the frozen wheel.
2. Selected automatic source discovery, found the preserved practice project,
   migrated it for Gemini and prepared a continuation without starting a model.
3. Closed/reopened OWL as a fresh process and inspected the saved task, without
   a second backup password or modifying the preparation.
4. Authenticated the new encrypted backup and restored it to a separate fresh
   preparation, keeping the first output unchanged.
5. Reopened the recovered saved task in another process and declined execution.
6. Saved feedback/session notes **as an agent**, explicitly marking the actor as
   nonhuman and leaving human usability NOT_RUN.

The four wizard processes were driven by expected prompts, so this does not
measure whether an unfamiliar person can discover the flow without help.
No actual Gemini CLI or other receiving agent was launched.

## Independent results and preservation

Separate AES-GCM/Scrypt/ZIP/CRC/SHA oracles import no OWL module. They verify the
encrypted archive, recipient/project copy and continuation history: one project,
one recipient, two exact visible messages. Recovery matches all 421 archived
project entries, including generated export metadata. The recovered workspace
is byte-identical to the original prepared workspace for the same active goal.

The migration, saved-task and recovery reports match archive counters; the
recorded losses are visible before model approval. The private report is 0600.
No model-call evidence directory is created. Source-project bytes and the main
OpenCode database hash stay unchanged, as do the first migration/preparation and
the recovered task during later inspection.

Read-only Docker archive checks independently reconfirm the original owner's
pristine work files, exact source snapshot and database hash, without starting
that container. The initial metadata guard incorrectly hashed the unsorted
`docker diff` listing, whose order varies. It was replaced with those direct
checks; the actual OWL task was not replayed. Initial QA tool-directory
readability/launcher issues were corrected before the task started. A feedback
writer quoting error was also corrected without replaying OWL. Initial failed
QA diagnostics are retained separately from the passing task result.

Both new agent/control containers are stopped with data retained. Feedback and
raw transcripts stay private; only sanitized results and hashes are committed.
No product defect was reproduced, so no product component or bundle was rebuilt.
The existing frozen-product suites remain the previously recorded 952 tests;
this follow-up adds actual scenario/oracle checks, not a new full-suite claim.

[Sanitized result and log hashes](../../tests/evidence/agent-owner-offline-walkthrough-20261125.json).
Reproduction helper: `qa/rc_review/owner_offline_walkthrough.py`; it must run in a
fresh isolated clone with the matched frozen sdist's PTY driver and co-located
`verify_delivery.py` / `recovery_oracle.py`. It accepts no live/model flags and
refuses a reused result root. QA setup must make only the new script directory
readable; do not relax container privileges or reset an attempted task.

Zero source/recipient model invocations, hosted CI, account/access change,
merge/release/deploy or new RC label. This does not establish live task completion,
change the historical 14/20 route matrix or close the independent-human gate.
