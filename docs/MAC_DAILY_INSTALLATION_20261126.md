# Ordinary local Mac installation — 2026-11-26

At the owner's request, the verified **9794bfd / 0.2.0rc1** product is now
installed for ordinary local use in a separate venv outside the repository.
The earlier restricted practice environment and legacy `owl` command are preserved.

To launch, use Finder → **Go to Folder** (`⌘⇧G`), enter `~/Applications`, then
double-click **OWL.command**. No venv activation or VPS is needed.

| Item | Location |
| --- | --- |
| Simple launch | `~/Applications/OWL.command` |
| CLI for this installation | `~/.local/share/owl-daily/bin/owl` |
| Private venv | `~/.local/share/owl-daily/runtime/venv` |
| Configuration and saved transfers | `~/Library/Application Support/OWL/config` |
| Short Russian instructions | `~/Library/Application Support/OWL/Как запустить OWL.txt` |
| Retained bundle and installation receipt | `~/.local/share/owl-daily/` |

This launcher uses the owner's ordinary HOME and native client locations when
discovery/continuation is selected. It sets a separate OWL config directory and
does not use the practice sandbox. Model execution and workspace edits retain
the existing explicit approval prompts. No client credentials, profiles or
practice projects are copied by installation. Shell profiles and the existing
`~/.local/bin/owl` link are unchanged; that old command still starts the earlier
installation. Use the new launcher or its exact CLI path for this version.

The wheel and matching cached encryption dependencies are copied to the private
installation before offline installation. No package index/download is used.
This is a normal wheel install, not editable; the launch scripts and package
imports do not depend on the checkout or temporary QA directories. The venv
uses the already installed CPython3.11.16 arm64 base runtime.

Verification completed:

- All **114 product payload files** equal the accepted wheel, SHA-256
  `c677e6c7b3945aef005840e077212c4fef5570b4b153a76b167f767ca1ad3be1`.
- Both shell launchers pass syntax checks; the installed package imports from
  the private venv when invoked outside the checkout under `python -I`.
- `version`, empty `continue list --json` and `doctor` pass through the actual
  new launcher. The doctor test prepares/verifies synthetic offline formats;
  it does not call any of the named model providers.
- A real PTY process opens the initial wizard and exits with `0`. No native
  discovery, authentication, migration, client or model is invoked by this check.
- **2587 practice files**, including original preparations and store data, match
  the pre-install baseline; the legacy command's symlink target is unchanged.
  The new config has no transfer or imported user project.

[Sanitized installation checks](../tests/evidence/mac-daily-installation-20261126.json).
Private detailed logs/receipt remain local. This adds no product code, live-route
or independent-user acceptance claim; the earlier product suite is not rerun
for this installation-only action. No model calls, hosted CI, access/key changes,
merge, release or deployment were performed.
