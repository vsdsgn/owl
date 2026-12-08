# Resource inventory acceptance — 2026-12-08

Tested public source: **1432f261369fba1c0b4ea25cd143c7d0bf939a55**,
[vsdsgn/owl](https://github.com/vsdsgn/owl). This extends the earlier
[public delivery](PUBLIC_ACCEPTANCE.md); earlier acceptance remains scoped to
its own commit and fixtures.

## Implementation

`owl resources preview/save/verify` and first-screen **r** preserve available
resource bytes from explicit exports/local copies. No per-file selection or
provider account is required. Reports distinguish verified local associations,
name-only candidates, conflicting bytes, absent files, remote-only links and
historical/derived snapshots. All reports keep account completeness UNKNOWN.
See [user guide and limits](RESOURCE_INVENTORY.md).

The existing project/conversation migration and encrypted archive formats were
not replaced. Resource kits are separate plaintext, owner-only, inert copies.
No URL download, account access, native database decoder, tool replay, artifact
runtime or native web-account import was added. Unknown schemas and omitted
resources cannot be reconstructed. Historical patches remain unapplied data.

## Checks actually performed

- **1080 tests OK, 23 skipped; 11 release gates PASS** in both engineering and
  anonymously updated public checkouts. 32 new focused resource tests; no added
  test skips. Tests cover links/path scope, credentials, ZIP hazards, resource
  matching, byte preservation, snapshot distinction, source drift, kit integrity,
  CLI subprocesses and wizard consent. Existing transfer tests still pass.
- Public code fetched from GitHub with an empty dedicated HOME, no global/system
  Git configuration, credentials, askpass or interactive authentication.
- Fresh default-path installation into another empty HOME/venv, using cached
  platform-matching wheels and isolated source build (**offline**, not a new
  online dependency-resolution acceptance). macOS arm64 / CPython 3.11.16;
  all **115 installed Python modules** match the published checkout.
- Actual installed multi-source CLI preview → save → verify and real terminal
  wizard **r** run pass. Inputs are **synthetic provider-shaped exports/local
  files only**, labeled Claude, ChatGPT, Codex, Cursor, Gemini and generic. PDF,
  image and Office fixtures test bytes, not document rendering or vendor export
  compatibility.
- Independent stdlib JSON/ZIP/SHA oracle compares **8 original file rows
  byte-for-byte**, verifies **2 historical/derived snapshots**, private file
  permissions and report coverage. It does not import OWL's resource verifier.
  The installed wizard's separately saved kit also passes product verification.
- OS probes demonstrate network, unrelated external-exec and an outside-input
  sentinel read denied during installed CLI/wizard use. Sandbox rules permit
  literal ancestor directory handles needed by O_NOFOLLOW, without granting
  descendant file contents. Source fixture bytes remain unchanged. A modified
  kit payload is rejected; restoring that test-owned copy re-verifies.
- First test-only attempts retained privately: one incorrect expected revision
  was rejected before installation, then the initial sandbox profile refused
  ancestor directory opens. The QA policy was corrected; outside-file denial
  remains demonstrated. Neither is recorded as a successful product run.
- Default-rule Gitleaks source scan finds no secrets. No corporate data, keys,
  accounts, models, paid APIs or hosted CI are used. Actions stay disabled;
  there is no release/tag or promotion of the private engineering main branch.

## Reproduce the installed check

On macOS with a Python 3.11+ and a suitable local wheel cache:

```sh
python qa/rc_review/resource_inventory_acceptance.py \
  --checkout /path/to/anonymous-public-checkout \
  --root /path/to/new-empty-verifier-directory \
  --wheelhouse /path/to/platform-matching-wheels \
  --expected-commit 1432f261369fba1c0b4ea25cd143c7d0bf939a55
```

The driver creates only synthetic inputs and a fresh private runtime. It refuses
an existing output directory or wrong revision. Installed execution runs inside
a macOS sandbox. Use resourcectl where required by the host resource policy.
Raw logs and fixture kits stay outside Git; only
[sanitized evidence](../tests/evidence/resource-inventory-20261208.json) is public.

## Still unverified or unavailable

No real corporate/blocked account or broader genuine provider-export schema
acceptance, independent human usability, new native Linux acceptance or receiving
model continuation is claimed. The native route matrix remains 14/20; this does
not supersede the earlier failed native large-history edit. No complete account,
final artifact version/runtime, inaccessible attachment or source-native session
is restored. Per-project resource handoffs and integration of every resource type
into conversation archives remain future work. Keep complete original exports.
