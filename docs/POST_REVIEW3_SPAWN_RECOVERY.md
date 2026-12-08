# Prepared-task recovery after OS launch refusal

Status: **locally verified development patch after review3**, 2026-11-16.
The last real model/task acceptance remains the frozen `0.2.0rc1-review3`
delivery (`f8465bc`). This patch is not a new live acceptance, release or deploy.
It continues the existing repository/branch and PR #41.

## Checkout audit and selected blocker

The starting checkout was clean at `c8a8bb2`, branch `codex/owl-0.2.0-rc1`.
README, GOAL, beta readiness and both RC reports matched the recorded review3
baseline. Review3 artifacts/evidence are preserved. No other active task was
identified on this checkout; no project/thread/worktree duplicate was created.

The Linux report already recorded a real pre-execution `E2BIG` failure: the native
client never started, but the existing `evidence` marker made menu 7 refuse the
saved preparation. The large-policy fix prevents that particular common trigger;
an invalid/missing/non-executable native installation could still cause the same
unrecoverable state. An independently installed, unchanged review3 reproduces
this blocker with a real OS `ENOEXEC` and an exclusive test PATH, without a model.

## Resulting behavior

The shared process runner distinguishes known exec errors (`E2BIG`, `ENOEXEC`,
`ENOENT`, `ENOTDIR`, `EACCES`) raised by `Popen` construction **and attributed to
the requested executable**. Unknown constructor errors, errors referring to
another file, wait/cleanup errors, timeouts and executed processes stay outside
this classification.

On a proven exec refusal, OWL closes its logs and retains the complete private
diagnostic directory at `setup-failure-*/evidence` inside the preparation. Its
0600 receipt records `native_process_started=false`,
`provider_call_attempted=false`, OS errno and source archive hash. Command
arguments, environment and raw private OS error messages are not displayed.
The CLI returns `NATIVE_CLIENT_SETUP_REQUIRED`/exit code 2, prints the diagnostic
location and the menu-7 recovery command instead of escaping to the main menu
with a raw exception.

After the user repairs native setup, **7. Run prepared task** rechecks the same
archive/workspace and requests fresh model/edit/new-file approvals. It does not
repeat migration, goal selection, backup creation or password entry. Declining
remains read-only. Success then creates the usual `evidence` marker and cannot be
replayed through pending recovery.

The marker is moved only while handling the classified local failure. Pending
inspection never trusts an editable receipt to unlock an existing marker.
If retaining diagnostics fails, the canonical marker stays closed. Old historical
attempts are not automatically reclassified or unlocked, even if their logs look
empty. No source, native store, backup or previous diagnostic is deleted.

## Verification and exact limits

Frozen development source: `b003f67` (full hash in the evidence manifest). Only
three product modules differ from review3: process launching, continuation outcome
handling and wizard guidance. No runtime dependency or technology was added.

| Check | Result |
| --- | --- |
| Full extracted-sdist suite, macOS/Python3.11 | 847 tests OK, 23 skipped |
| Full extracted-sdist suite, Linux arm64/Python3.11 | 847 tests OK, 26 skipped |
| sdist → wheel reproduction | Identical SHA-256 |
| Installed Linux artifact, update, migration, real OS exec refusal → menu 7 | PASS; four recipient contexts, three independent fixture task cases |
| Same installed artifact, independent old/current process probe | Old preparation blocked; new preparation recoverable; completed call remains blocked |
| Real Linux E2BIG → actual OpenCode 1.19.5 `--version` after clearing the bad environment | PASS; no inference |
| Source/backup/history and failed-launch diagnostics | Preserved; hashes checked across recovery |
| Current product payload | 110 installed files match the exact development wheel |

Linux checks run as UID1000 in a fresh container with **network none**, no host
mounts, all capabilities dropped and no-new-privileges. Public dependency wheels
are reused from review3; no native credentials or personal profiles are supplied.
Mac's additional skip is the Linux-only real E2BIG case; the other 22 skips are
existing explicit legacy opt-ins. Linux has those 22 plus four optional-age cases.

The continuation after repairing the test executable is a **deterministic local
process fixture**, not an LLM. Its `NATIVE_AGENT_RESPONDED` receipt is workflow
evidence only. Genuine OpenCode is exercised here solely for launch/version
behavior. No new real task route is claimed; coverage remains 14/20 and external
unfamiliar-user acceptance remains open.

### Discarded probes and QA corrections

Two initial PTY probes lacked an exclusive fake-client PATH. OS executable search
can continue after an invalid file, so these probes could reach installed OpenCode.
They timed out without a captured response; provider activity was not verified.
The launcher supplied no personal credentials and selected `opencode/beam-free`.
These probes are not accepted as offline or model evidence. The fixture PATH is
now exclusive; a regression places a second marker-writing client on the original
PATH and proves it cannot run. Recovery fault injection is rejected with `--live`.

The first sandboxed Mac suite had eight localhost-bind permission errors. A
loopback-enabled rerun exposed a PTY EOF/child-exit cleanup race. QA now gives an
already-ending child a short reap grace and preserves its transcript even if
cleanup fails. The final full suites above pass; prior failures are not counted.

## Reproduce without model APIs

The pinned development artifacts are local, ignored files under
`dist/owl-post-review3-spawn-recovery-final`, not a newly promoted RC. The version
remains unpublished `0.2.0rc1`; use manifest commit/hash to distinguish builds.
The directory has no dependency wheelhouse. On a matching system use review3's
matching wheelhouse or explicitly provide installed secure dependencies.

```sh
python tests/qa_clean_migrate_continue.py \
  --repo /private/development-artifact \
  --wheel /private/development-artifact/open_work_ledger_bootstrap-0.2.0rc1-py3-none-any.whl \
  --wheelhouse /private/platform-matching-review3/wheelhouse \
  --test-update --recover-spawn-failure
```

The source regressions are `test_native_spawn_recovery.py`,
`test_clean_migrate_continue.py` and `test_linux_artifact_acceptance.py`. They cover
actual exec refusal, Linux per-string limits, repeated diagnostics, fresh approval,
decline, immutable backups, terminal errors and strict rejection of ambiguous or
already executed attempts. [Sanitized evidence, manifest and hashes](../tests/evidence/post-review3-spawn-recovery-20261116.json)
separate these offline checks from the preserved real RC acceptance.

Hosted CI stays deferred; no workflow was dispatched. Main merge, release, deploy,
access/secret changes and paid API tests were not performed. Owner action is still
needed for unfamiliar-user/loss acceptance, resuming hosted CI, and any later
merge/release decision. New paid API work requires a separately agreed budget.
