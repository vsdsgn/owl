# Clean installed wizard: Codex and Claude Code (2026-11-15)

The complete **Migrate and continue** flow passed with real Codex CLI 0.153.0 and
Claude Code 2.1.323. Claude's authenticated follow-up used personal `claude.ai` OAuth,
implemented the history-only requirement and passed three independent checks.
The earlier blocked attempt remains recorded as historical evidence. No alternate
provider or borrowed credentials were used.

## What ran

Each target used a separate `install.sh` installation in an empty private directory,
an installed venv package, a synthetic source HOME and the actual `owl` executable
driven over a PTY. Two projects were migrated to both Codex and Claude Code (four
recipient contexts), with encrypted backups and one passphrase pair. The second
project was selected for continuation. Its randomly generated ticket format existed
only in synthetic Codex visible history, never in the goal or original source.

Codex read the transferred context and implemented existing `tickets.py`. An
independent Python process checked outputs for 0, 2 and 17; all three passed.
Exactly one existing file changed and no file was added. The installed OWL package
reverified the backup library and all four recipient copies after the task. Original
project/history hashes stayed unchanged; neither password nor history marker was
echoed in the wizard. A successful native receipt alone is not the independent test.

In the earlier unauthenticated run, Claude's native `auth status` rejected the call.
The wizard returned exit code 2 with
`NEEDS_NATIVE_CLI_LOGIN`; the encrypted backups, four recipient copies and prepared
continuation workspace all still verified. No agent evidence directory was created,
and no model call or implementation check was attempted. The QA runner records
`BLOCKED`, not `PASS`, when explicitly asked to preserve an auth-blocked result.

After the owner confirmed personal login, the authenticated clean-install run
passed the same full PTY path. Real Claude changed only `tickets.py`, adding no
files. Independent outputs for 0, 2 and 17 matched the randomized format that
existed only in transferred history. The installed package reverified all four
recipient contexts and encrypted backups; source and original history hashes
stayed unchanged. The password was entered only once with confirmation, and neither
password nor history content appeared in terminal output.

[Local unsigned results and artifact hashes](../tests/evidence/clean-codex-claude-wizard-20261115.json).
These are synthetic-project tests on installed clients, not independent external-user
acceptance, arbitrary native-session restoration or proof of every model/task pair.

## Reproduce

Use a Python with the project's secure extra available:

```sh
python3 tests/qa_clean_migrate_continue.py --live --agent codex
python3 tests/qa_clean_migrate_continue.py --live --agent claude
# Explicitly retain an honest BLOCKED result if personal native login is absent:
python3 tests/qa_clean_migrate_continue.py --live --agent claude --allow-auth-blocked
```

Native personal login must already be configured using `codex login` / `claude auth
login`. `--codex-home` and `--claude-auth-home` capture the caller's personal native
locations before source HOME isolation. `--claude-config-dir` is set only if an
alternate native profile was explicitly selected. OWL does not read or copy
credential files. The native client reads its own credential store and may
maintain its own auth/cache state there. This is not a claim that those vendor
directories are immutable. Source discovery still uses only synthetic HOME.

Codex ignores user config/rules, disables apps/plugins, uses `--ephemeral` and a fresh
workspace sandbox. Claude uses restricted/safe mode, strict MCP configuration, no
session persistence and only file tools. No user project, corporate source or Asya
configuration is selected. The runner retains private temporary evidence paths.
`--live` authorizes real native model usage; costs were not supplied. Default mode
uses only a deterministic OpenCode fixture and cannot launch other real clients.

## Fix and regression coverage

The QA verifier inherited the caller's current directory, allowing a checkout's
package to shadow the installed package during re-verification. It now runs from
the isolated fixture directory and asserts the imported module belongs to the
installed venv. Both retained client artifacts were reverified with this check,
without additional model calls. The PTY regression uses a deliberately failing
shadow package in the caller's directory to catch a recurrence.

The audit found that Codex/Claude used `subprocess.run` timeout cleanup, which kills
only the direct process. Wrapper descendants could survive a timeout. All five
targets now reuse OWL's existing process-group launcher. A real subprocess regression
spawns a child that ignores SIGTERM and would write a delayed marker; timeout kills
the group and the marker never appears. No new dependency was added.

The successful Codex model run preceded that launcher change. Evidence records its
actual installed module hash; it does not claim a second paid run of the final
launcher. The launcher change is checked with real local processes and the existing
native continuation tests. Additional PTY tests cover both native login failures,
nonzero exit status, preserved/reverified transfers and zero model invocations.
Selection, existing-file prompts and native-auth/source-HOME separation are covered
offline. Reproduction requires personal native login and a fresh invocation of the
command above.

## Personal Claude OAuth isolation fix

The real authenticated run exposed two assumptions that offline auth fixtures
could not check. In this installed Claude version, forcing `CLAUDE_CONFIG_DIR` even
to the default `.claude` directory prevented detection of the existing native login.
Dropping `USER` also prevented the macOS Keychain lookup. Status-only probes
confirmed the working combination without printing account or credential data.

`OWL_CLAUDE_AUTH_HOME` now selects HOME only for the Claude child, preserving USER
and LOGNAME and an explicitly selected alternate profile. OWL's source/session
discovery HOME remains synthetic. Auth status and model execution receive the same
minimal child environment. Ambient API keys, API base URLs, gateway/model overrides
and other client variables are excluded in this personal OAuth mode. Restricted,
safe, strict-MCP and no-session-persistence flags remain enabled. No auth files are
copied, inspected or symlinked; existing non-opt-in native environments retain their
previous behavior. Five regressions cover identity/profile selection, excluded
overrides, missing-home failure, suppressed auth output and identical preflight/run
environments. Two zero-inference failed isolation attempts are retained in evidence.

Validation: the authenticated follow-up's complete local suite passed 701 tests
(22 skipped), including five new personal-OAuth regressions, with permission
for its loopback HTTP fixtures. The sandbox-only attempt failed eight socket-bind
checks before that permitted rerun. All six final PTY tests, four focused native
wizard/launcher tests and sixteen existing native continuation tests passed.
`git diff --check` passed.
