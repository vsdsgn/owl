# Public OWL source preview

The `desktop-files` wizard path saves files already written by Claude Desktop
or Cowork into a verified private kit. A clean installed run on Mac copied an
owner-selected personal JSON downloaded from Claude byte for byte and disclosed
six unresolved references. Synthetic folder and standalone-file checks also
passed. See [Desktop files acceptance](CLAUDE_DESKTOP_FILES_ACCEPTANCE_20261209.md).

The `claude-log` wizard path passed a local recovery run on a previously recorded
personal Claude Code session and restored project base. Three messages and 374
project files were independently checked. No cloud ZIP or model call was needed.
See [local recovery acceptance](LOCAL_CLAUDE_CODE_RECOVERY_20261209.md).

The free wizard can find downloaded Claude history exports in `~/Downloads`
when the user chooses the export source. The installed public-source run passed
on a synthetic export. Real personal export acceptance is still pending.
See [download discovery and validation](CLAUDE_DOWNLOAD_DISCOVERY_20261209.md).

This repository starts with reviewed source and fresh Git history. The original
engineering repository and its personal Git/workflow metadata remain private.
No original Git refs, credentials, user state, sessions, ignored QA output or
workflow secrets are included. GitHub Actions are disabled; no workflows ship here.

## Core scope

- Free local project discovery/transfer, integrity and recorded-loss reports,
  encrypted backup/recovery and saved-task preparation.
- A direct free wizard input for an already downloaded supported Claude export,
  preserving chat text/basic project metadata as local references. No API key.
- Native receiving clients and optional provider calls require separate setup
  and consent. A new Claude web account is not a Claude Code CLI workspace.

- Explicit resource inventory/preservation from supplied exports and local copies,
  including binary documents and historical snapshots, with missing/link-only/
  ambiguous reporting. A separate plaintext kit; no accounts or URLs accessed.
  [Scope and limits](RESOURCE_INVENTORY.md).

## Linked project/history/resource acceptance — 2026-12-09

Public runtime **742968d**: 1095 tests OK (23 skipped), 11 gates in both
checkouts. All 116 modules match a clean offline installed package. Actual
export+downloaded-resources PTY wizard and installed verify-local pass; independent
oracle checks two project histories, three original file rows, one historical
snapshot and missing/conflicting/unknown/unassigned resources. **Synthetic inputs
only**; no new native/human/account acceptance. No model or hosted CI.
[Reproduction, evidence and limits](LINKED_RESOURCE_ACCEPTANCE_20261209.md).

## Latest resource acceptance

Published runtime **1432f26**: 1080 tests OK (23 skipped), 11 gates in both
checkouts. Fresh offline install from anonymously fetched public source: all
115 modules match; installed multi-source resource CLI and actual terminal wizard
pass with OS network/external-exec/outside-file denial. Independent oracle checks
8 original file rows and 2 historical/derived snapshots. **Synthetic data only**,
no genuine corporate/provider-export schema acceptance or new native continuation.
[Evidence, reproduction and limits](RESOURCE_INVENTORY_ACCEPTANCE_20261208.md).

## Earlier transfer acceptance

Anonymous clone and clean online/no-cache source installation pass on macOS
arm64 / CPython 3.11.16. Three actual installed PTY flows pass without keys/models:
auto → Claude saved task, auto → Gemini saved task and a direct Claude-export
reference transfer. Both project runs preserve two genuine retained OpenCode
messages; the cloud case is a synthetic schema fixture, not corporate acceptance.
Independent crypto/archive/history checks and OS denial probes pass. All 114
installed Python modules match tested public source d09790d.

**1048 public-checkout tests OK, 23 skipped; 11 gates PASS.** See
[acceptance and limitations](PUBLIC_ACCEPTANCE.md) and
[sanitized evidence](../tests/evidence/public-delivery-20261208.json). The initial
two CI-profile test errors were fixed by asserting workflow omission; no tests
were newly skipped. No models or hosted CI ran, and Actions remain disabled.
Independent human usability and broader current-platform/client coverage remain
open. This is not a tagged stable release. The earlier checks remain scoped to d09790d; the new resource acceptance is
separately recorded above.

## Immediate recovery priority

For employees with different data availability, use the
[Claude account guide](CLAUDE_ACCOUNT_RECOVERY.md). Inventory/preservation of supplied resource bytes is now available separately.
Recovery of inaccessible data, complete artifact version state/runtime, project
knowledge/uploads/settings recreation and native import into another web account
remain incomplete. Preserve originals and show omissions;
file delivery alone must not be called full account restoration.
