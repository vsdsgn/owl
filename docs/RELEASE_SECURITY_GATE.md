# OWL standalone MVP: security release gate (pre-release)

This is a separately runnable explicit release acceptance suite. Its test
cases are also imported by `tests/test_release_gate_ci.py`, so regressions
turn the ordinary development CI red as well. Shipping still requires a
reviewed release, not merely passing checks.

Run against the isolated staging checkout, using a synthetic fixture only:

```sh
OWL_PYTHON=python3 sh ops/owl-release-gate.sh
```

The command exits nonzero if any safety gate fails. It does not use secrets,
paid LLMs, a real export, a production service or network transport.

## Synthetic regression results on 2026-11-01 (staging fix, pre-merge)

- `owl-release-gate.sh`: **11/11 PASS** (6 original and 5 additional).
- Selected hidden, analysis-channel and tool-directed messages fail closed.
- Existing regular files and dangling links remain untouched for both `pack`
  and `import-chatgpt`; a two-process creation race admits one writer only.
- Archive permissions remain private and ZIP integrity is checked.
- Real personal exports, provider accounts and hidden memory remain untested;
  this is not a certified complete migration or release.
- Issues [#20](https://github.com/vsdsgn/open-work-ledger/issues/20) and
  [#21](https://github.com/vsdsgn/open-work-ledger/issues/21) are only
  eligible for closure after GitHub CI success and review of this PR.

## Acceptance criteria

1. Selected non-final, hidden, or tool-directed messages must make the ChatGPT
   import **fail closed**, with a metadata-only loss report and no archive.
2. `pack` and `import-chatgpt` must refuse all existing target entries, including
   dangling symlinks and concurrently created targets, without replacing them.
3. All eleven release-gate tests must pass, including race, private-output
   mode, and CLI-output regression tests.
4. The normal Python/Node and Hermes CI suite must remain green. Confirm on a
   new commit and record GitHub workflow run URLs and exact commit SHA.
5. Complete the offline wheel smoke and manual UX review on a fresh system.
   Validate redacted genuine provider export shape *only with explicit permission*.
6. Confirm no production Asya changes, paid provider calls, secret exposure or
   tool execution; review documentation and provenance limitations.

**Do not mark MVP READY, tag a release or merge to main solely because GitHub
CI is green.** Explicit user-acceptance and export-loss review are still needed.
