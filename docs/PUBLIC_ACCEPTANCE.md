# Standalone public OWL delivery — 2026-12-08

Public source: **https://github.com/vsdsgn/owl**. The original engineering
repository remains private. This follows the owner's explicit choice to publish
a reviewed source snapshot separately, preserving original Git/PR/workflow data.
No private refs were force-pushed, deleted or attached to the new repository.

## Delivered source

- Fresh non-fork repository, `main`, GitHub noreply authorship. No original Git
  history, personal metadata, ignored private state or raw QA transcripts.
- Workflows omitted and repository Actions disabled **before first push**.
  No new hosted workflow runs. No release/tag, model call or paid-provider test.
- Clear public README/quickstart and a guide for employees with a Claude export,
  only local files/history, or no downloaded data yet. Corporate data was not
  accessed. Official provider limits were checked on 2026-12-08.
- Free wizard accepts `export` for a downloaded supported Claude JSON/ZIP,
  without registration/API keys/model calls. It explicitly reports that artifact
  contents/catalogs, uploads, project knowledge/settings and native account
  recreation are unsupported. Local project flow still prepares saved tasks.

Initial public source `7ce3e2d67bf91c7d5090c1b45a33934a26a74d1d` and final
tested source **d09790d74510c5dd020b7ca661c6a8481f286582** contain the same runtime
and installer. The latter fixes public-only source/test packaging: two legacy
tests expected intentionally omitted CI files. They now check actual absence
and the publication manifest in this profile, retaining previous CI checks when
run in the engineering profile. The manifest is also included in source archives.
No tests were hidden/skipped to obtain that result; initial failures are retained.

## Anonymous install and terminal checks

Anonymous clone uses a new HOME, disabled global/system Git config, no credentials,
no askpass and no terminal authentication. It succeeds from the public URL.
The installed check uses another empty HOME/venv, no inherited provider/live
environment, no pip cache and online dependency resolution from public PyPI.
Actual `sh install.sh --start` runs under a real PTY; all **114 installed Python
modules match the public checkout**. Default install/link paths work without
changing shell profiles or an existing ordinary owner installation.

Three installed PTY flows pass:

1. auto discovery → Claude reference copy → saved task;
2. auto discovery → Gemini reference copy → saved task;
3. direct Claude export → reference context/encrypted collection and loss report.

The first two use **two genuine retained OpenCode messages** from the previous
isolated OWL fixture, with only copied directory/CWD scope rebinding. Independent
AES-GCM/Scrypt + ZIP/SHA-256 readers check original source bytes, instruction
prefixes and exact history in recipients/tasks. Source files, copied native DB
and original fixture are unchanged. The export case is explicitly a **synthetic
schema-shaped ZIP**, not real corporate/blocked-account acceptance; independent
decryption/JSON comparison checks two messages, project metadata and linkage.
Cloud-only transfer creates no runnable native saved task and says so.

The latter two flows run with demonstrated macOS network/external-exec denial.
No client sign-in, API key, provider request, recipient inference or source-native
session restoration is needed or claimed. Independent human usability is NOT_RUN.

Runtime: **macOS arm64 / CPython 3.11.16**. Installed package 0.2.0rc1,
cryptography 48.0.1, cffi 2.1.1, pycparser 3.12. This is source-preview acceptance,
not a stable tagged release or a new native Linux/Windows/client inference matrix.

## Security and verification

Source preparation rechecks the previously identified private email/server/account
markers and default Gitleaks rules before push. Fresh history uses no old author
identity. Anonymous GitHub API checks confirm public access, `fork=false`, private
original HTTP 404, old private commit inaccessible from public repo (HTTP 422),
zero Actions runs and only noreply authorship in the new graph.

Both engineering and anonymous public-checkout full suites pass **1048 tests,
23 skipped; 11 gates PASS**. Public source d09790d is independently checked;
later acceptance-documentation changes do not alter the runtime/installer.
Heavy work uses resourcectl; no live-test flags or
provider credentials are inherited. No models, hosted CI, production changes,
secret rotation, original-history deletion or owner daily/practice update.

Reproduction of installed terminal checks requires the retained private test
fixture, not corporate data:

```sh
python qa/rc_review/free_transfer_acceptance.py \
  --checkout /path/to/anonymous-public-checkout \
  --root /path/to/new-verifier \
  --practice /path/to/retained-owl-practice.tar.gz \
  --wheelhouse /path/to/unused-in-online-mode \
  --expected-commit d09790d74510c5dd020b7ca661c6a8481f286582 \
  --online-install --source-provenance anonymous-github --claude-export
```

The wheelhouse argument is retained for backward-compatible offline QA and is
ignored with `--online-install`. End users only need the public README command.

Later update: available resource inventory/preservation and explicit missing-data
reporting are now implemented and separately accepted at public 1432f26. See
[resource acceptance](RESOURCE_INVENTORY_ACCEPTANCE_20261208.md). Broader Claude
recovery remains incomplete.
Neither standard export nor OWL currently provides full restoration into a new
Claude web account. See [the employee guide](CLAUDE_ACCOUNT_RECOVERY.md).

[Sanitized results and hashes](../tests/evidence/public-delivery-20261208.json)
separate genuine retained-history verification from synthetic export tests.
