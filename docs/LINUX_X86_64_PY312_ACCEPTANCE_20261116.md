# Linux x86_64 / Python 3.12: offline installation and wizard

Status: **offline workflow verified under QEMU; real-model continuation not
accepted on this platform**. Same repository, branch and draft PR #41, 2026-11-16.
No hosted workflow, inference request, paid API, merge, release or deploy was run.
The last real model/task acceptance remains the preserved `0.2.0rc1-review3`.

## Environment and artifact

Actual CPython **3.12.16**, `linux-x86_64`, 64-bit pointers and AMD64 ELF machine
**62** were checked. Both installed cryptography and CFFI extensions also have
ELF machine 62. This is **QEMU x86_64 user-space emulation on an ARM64 Linux VM**,
not physical/native x86_64 hardware or an x86_64 kernel. Debian 12/glibc is the
only new libc environment tested. Image/base digests and runtime metadata are in
[the sanitized evidence](../tests/evidence/linux-x86_64-py312-20261116.json).

The existing dedicated temporary Colima profile was restarted and its disk expanded
from 12 to 24 GiB. No default VM, personal profile, secret, existing user project,
Asya or production Paperclip was selected. Test containers ran as UID1000, without
host mounts, with all capabilities dropped, no-new-privileges and core limit zero.
Source tests and installed-wizard acceptance used **network none**. Public image,
NPM and platform-specific PyPI downloads were separate preparation steps.

Frozen development source: `028b4e36967b300d7b10bae43fb6e2e3668eb92e`.
Wheel/sdist were built from `git archive`, excluding untracked local data. A wheel
rebuilt from the sdist matches SHA-256. This reproduction used macOS/Python3.11.16,
build 1.6.1, setuptools 79.0.1 and wheel 0.48.0; it is not a claim of a Linux build
with that same toolchain. The extracted sdist was then tested on Python3.12.
All **110 product files** match both installed venvs, the previous development
wheel and current product tree. Only QA/documentation changed in this step.

Local, unsigned development bundle (not a promoted replacement RC):

- `dist/owl-development-linux-x86_64-py312-emulated-bundle.tar.gz`
- Bundle SHA-256: `581620b6751b6228d6a9fa81bb8b0a76a751264761514eee732b856e00ccb813`
- Wheel SHA-256: `704544dcb48c06af25f751abe6fde641ba55a041fcd0705f75faa364299fb1b6`
- Contains installer, wheel/sdist, exact x86_64/Python3.12 dependency wheels,
  build/acceptance manifests and SHA256SUMS. The cryptography `cp311-abi3` wheel
  is compatible with Python3.12; CFFI is specifically `cp312-cp312`.
- `source-build-manifest.json` preserves the builder's original metadata. The
  platform result is separate; no hosted or live-model success is inferred.

## Problems found and fixed

1. The old QA image fixed Python3.11. It now accepts Python/base-image arguments;
   architecture-specific image digests avoid selecting cached ARM manifests.
2. Clean Python3.12 has no setuptools. The existing no-isolation build requires
   its declared `setuptools>=68` backend explicitly. QA image and build guide now
   supply it. This is a build tool, not a new OWL runtime dependency.
3. OpenCode/Bun crashed during NPM installation under QEMU and created a huge core;
   Docker layer export failed with ENOSPC. Core dumps are disabled only in the
   dedicated test build/run. Earlier failed containers and logs are preserved.
4. The first extracted-sdist run had **849 tests, two failures, 26 skips**. Both
   failures asserted a Python grandchild had started before a 300 ms timeout;
   under emulation it had not. Tests now wait for real FIFO readiness before
   starting that timeout and require FIFO EOF after termination. A control kills
   only the wrapper and proves the still-running child is detected. Product
   timeouts, process-group cleanup and retry/replay rules are unchanged.
5. New `--expect-python` / `--expect-machine` QA guards fail before installation
   or a provider action on a mismatched runtime. The result records actual runtime.

## Verified results and exact boundary

| Check | Result |
| --- | --- |
| Complete frozen extracted-sdist suite, Linux x86_64/Python3.12 | **850 tests OK, 26 skipped** |
| Affected tests, macOS/Python3.11 | **24 tests OK** |
| Clean offline wheel installation and actual same-version payload replacement | PASS |
| Installed PTY menu 6: discover → bulk transfer → continue | PASS, local process fixture |
| Real OS exec refusal → repair fixture → menu 7 | PASS; retained diagnostics, same transfer, fresh consent, no second password/backup |
| Each installed workflow | Four recipient contexts, three task cases using a history-only agreement; source/project history hashes unchanged |
| Confidentiality checks | One hidden passphrase pair, no agreement echoed, isolated venv used |
| Installed secure extensions | Actual AMD64 ELF, venv-local imports; no setuptools in either installed venv |

The 26 skips remain 22 explicit legacy opt-ins and four optional-age cases. They
are not new x86_64 failures. Earlier failed runs are not counted as acceptance.
The task fixture writes an implementation based on transferred synthetic history;
it **is not an LLM and does not prove reasoning or a new real-client route**.
`NATIVE_AGENT_RESPONDED` in its receipt is process/workflow evidence only.

The packaged bundle is also exercised in a separate, pristine pinned
`python:3.12` amd64 container: no global OWL, cryptography, setuptools, Node or
native LLM client, no network, UID1000. SHA256SUMS are checked first. The PTY driver
passes no explicit wheel/wheelhouse flags, so the installer must discover the
adjacent bundle files automatically. It installs/updates from an unrelated cwd
and executes the same complete menu-6 workflow. Its result is recorded separately
from the two QA-image installations.

## Real native-client preflight: retained failure

Actual OpenCode **1.19.5**, Bun **1.4.4** under QEMU:

- First `--version`: exit 139 with SIGSEGV/Bun panic.
- Separate offline `--version`: exit 0, output `1.19.5`.
- Uncredentialed `models opencode --verbose`: exit 139 with SIGSEGV before a usable
  catalog. This command requested no inference. Its full log/hash is retained.

The CLI is unstable in this emulation. A usable current free-model route could
not be verified, so **no model continuation was invoked or automatically retried**.
This does not establish a defect on native x86_64 hardware. No new real-model
acceptance or native-session restoration is claimed; route coverage stays 14/20.
The earlier genuine Linux ARM64 task acceptance remains a separate historical
result and is not relabelled as x86_64/Python3.12.

## Reproduce without model APIs

Use a matching Linux x86_64/Python3.12 environment and the checksummed local bundle.
For an installation separate from existing user data:

```sh
cd /private/owl-development-linux-x86_64-py312-emulated
sha256sum -c SHA256SUMS
OWL_INSTALL_ROOT=/private/owl-test/app OWL_BIN_DIR=/private/owl-test/bin \
  OWL_PYTHON=python3.12 sh ./install.sh
```

To repeat the synthetic installed-wizard check, extract the bundled source sdist,
then run its driver in a disposable environment without network/credentials:

```sh
python3.12 tests/qa_clean_migrate_continue.py \
  --repo /private/owl-development-linux-x86_64-py312-emulated \
  --expect-python 3.12 --expect-machine x86_64 --test-update
# Separate fresh fixture/preparation for saved-task recovery:
python3.12 tests/qa_clean_migrate_continue.py \
  --repo /private/owl-development-linux-x86_64-py312-emulated \
  --expect-python 3.12 --expect-machine x86_64 --test-update --recover-spawn-failure
```

Do not add `--live` to offline fault injection. The QA image Dockerfile and the
sanitized evidence pin preparation/runtime details; logs and fixture directories
remain in the dedicated VM. Archive passwords and raw private environment values
are not published.

Remaining gates: native/physical Linux x86_64 and actual LLM continuation there,
other client/auth/libc combinations, six unverified real cross-client directions,
and unfamiliar-user/loss acceptance. Hosted CI stays deferred by the owner. Merge,
release and deploy require authorization; any paid inference requires a separately
agreed budget. This step closes the emulated Python3.12 installation/workflow gap,
not those remaining release gates.
