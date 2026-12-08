# Gemini CLI, OpenCode and Hermes CLI → Claude Code (2026-11-16)

All three genuine native source tasks passed **Migrate and continue** in a clean
installed terminal wizard with real Claude Code **2.1.323** as recipient. Each
Claude task completed on its first attempt. No synthetic native store or fake
recipient process was used for this acceptance.

| Source | Visible messages imported | Source regression tests after continuation | Independent history checks | Changed recipient files |
| --- | --- | --- | --- | --- |
| Gemini CLI | 3 | 6 passed, unchanged tests | 3 passed | implementation only |
| OpenCode | 2 | 3 passed, one assertion corrected | 3 passed | implementation and regression test |
| Hermes CLI | 2 | 3 passed, unchanged tests | 3 passed | implementation only |

## Real task and preserved sources

The three unfinished projects and actual native histories from the
[reverse Codex acceptance](REAL_THREE_CLIENTS_TO_CODEX_ACCEPTANCE.md) still matched
their recorded hashes. Reusing them required **zero new source model calls**.
Each source had independently inspected the real OWL pending-workspace integrity
bug and written failing tests on isolated revision
`54b907237518d1a2406a5018f7fc915edf0c5656`, stopping before implementation.
These remain unfinished source copies, even though the mainline guard was fixed
earlier. No duplicate recipient implementation was integrated into OWL.

The exact error wording and privacy agreement existed only in those native
conversations, absent from every source file and the receiving goal. All three
Claude continuations recovered it from transferred visible history. Independently
executed cases checked changed/added/mixed counts, the exact agreed message,
omission of private paths and preservation of user edits: **nine cases passed**.

OpenCode's original test incorrectly expected `public_cli.main` to propagate
`ValueError`. Claude changed it to assert exit code 2, retained
`model.assert_not_called()`, and added assertions that no model evidence appeared
and the user's edits remained intact. Gemini/Hermes source regressions were
byte-identical in their recipient workspaces. Tests were reviewed for weakening;
the independent historical criteria remained separate from generated tests.

## Installed flow and isolation

Each direction used its own `install.sh`/venv, clean OWL HOME/configuration, and
actual installed `owl` over a PTY. Menu 6 selected the existing one-project source
library, recipients 1,2, one private backup-passphrase pair, **Claude** as the
continuation target, and explicit model/edit consent. No new files were approved
or added. After coding, installed OWL reverified the encrypted backup, both
recipient contexts and the continuation workspace with one imported native history.
Passwords were not echoed. Installed execution-module hashes match the final
checkout's product modules.

Source project and native journal/database hashes stayed unchanged. All 33 retained
prior Codex/source artifacts matched their recorded hashes. New attempt roots are separate from both source
stores and previous installed migrations. Claude uses personal native OAuth via
`OWL_CLAUDE_AUTH_HOME`; that does not change OWL's isolated source-discovery HOME.
No credentials are copied, and no ambient API/gateway keys are forwarded by QA.
Claude runs with the existing restricted file-tool/safe-mode/MCP controls,
12-turn ceiling and 150-second overall timeout. No shell/browser tools, corporate
sources or Asya resources were selected.

## Changes and reproduction

No new defect in the product migration/continuation path was found in these three
runs. The QA runner had hardcoded Codex and used one output directory per source,
preventing a second recipient without overwriting or conflicting with evidence.
It now accepts `--target codex|claude`, explicit personal Claude locations and
bounded `--attempt` names. Reusing an attempt fails before install/model calls;
mismatched source revisions and symlinked attempt parents are rejected.

```sh
# Reuse a preserved, hash-matching source root:
python3 tests/qa_reverse_clients.py --live --source gemini --target claude \
  --phase handoff --evidence-root /private/gemini-source-root --attempt first
# Repeat with the matching --source opencode / hermes and their own source roots.
```

If no source is retained, first use `--phase source --live --source <client>` to
create an actual native task as described in the prior acceptance. New receiving
artifacts live at `<source-root>/handoffs/<target>-<attempt>/`; older Codex evidence
remains at its original paths. Repeating a used label is denied, even if setup or
a model call failed. A deliberately new attempt requires a new label; no automatic
retry or evidence deletion occurs.

`--claude-auth-home` selects the personal native auth home; optionally use
`--claude-config-dir` for an explicitly selected alternate native profile.
`--target` defaults to Codex and `--attempt` to `first`. All phases require
`--live` before installing or invoking native models.

Four new offline tests cover retained evidence/repeat denial, unsafe attempt paths,
separation of auth/source environment and rejection of the wrong source revision.
Existing routing coverage now tests both Codex and Claude. The full local suite
passed **769 tests (22 skipped)**, and `git diff --check` passed.

Three receiving native task invocations occurred, each potentially containing
multiple provider requests; dollar costs were unavailable. Additional verification
made no model calls. See [unsigned results and hashes](../tests/evidence/real-three-clients-to-claude-20261116.json).
These are new Claude sessions using supported visible context, not restoration of
source native IDs, tools, hidden reasoning, credentials, MCP state or automations.
This is local real-client acceptance, not an independent external-user trial.
