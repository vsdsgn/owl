# Check setup before migration

Use `owl doctor --setup` or **8. Check setup** in the interactive wizard. These
checks inspect local metadata and import OWL's encryption dependency. They do not
run clients, check login, read native history/credential contents, create a profile,
install anything or call a model/provider.

```sh
owl doctor --setup
owl doctor --setup --to hermes
owl doctor --setup --to opencode --json
```

The existing `owl doctor` remains its four-route synthetic package self-test.
That result does not establish native client readiness. The new mode reports:

- Whether the dependency for encrypted backups is importable.
- Whether each requested client executable is on PATH.
- For Hermes, whether the selected runtime contains its script and venv Python,
  and whether that Python is executable. Runtime resolution is shared with the
  real continuation launcher, including `OWL_HERMES_RUNTIME`.
- Whether native data is present at the same effective locations used by history
  discovery: source HOME, `GEMINI_CLI_HOME`, `XDG_DATA_HOME` and `HERMES_HOME`.
  A data directory without its OpenCode/Hermes database is no longer reported as
  an available native store. A detected store is not proof of readable/portable
  history, supported schema or a login.
- Conditional setup notes for the Gemini stored-key bridge and personal API-key
  continuation route. Google sign-in by itself does not establish this route's
  readiness. No key value or credential file is inspected by the diagnostic.

**Exit codes:** without `--to`, this is an inventory: clients need not all be
installed. Exit 2 means OWL's encryption dependency is unavailable. With `--to`,
exit 2 also means that client's local setup has a known blocker. Exit 0 means
these local checks found no blocker; authentication, version compatibility,
provider availability and costs remain unverified. OpenCode's configured model
name is not a guarantee that a provider currently serves it free of charge.

## Migration behavior

The main migration flow checks the encryption dependency before requesting
consent/passphrase or creating its transfer/configuration output. It gives a setup
message when the dependency is unavailable. Reinstall OWL using the secure extra
or a platform-matching offline bundle; the checker makes no automatic changes.

Missing client/runtime setup is shown before consent, with a targeted doctor
command. It still permits preparing verified local files for a client that will
be installed later. If native launch is blocked, the existing saved-task recovery
flow remains available. Authentication/provider/model success is checked only by
the separately authorized native workflow, not by this diagnostic.

## Verification of development source 6ec1232

- **12 new regressions PASS**: custom store locations and symlinks; no native calls,
  private-file reads or profile creation; target/inventory exit semantics; shared
  Hermes runtime selection and non-executable Python; conditional key-bridge notes;
  JSON CLI, unchanged legacy doctor, menu inspection and early encryption failure.
- **874 product tests OK, 23 skipped**, macOS arm64/Python3.11.16. The first sandboxed
  run had eight loopback-bind permission errors in existing tests. The complete
  rerun with local socket permission passes; no paid provider or hosted CI is used.
- Wheel/sdist build and byte-identical wheel reproduction from the sdist PASS.
  The full suite above runs on the source checkout, not the extracted sdist; the
  build manifest leaves `source_test_suite_passed` unset for that distinction.
- Clean fixed-wheel offline install and actual same-version replacement PASS.
  All **111 installed product files** match the wheel. Installed JSON diagnostics,
  setup menu and legacy doctor pass in isolated profiles.
- A second clean venv installs the wheel **without** the secure extra. Actual
  installed CLI returns `SECURE_BACKUP_UNAVAILABLE`; installed PTY migration stops
  before passphrase/config creation and can exit normally.
- Existing installed migration/continuation fixture still passes four contexts
  and three task cases. Its native process is deterministic, not an actual LLM.

[Sanitized artifact evidence](../tests/evidence/setup-diagnostics-20261117.json).
The ignored local artifacts are in `dist/owl-setup-diagnostics-candidate`.
Secure dependency wheels are reused from the retained matching macOS/Python3.11
bundle, not downloaded anew. No new native Linux or real-model acceptance is
claimed for this patch. Earlier frozen Linux/real-client evidence stays separate.

No new technology/runtime dependency, release label, hosted CI, paid API, merge,
release or deploy. Remaining P0 gates are still broader native/client/setup and
cross-client acceptance, independent human comprehension, and owner-deferred CI
and promotion. This change completes a concrete local setup improvement within
that work; it does not close all release gates.
