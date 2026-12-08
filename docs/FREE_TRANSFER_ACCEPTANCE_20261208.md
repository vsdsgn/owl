# Free installation and first transfer — 2026-12-08

**Technical core workflow PASS; anonymous GitHub distribution BLOCKED.**
The repository is private. A clone with a new HOME, system/global Git config
disabled, no credentials and terminal prompts disabled failed with exit 128
requesting a GitHub username. The connected repository metadata independently
confirmed `visibility: private`. No access/visibility setting was changed. The
owner must authorize publication before anyone can install anonymously.

## Implemented

- Installer ee6bbe9 checks Python 3.11+/venv/ensurepip before creating directories,
  reports actionable prerequisite failures and adds `--help` / `--start`.
  Starting still uses its own installed executable if an unrelated `owl`
  command already exists; that command is preserved. No shell profile is edited.
- Wizard 452117c starts with Enter for **free offline transfer**, Advanced and
  Exit. Numbered legacy actions remain compatible; Advanced displays them.
  `owl migrate --offline` selects the same flow and rejects `--continue-task`.
- Enter defaults to local-store project discovery. Empty discovery immediately
  falls back to an exact folder; an empty explicit path is refused. Select one
  recipient, review losses and approve copying, choose a backup passphrase and
  optionally supply a task. Transfer/backup/verification use existing code.
  The saved task is prepared and its working path/losses appended to the report.
  There is **no key, login, or model-launch prompt or execution branch** in this
  free path. Native continuation is a later, separately approved action.

## Clean source installation and real terminal verification

A second fresh clone used the owner's existing authorized Git access and pinned
the clean GitHub head **26499d055368a211ed1442b59bd675f887348b37**. Credentials
were not copied into the test HOME. Subsequent installation/runtime use an
explicit clean environment and no provider keys or inherited live-test flags.

On macOS arm64 / CPython 3.11.16, the actual `sh install.sh --start` ran under a
PTY with a new HOME and default `.local/share/owl/venv` / `.local/bin/owl` paths.
The directory includes a space, exercising generated executable handling.
All **114 installed Python modules** equal the fresh checkout. Installation built
from source with an isolated build environment and no index access, using retained
cryptography/cffi/pycparser wheels and a separately downloaded free setuptools
wheel. This verifies a fresh source install with an explicit local dependency
cache; it does not claim a new empty-cache online PyPI/platform matrix.

The real installed wizard discovered one isolated OWL project via a preserved
OpenCode SQLite store, transferred it for Claude and prepared a saved task without
models. A second installed PTY repeated discovery/transfer/preparation for Gemini
inside the established macOS sandbox. Explicit probes confirmed network access
and external program execution fail with EPERM/EACCES. Missing receiving CLIs or
login did not prevent offline preparation. This is an agent-operated terminal
test, not independent human usability or real recipient inference.

The fixture is the retained 2026-11-17 OWL practice archive SHA-256
`22f2b02753e9eea4cc4cafff8841e2477fb1da0c58facd2029cc598dc145551b`.
Only project-scope directory/CWD fields in its copied DB were rebound to the new
location, using the previously checked helper; message contents/IDs/parts were
preserved. This is genuine recorded history relocated for a test, not a newly
generated native session or a claim that OpenCode resumed.

The independent AES-GCM/Scrypt + ZIP/SHA-256 oracle imports no OWL modules and
verifies both backups, all selected file bytes, instruction prefixes and the
**two original visible messages** in each recipient and saved-task copy. Both
reports point to the working copy and include verified task losses. Both saved
tasks appear in the installed offline catalog. Original source files, relocated
native DB and original fixture archive remain unchanged. There are no native
attempt evidence directories, model invocations or paid requests.

## Regression verification and retained limitations

Ten new product tests cover default Enter/auto, empty-store fallback, single
recipient, all five receiving preparations without auth, cancellation and no
network/model/cloud-export reads, blank paths, CLI gating and prerequisite
failures. Existing real wheel-update coverage now also exercises `--start`
while preserving an unrelated command. Full current-source suite:
**1041 tests OK, 23 skipped; 11 release gates PASS**. Heavy work used resourcectl.

Initial checks exposed QA-environment errors: one Python lacked cryptography,
another venv lacked pip, and a Python executable path with spaces broke legacy
test-fixture shebangs. The corrected runner used the existing working no-space
Python with the secure extra; failed full-suite output is retained. Two new test
assertions were corrected for the existing context schema and macOS `/var` alias;
no product contract was weakened. The clean installer itself handles its tested
space-containing path. No model, hosted CI or budget request was made.

Source reproduction after obtaining authorized repository access:

```sh
python qa/rc_review/free_transfer_acceptance.py \
  --checkout /path/to/clean-26499d0-checkout \
  --root '/path/to/new clean test' \
  --practice dist/owl-owner-session-20261117/owl-owner-practice-20261117.tar.gz \
  --wheelhouse /path/to/matching-cached-dependency-wheels \
  --expected-commit 26499d055368a211ed1442b59bd675f887348b37
```

[Sanitized evidence](../tests/evidence/free-transfer-first-use-20261208.json)
records results/hashes. Private transcripts/derived copied history remain in
ignored QA output. Ordinary Mac launcher, prior bundles and user practice data
were not upgraded or altered. Prior OpenRouter budget remains exhausted at 3/3;
native 14/20 history, failed native large-history edit, Linux artifact-specific
coverage and independent-human/hosted-CI/promotion gates stay unchanged.
