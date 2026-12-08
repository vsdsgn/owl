# Automatic discovery → migration → real OpenCode continuation

2026-11-18: **PASS for this scoped real-client scenario**. The installed frozen
product is **d1fbe1ed571f8f71528a90693331ef0ae17fe45d**, wheel SHA-256
`df290b2b1bb3510446eb57a24bb5600085024c6955011ad839c15d2874613351`.
This follows the earlier [discovery acceptance](PROJECT_DISCOVERY.md), which stopped
at saved preparation because no receiving CLI was installed. That earlier result
remains historical; this trial adds a new actual receiving-client invocation.

## Environment and path exercised

A fresh ordinary-user container runs native Linux x86_64 / Python3.12.16, without
QEMU. The CPU/process guard passes. Capabilities are dropped, no-new-privileges
is enabled, resources are bounded and there are no host directory mounts. The
owner's prepared environment, earlier attempts and original sources are retained.
No personal HOME, native credential store or corporate data is connected.

The source is an unchanged copy of the preserved genuine OpenCode 1.19.5 history
and unfinished task on original OWL RC1 `9a6c97d`. It is not a new synthetic chat
or a rerun of the source model. The four task regressions were supplied by the
operator during the original source preparation; they are not attributed to the
source client. Source/project and main database hashes remain unchanged.

1. Install the fixed wheel with matching local Linux dependencies and verify all
   **112 installed product files** against its payload.
2. Run installed `owl projects --json` in an isolated source profile. The genuine
   project is uniquely discovered from OpenCode metadata.
3. Start the installed PTY wizard, choose **auto**, choose its detected project
   number and Gemini/OpenCode recipient contexts, then choose OpenCode continuation.
   No source directory is entered. The receiving goal omits the required exact
   history-only agreement.
4. Show omissions before consent, enter one hidden throwaway passphrase pair,
   verify the migration, prepare the task and invoke a **fresh real OpenCode**.
5. Verify the task independently, then disconnect the container network and
   reverify the retained result without another model invocation.

Only OpenCode is invoked; Gemini is a static recipient context. This is an
agent-operated scripted technical trial, not independent human usability acceptance.

## Free-route guard and results

Before the handoff, the actual CLI reports **1.19.5** and advertises
`opencode/beam-free` as active with zero input/output/cache prices. A session-only
launcher permits only that model and checks the catalog again before native run;
unknown, missing, inactive, ambiguous or priced catalog entries cannot authorize
fallback to a different model. Native profiles are isolated and uncredentialed.
This catalog record is not a billing receipt. No paid route is used.

There is **one new recipient CLI invocation**. A native SDK can make multiple
internal provider requests within one invocation; no per-request billing claim
is made. The source invocation is preserved earlier evidence, not repeated here.

| Check | Result |
| --- | --- |
| Auto choice and discovered project number, no manual source prompt | PASS |
| Actual OpenCode task edit | One implementation file changed, no files added |
| Unchanged task tests | **4 PASS** |
| Independent installed-product contract oracle | **12 cases PASS** |
| Independent recipient-project contract oracle | **12 cases PASS** |
| AES-GCM/Scrypt/ZIP/CRC/SHA-256/history oracle, importing no OWL modules | PASS: two copies and two exact visible messages, also matching continuation |
| History-only acceptance condition | PASS: absent from goal/original source; carried in context and implemented exactly |
| Original source/main native database hashes | Unchanged |
| Saved report | 0600; actual edit workspace recorded; no passphrase echo |
| Known CI-folder omission before consent | Disclosed |
| Offline re-verification after network disconnect | PASS; no model retry |

The recipient changes only `workledger/native_continuation.py` inside the isolated
old practice project. The current OWL product already contains the corresponding
integrity fix; that practice edit is not another product implementation change.
The native receipt deliberately retains `task_completion_independently_verified=false`;
the separately executed tests and oracles establish the scoped acceptance.

## Reproduced checker problem and regressions

The first live handoff completed, but its new transcript check expected raw CRLF
after reading the file through `Path.read_text()`, which normalizes newlines to LF.
This was a **QA verification defect**, not a failed/uncertain native invocation.
The output and receipt were retained. The checker now uses logical lines and
requires both the explicit `auto` choice and the matching detected project number,
while rejecting a manual-source prompt. The saved result was verified after the
fix with no replay of the model. Handoff helper: `3b751ca`; fixed verifier: `2071bc2`.

The existing `qa/rc_review/linux_acceptance.py` now supports `--auto-source` for
handoff/verify. It checks the installed catalog, selects the known genuine source,
retains catalog/preflight evidence and refuses ambiguous bindings. `--live` is
still mandatory for handoff. The flag cannot regenerate a source session, and
an existing recipient attempt remains non-replayable.

**10 new regressions** cover all four prices, absent/inactive/boolean/ambiguous
catalog data, metadata-only refusal, correct auto/manual plans, unique source
binding, explicit live consent, accidental source regeneration and CRLF/LF proof
including wrong/manual selection. All **24 guard tests pass** on macOS and on
native Linux after disconnecting its network.

Full local source-checkout suite in a fresh macOS arm64/Python3.11.16 venv:
**903 tests OK, 23 skipped**. The old temporary Python path had lost its secure
dependency; the initial incomplete run is not acceptance. A new isolated venv was
created and the declared secure extra restored from retained matching wheels,
without overriding the managed base Python. No full Linux/extracted-sdist suite
is claimed for this follow-up; the product wheel has not changed.

## Reproduction and limits

Use a new disposable Linux environment, a fixed delivery and a preserved scoped
source-state/project/database copy. Retain the source's original path layout in
that environment. Provide the actual client through the guarded anonymous free
route. Use a new attempt label; do not retry an uncertain invocation.

```sh
python3 qa/rc_review/linux_acceptance.py --live --auto-source --phase handoff \
  --root /private/isolated-source-state --attempt new-auto-trial \
  --delivery /private/fixed-delivery --original-sdist /private/original-rc1.tar.gz \
  --pty-driver /private/source/tests/qa_clean_migrate_continue.py
```

After disconnecting network, use the same arguments with **`--phase verify` and
without `--live`**. That phase reads retained evidence and runs the independent
checks; it starts no client/model.

[Sanitized evidence and log hashes](../tests/evidence/auto-project-real-opencode-20261118.json).
Raw history, passphrase, source database and native output remain private in QA
storage. The container is stopped after checks with all data retained.

This is fresh-session context continuation, not native session restoration. It
adds no distinct cross-client direction; coverage remains **14/20**. Other client
versions/auth routes, source layouts, broad platform acceptance and independent
human comprehension remain open. Hosted CI, paid APIs, merge/release/deploy and
account-access changes were not performed; no new RC/release is promoted.
