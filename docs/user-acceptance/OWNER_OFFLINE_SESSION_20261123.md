# Current owner session — prepared, not started

2026-11-25: the owner delegated the technical walkthrough to the agent. A
[separate-copy walkthrough](AGENT_OFFLINE_WALKTHROUGH_20261125.md) now passes;
this original participant environment remains pristine/stopped and the human
task has not started. Agent results do not count as independent human acceptance.

Scope: **human installation/discovery/migration/saved-task/backup recovery, without
inference**. This is a fresh session for the current frozen product, separate from
the retained 2026-11-17 session. No participant task has started, and no human
usability result is claimed. Actual receiving-agent task completion is outside
this no-model exercise and remains untested by it.

## Artifacts

Product: `fc8a16d4bbfded4ef6cc572892085a65e5ff21b3`, the unchanged latest tested
wheel/sdist. Later documentation/QA commits do not change its product bytes.

- Linux product bundle SHA-256:
  `5d8f879c8a5d265d16802287bf143558e7518f8ba2c162f1f2dd287d6cc8f9c3`.
- Complete participant kit SHA-256:
  `703f07e5f54620b87dd71e2544a6eaa2af0c99668e61b7cddc1c5140e8f3c7d7`
  (7,033,087 bytes).
- Reused genuine practice snapshot SHA-256:
  `22f2b02753e9eea4cc4cafff8841e2477fb1da0c58facd2029cc598dc145551b`.

Local private kit: `dist/owl-owner-offline-20261123.tar.gz`, with its `.sha256`
sidecar. The unpacked kit has `SHA256SUMS`, participant task/feedback, a blank
session record, the exact product bundle, practice snapshot and reviewed setup /
entry scripts. The kit includes QA project/history data and is not a public
release asset or personal-profile import. No credentials or model binaries are
included. Do not publish the raw practice history or private operator logs.

## Environment and preparation checks

A new personal native Linux x86_64/Python3.12.16 container uses the cached pinned
Python image. Network none, zero host mounts, UID/GID 1000, all capabilities
dropped, no-new-privileges, 1 CPU, 1 GiB, 256 PIDs. The entry environment is an
explicit whitelist, with empty personal HOME/native profiles and offline pip.
No native client binary is available; no placeholder pretends to be a real CLI.
Models cannot be reached through this supplied offline environment.

The source is the exact retained unfinished OWL practice-project copy plus its
genuine scoped OpenCode history DB, with original project-path binding preserved.
Only the project and that database are staged; no new source session is generated
and no existing completed recipient workspace is reused. Source files and the
main DB are root-owned/read-only to the participant. The SQLite parent permits
companion files, with sticky/root ownership protecting the main DB. No host
directory or old environment is mounted or modified.

The participant's OWL is **not installed**; no configuration, transfer, backup or
prepared answer has been created in their `/work`. A separate disposable control
container passed: offline installer; all 113 wheel product files byte-identical;
automatic project discovery; readable scoped genuine history; backup → fresh
Gemini saved-task preparation/inspection; source/DB hash preservation; no call
evidence and no client invocation. This is technical setup verification, not a
participant walkthrough or human acceptance.

The actual entry script was tested through a PTY against the **control** container
only. It displayed the task and opened/exited a shell successfully, without
running OWL. The owner container was checked again to be pristine/stopped.
Both new containers are stopped with data retained. Initial historical owner
state and earlier technical environments are unchanged. No model call, hosted
CI, account/access change, merge/release/deploy or new RC label occurred.

## Participant handoff

In the **Personal 2 Linux terminal**, with its existing Docker access:

```sh
sh /tmp/owl-uat-owner-offline-20261123/start.sh
```

This opens only `owl-owner-offline-20261123` and displays the
[short participant task](OFFLINE_TASK_20261123.md). It does not install OWL, run
the wizard or reset data. Entry refuses changed isolation settings. Reopening
preserves existing work. The Linux command is not for the Mac terminal directly.

The task is also `/work/TASK_RU.md`; feedback goes in `/work/FEEDBACK_RU.md`.
Neither contains menu numbers, expected loss answers or the historical task
agreement. Record familiarity/language comfort and any help before interpreting
the result as independent. Do not read evaluator/developer answers beforehand.
Do not send passphrases, keys or history in feedback/chat.

Status: **PREPARED / USER TASK NOT_STARTED**, human usability **NOT_RUN**.
After the owner completes the task, separately collect observations and verify
source preservation and actual preparations. This no-model session cannot close
live-client task-completion or hosted-CI/release gates.

[Sanitized preparation evidence](../../tests/evidence/owner-offline-preparation-20261123.json).
