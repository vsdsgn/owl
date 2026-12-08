# Auto discovery → migration → real Codex and Claude continuation

2026-11-22: **PASS for both scoped installed-wizard trials** on macOS arm64,
Python 3.11.16, Codex CLI 0.153.0 and Claude Code 2.1.323. The unchanged product
wheel is frozen at `d1fbe1ed571f8f71528a90693331ef0ae17fe45d`, SHA-256
`df290b2b1bb3510446eb57a24bb5600085024c6955011ad839c15d2874613351`.
Each fresh installation resolves dependencies offline from the retained wheelhouse;
all 112 installed product payload files match that wheel. No new RC is promoted.

## What actually ran

Two separate git-archive copies of OWL `54b9072` reproduce the previously fixed
pending-workspace integrity and numeric-selection bugs. Each real source client
writes only a regression test file and leaves the implementation unfinished.
The exact follow-up error wording is agreed only in its genuine native conversation,
absent from every source file and the receiving goal. These are new source sessions,
not fabricated history or copies of earlier successful recipient workspaces.

Only the newly created, UUID-selected native session is copied byte for byte into
that trial's isolated discovery HOME. No existing user session or credential file
is selected or copied. Native status probes establish ChatGPT login for Codex and
`claude.ai`/firstParty login for Claude; API keys/provider overrides are excluded
from the child environment. The clients use their existing authorized native login.
This is not a statement about subscription pricing or remaining account quota.

In each separately installed PTY wizard, the source answer is **auto**, followed by
the detected project's number. No source directory is typed. Both Codex and Claude
recipient contexts are migrated and verified with one hidden passphrase pair; the
selected receiver then starts a fresh session on the prepared working copy.
The recorded terminal selection is checked against the installed catalog's exact
project path and native source-client provenance.

| Trial | Unchanged source regressions in receiver | Independent history-only cases | Exact visible messages |
| --- | ---: | ---: | ---: |
| Codex → Claude | 2 PASS | 3 PASS | 6 |
| Claude → Codex | 13 PASS | 10 PASS | 3 |

Each source suite fails before handoff and passes afterward. Each receiver changes
exactly one existing implementation file and adds none. Original project and
original/copied native-history hashes stay unchanged. The test files are identical
before and after continuation. Exact historical wording, count/privacy behavior
and preservation are checked independently of the source-generated tests.

An oracle importing no OWL modules independently decrypts the sealed backups using
AES-GCM/Scrypt, checks ZIP CRC and SHA-256 inventories, and compares the exact
visible messages across both recipient copies and continuation. Both reports have
0600 permissions and contain the actual continuation workspace path. Native
receipts retain `task_completion_independently_verified=false`; the separate tests
and oracles establish these results. A second offline verification of both retained
attempts passes without invoking either client. “Offline” here means no network
operation in the checker; this macOS host was not disconnected from the network.

There were two new source CLI invocations and two recipient CLI invocations, with
no model replay. Existing native auth/cache maintenance is owned by the clients;
unchanged source hashes do not claim entire vendor profiles are immutable.
Hosted CI, paid API-key routes, Asya and corporate data were not used.

## Changes and checks

No product defect was reproduced, so the working product was not rewritten.
The shared QA catalog/transcript checker now accepts the expected native client
instead of assuming OpenCode. The existing real-OWL runner supports `--auto-source`,
frozen local `--wheel`/`--wheelhouse` installation and a full saved-output `check`
phase. Its check phase never installs or invokes a client/model; a fresh attempt
directory prevents overwriting or replaying a previous handoff. Automatic source
selection cannot accidentally regenerate a source session.

Six new regressions cover both recipient choices without a source-folder prompt,
unique path/client provenance, CRLF/LF saved proof and wrong/manual selection,
source-regeneration refusal, and saved verification without live consent or native
handoff, plus compatibility with legacy decision-only evidence.
**39 targeted tests PASS**. Full local source-checkout suite:
**909 tests OK, 23 skipped**. No new Linux or extracted-sdist suite is claimed.

Reproduction requires an authorized native account route, the secure extra, a
fresh source and frozen local delivery. `--live` authorizes native model use; it
must not be used with a paid API route under the current owner's restriction.

```sh
python3 tests/qa_real_owl_handoff.py --live --direction codex-claude --phase source
python3 tests/qa_real_owl_handoff.py --live --direction codex-claude --phase handoff \
  --auto-source --evidence-root /private/new-source-root --attempt fresh-auto \
  --wheel /private/bundle/open_work_ledger_bootstrap-0.2.0rc1-py3-none-any.whl \
  --wheelhouse /private/bundle/wheelhouse
python3 tests/qa_real_owl_handoff.py --direction codex-claude --phase check \
  --evidence-root /private/new-source-root --attempt fresh-auto
```

Use `claude-codex` for the other independent source/trial. If an invocation fails or
is uncertain, preserve its evidence; inspect/check saved output before considering
another explicit attempt. The two bug fixes already exist in the current product;
edits made to these old practice copies are not new implementation changes to merge.

[Sanitized evidence and log hashes](../tests/evidence/auto-project-real-codex-claude-20261122.json).
Raw native history, account output, paths and passphrase stay in private QA storage.
This is agent-operated technical acceptance, not unfamiliar-human usability or
native session identity/tool-state restoration. Distinct direction coverage remains
14/20; other platforms, source layouts, versions/auth routes and the human release
gate remain unverified.
