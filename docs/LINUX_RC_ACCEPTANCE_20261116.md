# Clean Linux artifact acceptance — 2026-11-16

**Result:** review1 exposed two P1 defects. Both are fixed in the frozen
`0.2.0rc1-review3` delivery. Clean installation → installed PTY wizard → real
OpenCode task continuation passes on **Linux arm64, Debian 12, Python 3.11.18**.
Hosted CI was not requested. This is local technical acceptance, not an external
unfamiliar-user trial, a stable release or native session identity restoration.

## Findings and fixes

| Priority | Reproduction | Fix and regression |
| --- | --- | --- |
| P1 | On the actual OWL project, review1 generated a 309,210-byte `OPENCODE_CONFIG_CONTENT`. Linux `execve` rejected the environment with `E2BIG` before OpenCode could start. The original wizard returned to its menu; the QA driver then timed out. No native recipient/model ran in that attempt. | `11fc0c4`: policies at least 64 KiB go into a private 0600 file outside the model workspace. Smaller inline policies retain the existing path. A real process-spawn regression covers a policy larger than Linux's per-string limit, exact grants, protected files and read-only/write modes. |
| P1 | Transfer omitted essential `.mjs` sources, including `workledger/native_key.mjs` and the Node interchange tools. Python build descriptors were also absent. Task completion alone had missed this loss. | `1b1eec7`: automatic export includes `.mjs`, `.cjs`, `MANIFEST.in` and `setup.cfg`. Roundtrip tests compare exact bytes and retain embedded-credential rejection. The final transfer recovers 15 previously omitted files from this source tree. |

A custom OpenCode config file alone has lower precedence than project config.
Therefore the large-policy path also sets `OPENCODE_DISABLE_PROJECT_CONFIG=true`.
This follows the [pinned OpenCode 1.19.5 loader](https://github.com/anomalyco/opencode/blob/v1.19.5/packages/opencode/src/config/config.ts).
Actual `opencode debug config --pure` checks verify exact resolved denials/grants
against deliberately permissive root and `.opencode` project configs: 268,761-byte
read-only and 537,399-byte write policies pass, with zero inference. Native calls
retain `--pure` and exact file permissions; no shell/browser/network tools are granted.

## Isolation and source task

The existing Colima profile was left unchanged. A separate temporary Colima/VZ VM
uses its own HOME/Colima/Lima/Docker configuration and only a temporary exchange
mount. Each candidate uses a fresh Debian container with **no host bind mounts**,
UID 1000, all capabilities dropped and `no-new-privileges`. No personal credential
profile or API key was forwarded. Runtime: Linux 6.8.0-90-generic/aarch64,
Node 22.23.5, actual OpenCode 1.19.5 and `opencode/beam-free`.

The task is on an isolated copy of actual original OWL RC1 source (`9a6c97d`),
whose protected-metadata bug is deliberately left unfinished. The operator supplies
four valid regression tests; all four fail before continuation. A genuine new
OpenCode plan session reads the relevant code/tests, diagnoses the task and leaves
implementation unchanged. The agreed exact error message exists only in that
native conversation, absent from source/tests and the receiving goal.

The source project and its actual native SQLite history are retained byte for byte
across attempts; there is no fabricated native journal or edited source binding.
The installed master discovers only this explicit one-project library and source
store. No existing user project/session, Asya or production Paperclip is selected.

## Final installed flow and independent checks

The final review3 run uses a fresh HOME/config/bin/venv and the exact delivered
wheel, outside the checkout. All **110 installed product files** match the wheel
and current product tree. PTY menu **6. Migrate and continue** selects the source,
Gemini/OpenCode recipient contexts, one hidden passphrase pair, the active goal
and explicit model/write consent. Only OpenCode is launched; the Gemini context
is a verified static recipient copy, not a Gemini CLI inference claim.

OpenCode completes the task in a new session using the history-only agreement.
One implementation file changes, zero files are added, and all four original task
tests remain unchanged and pass. The final policy is 318,182 bytes in a 0600 file.
The source project/native store still match their original hashes after all checks.

| Check | Result |
| --- | --- |
| Final extracted-sdist suite, Linux | **836 tests OK, 26 skipped** |
| Same frozen sdist, macOS build verification | 836 tests OK, 22 skipped |
| Linux source → wheel reproduction | Byte-identical to the delivered wheel |
| Actual review1 → review3 same-version installation | Old payload replaced; both fixes observable in installed code |
| Offline installed update/wizard/menu-7 recovery | Four recipient contexts, three independent task cases; no new backup/password on recovery |
| Real final task | Four unchanged tests pass; one implementation edit |
| Separate installed-product / recipient contract oracles | 12 cases each pass |
| Independent AES-GCM/Scrypt/ZIP/SHA parser | Backup, both project copies and exact two visible history messages pass; no OWL imports |
| Entire restored original OWL project after continuation | **826 tests OK, 26 skipped** |
| Restored Node tools on Node 22 | **22 tests pass**, Python → Node → Python and offline CLI pass |

The restored project's suite is smaller because that project starts at original
RC1 plus the task tests; it is not the final product source suite. Of the 26 Linux
skips, 22 require explicit pinned legacy integrations and four require the optional
`age` CLI absent from this minimal image. Nothing treats those as executed tests.

Three source files remain excluded and are recorded explicitly: generated
`PKG-INFO`, `open_work_ledger_bootstrap.egg-info/PKG-INFO`, and the nested hidden
`public/.github/workflows/ci.yml`. There is no lossless whole-tree claim. Histories
remain visible-text projections; hidden reasoning/tools, native identity,
credentials and automations are not restored. Existing cross-client coverage stays
**14/20**; this Linux test uses two fresh sessions of the same native client.

### Retained negative results and QA corrections

- Review1's E2BIG attempt and its backup/copies are retained and independently
  verified. It made zero recipient model requests.
- Review2 completed the task, but QA initially assumed every sdist file must be
  portable and stopped at `setup.cfg`. The runner now checks the declared archive
  inventory, fails on any missing declared file, and reports unsupported source
  files. An explicit offline `verify` phase validated that completed result without
  repeating the model; the loss audit then led to the source-format fix above.
- Large OpenCode `debug config` output was truncated when captured through a pipe.
  Regular-file stdout captured the complete JSON, matching production log handling;
  the original diagnostic output is retained. No model was involved.
- Final review3 is a new attempt after the export fix, not a replay of an uncertain
  call. Total inference invocations: **one source, two recipients** (review2 and
  review3), all through the free-model route without personal API credentials.
  Each can contain multiple provider requests; exact usage/cost receipts are absent.

## Delivery and reproduction

Frozen source: `f8465bc7bcc08c30d06212da2e66ba447e898cdc`. Package version remains
unpublished `0.2.0rc1`; `review3` names this delivery revision. Earlier candidates
and local QA data are preserved. Later documentation/evidence commits do not
replace the frozen product build.

- Bundle: `dist/owl-0.2.0rc1-review3-linux-arm64-py311-bundle.tar.gz`
- Bundle SHA-256: `baf3f694b996d3d467322be12974349830110037f291e65a6ad4c180bb01d263`
- Wheel SHA-256: `ae96aea0d22d1521e1f72072117f8e6995b603506bc806617ba5bc540ca1f29d`
- [Manifest, sanitized receipts, omissions, toolchain and log hashes](../tests/evidence/linux-rc41-acceptance-20261116.json)

On a matching disposable Linux arm64/Python 3.11 machine:

```sh
tar -xzf owl-0.2.0rc1-review3-linux-arm64-py311-bundle.tar.gz
cd owl-0.2.0rc1-review3-linux-arm64-py311
sha256sum -c SHA256SUMS
OWL_INSTALL_ROOT="$HOME/owl-acceptance/app" OWL_BIN_DIR="$HOME/owl-acceptance/bin" sh ./install.sh
"$HOME/owl-acceptance/bin/owl"
```

Dependencies are supplied by the Linux wheelhouse; installer resolution is offline.
The pure-Python wheel is the same one built/reproduced from the pinned source on
macOS and independently reproduced on Linux. The macOS dependency wheelhouse is
not interchangeable with this Linux bundle. Checksums verify local integrity,
not signed vendor origin. Other architectures/libcs/Python ABIs need their own
compatible dependency bundle and acceptance.

The source distribution contains `qa/rc_review/Dockerfile.linux`, the PTY driver and
`qa/rc_review/linux_acceptance.py`. Build the Dockerfile from a fresh context
containing only the candidate installer, wheel, sdist, manifest and the preserved
original RC1 sdist named `source-task-original-rc1.tar.gz`. It defaults to an idle
ordinary-user container, not model execution. Copy the QA scripts from the sdist
into it and prepare `/acceptance/bundle` with the matching dependency wheelhouse.
The evidence pins the resolved base-image digests used here.

```sh
# Inside the disposable Linux container; paths are explicit private QA inputs.
python qa/rc_review/linux_acceptance.py --live --phase source \
  --root /acceptance/new-task --delivery /acceptance/bundle \
  --original-sdist /delivery/source-task-original-rc1.tar.gz \
  --pty-driver tests/qa_clean_migrate_continue.py
python qa/rc_review/linux_acceptance.py --live --phase handoff --attempt first \
  --root /acceptance/new-task --delivery /acceptance/bundle \
  --original-sdist /delivery/source-task-original-rc1.tar.gz \
  --pty-driver tests/qa_clean_migrate_continue.py
# Recheck the completed task without --live, reinstalling, or model calls:
python qa/rc_review/linux_acceptance.py --phase verify --attempt first \
  --root /acceptance/new-task --delivery /acceptance/bundle \
  --original-sdist /delivery/source-task-original-rc1.tar.gz \
  --pty-driver tests/qa_clean_migrate_continue.py
```

Existing attempt labels are refused. Six QA regressions cover implicit-call
refusal, Linux/non-root guards, source/recipient replay refusal, retained terminal
failure output and declared-vs-unsupported file handling. No Docker dependency
was added to OWL itself. Hosted CI, Linux x86_64/Python 3.12+, other native Linux
clients and unfamiliar-user/loss acceptance remain outside this local proof.
