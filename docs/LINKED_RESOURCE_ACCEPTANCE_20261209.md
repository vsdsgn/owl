# Linked history/resource handoff acceptance — 2026-12-09

Tested public source **742968d6b7f7b57d745410dd260e12476d0ccd5b**. Engineering runtime **ca9685e**.
The prior disk-blocked implementation checkpoint is superseded by these actual
checks; failed attempts are retained privately. This is technical acceptance on
synthetic exports/local files, not corporate/provider-account or human acceptance.

## Resulting user flow

`owl` → Enter → `export` → downloaded supported Claude ZIP/JSON → optional
already downloaded resources → recipient → scope/loss preview → one consent and
local backup passphrase. No model, API key or account sign-in is requested.

Recipients contain the original normalized history, `OWL_RESOURCE_INDEX.md` /
`.json`, logical project history under `projects/`, and `OWL_RESOURCES` with
available original bytes, historical/derived snapshots and a missing-data report.
Agent instructions point to the index. Explicit IDs establish links; duplicate
titles do not. Unknown/conflicting scope and name-only file matches stay visible.
A known chat can retain a link without fabricating unavailable project metadata.

Resources are private plaintext, separate from encrypted conversation backup.
Project grouping is a reference view, not an access boundary: every listed
recipient receives all selected data, including unassigned files. The main CLI
also supports `owl cloud prepare-local --resource-kit` and `verify-local`.
Legacy history-only cloud handoffs and existing local-project/auto/native task
formats remain available. This change integrates the **cloud-export** path;
it does not extend every local project's archive or saved-task format.

## Checks performed

- Engineering and anonymously fetched public checkouts: **1095 tests OK,
  23 skipped; 11 release gates PASS each**. 15 linkage regressions, no new skips.
- Clean offline source installation into an empty HOME/default venv with cached
  platform-matching wheels; macOS arm64 / CPython 3.11.16. All **116 installed
  Python modules** match the exact public source. This is not another online
  dependency-resolution or native Linux acceptance.
- Actual installed terminal wizard transfers two synthetic projects with equal
  titles, exact historical messages, three supplied original file rows and one
  historical artifact snapshot. Independent stdlib ZIP/JSON/SHA and
  AES-GCM/Scrypt oracle checks source history, project separation, bytes,
  missing/conflicting/unknown/unassigned states, links and original preservation.
  The oracle does not import product modules. Installed `cloud verify-local`
  authenticates the encrypted history and verifies the completed recipient tree.
- The standalone installed resource CLI/PTY acceptance also passes. macOS OS
  probes demonstrate network, unrelated external-exec and outside-input sentinel
  reads denied during installed checks. Inputs remain unchanged; no keys inherited.
- Full suite exposed three genuine Mac compatibility errors: anchored writes
  rejected the standard `/var` → `/private/var` alias. Resource-aware outputs and
  verification now canonicalize approved system aliases and still reject custom
  symlink ancestry before publishing. New regression covers both paths.
- An initial new URL-redaction test matched the word `private` in the Mac temp
  path. The assertion now checks the URL and redaction flag directly. Prior
  private-mode and empty-kit-directory corrections are reverified by the suite.
- Default-rule Gitleaks source scan: zero findings. Original Git metadata stays
  private; the public fresh-history repository keeps Actions disabled and ships
  no workflows. No models, paid APIs, hosted CI, access changes, merge or release.

## Reproduction

From the tested checkout, using a local Python with cryptography and a matching
wheel cache, under the host resource governor where required:

```sh
python qa/rc_review/project_resource_acceptance.py \
  --checkout /path/to/anonymous-public-checkout \
  --root /path/to/new-verifier-directory \
  --wheelhouse /path/to/platform-matching-wheels \
  --expected-commit 742968d6b7f7b57d745410dd260e12476d0ccd5b
```

The new verifier directory must not exist. Raw kits, source exports and transcripts
stay outside Git. [Sanitized results](../tests/evidence/linked-resource-handoff-20261209.json).

## Limits

No real corporate/blocked account, universal genuine vendor-export schema,
independent human, new native Linux or receiving-model continuation acceptance.
Account completeness stays UNKNOWN. No native cloud account/session, final
artifact version/runtime, inaccessible attachment or source tool state is restored.
Native route matrix remains 14/20; earlier large-history native edit failure and
prior artifact-scoped acceptance remain unchanged. Preserve complete originals.
