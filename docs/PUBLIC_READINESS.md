# Public OWL source preview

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

## Acceptance status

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
open. This is not a tagged stable release. Later documentation commits do not
change the runtime/installer accepted at d09790d.

## Immediate recovery priority

For employees with different data availability, use the
[Claude account guide](CLAUDE_ACCOUNT_RECOVERY.md). Inventory/preservation of supplied resource bytes is now available separately.
Recovery of inaccessible data, complete artifact version state/runtime, project
knowledge/uploads/settings recreation and native import into another web account
remain incomplete. Preserve originals and show omissions;
file delivery alone must not be called full account restoration.
