# Experimental native Codex / Claude Code file export via pinned Moirai

**Status (2026-11-03): sandbox-only, synthetic text acceptance.**
This is *not* a native agent-store migration, session registration, account
memory transfer, tool replay or real runtime task resumption.

OWL's normal 9-source x 6-destination `owl-route` matrix remains truthful:
the destinations are verified OWL archives, simple text chat, and inert vendor
API request files. The separate `export-native` step produces a **staged
portable JSONL**, not a confirmed native runtime destination.

## Reproducible commands

The Moirai test binary must be built from pinned reviewed source in a separate
sandbox and identified by its fixed SHA256. This release is not signed or
approved as a global production binary. See [MOIRAI_PINNED_REUSE.md](MOIRAI_PINNED_REUSE.md).

```sh
owl-route convert owlpack ./source.owlpack 'Original objective' \
  moirai-chat ./new-generic-route \
  --model synthetic-model --include-goal
owl-route verify ./new-generic-route

# Both operations are OFFLINE and produce new, private directories.
# Moirai runs behind bubblewrap network+filesystem isolation; no fallback.
owl-route export-native ./new-generic-route codex ./new-codex-jsonl \
  --moirai-binary /absolute/path/to/pinned/moirai
owl-route export-native ./new-generic-route claude-code ./new-claude-jsonl \
  --moirai-binary /absolute/path/to/pinned/moirai
owl-route verify-native ./new-codex-jsonl
owl-route verify-native ./new-claude-jsonl
```

Each new output contains:
- `native-session.jsonl`: pinned Moirai-generated text-only target file.
- `source.owlroute`: original verified route bundled with its source evidence,
  objective and explicit loss consent.
- `native-report.json`: SHA256 provenance and plain-text message count.
- `READY.json`: integrity for all three files.

`verify-native` checks every checksum, reconstructs `source.owlroute`,
revalidates the inner OWL source -> target conversion, and independently
reimports the generated JSONL through OWL's **own** strict Codex/Claude
reader. It compares visible roles, text and order to the known source route.
It refuses source goal omission, system/developer messages, branches, tool
calls, reasoning and media that cannot be preserved as exact text. Metadata
unsupported in the native target remains outside this test.

## Security properties and limitations

- The pinned executable hash is
  `7932f5bf7d21558ce7286f938b3d5d6d3b27ed7b4443daace3feb782f83f939a`.
  Other files are rejected; there is no automatic download or execution of
  an unspecified version.
- A **single verified `.owlroute` snapshot** is now captured before native conversion. The converter input, original OWL goal, message count and final `source.owlroute` all derive from that exact snapshot; later mutations of the supplied route directory cannot produce a mismatched package. Two race regression tests cover changing the source and replacing the executable after its SHA-256 check.
- The Moirai executable is copied from **the exact hash-verified bytes** into a private staging path, outside the converter's writable `/work`. The caller-supplied executable pathname is never passed to `bubblewrap`, preventing a path-replacement race.
- `bubblewrap` is **mandatory**. The test converter is run with a separate
  Linux network namespace, read-only system libraries and binary, no host
  home directory mount, and one temporary writable `/work`. If isolation
  is unavailable, conversion fails, not downgraded to direct execution.
- No native Codex/Claude runtime is started, no auth/config is loaded,
  no paid model is called and no user session store is mutated.
- Source and native JSONL can contain user conversations and remain plaintext
  on disk; use owner-only permissions and encrypt the complete portable
  handoff separately if transferring it.
- SHA256 proves internal integrity, **not** authorship. A pinned binary's
  checksum is not a substitute for a full dependency/security audit.
- Moirai's Codex JSONL is known to be readable by OWL and partially read by
  the official Codex app-server, but the latter still returns **zero turns**
  and does not list the generated session. Thus **native resume = false**.
  Official Claude Code runtime acceptance **for this standalone file-export command** is not certified by its own synthetic tests. A separate limited real project handoff on 2026-11-04 did successfully resume official Claude Code via a Moirai-generated session, perform a code change and return an explicitly lossy OWL projection. This does not certify arbitrary native state transfer. See [NATIVE_AGENT_ACCEPTANCE.md](NATIVE_AGENT_ACCEPTANCE.md).

## Native runtime hydration diagnostic

Run `owl-route diagnose-native ./new-codex-jsonl` to compare the Codex
`response_item` messages with the separate `event_msg` history stream required
by the official Codex 0.153.0 history builder. For our current Moirai fixture,
3/3 messages survive OWL reimport, but **0 are present as history events**.
The diagnostic therefore reports `blocked_missing_history_events` rather than
mistaking file-level fidelity for real Codex session history restoration.
It does not modify the file, native profile or invoke an agent. Claude Code
runtime readiness remains unverified. See
[NATIVE_RUNTIME_DIAGNOSTICS.md](NATIVE_RUNTIME_DIAGNOSTICS.md).

## Tests

`tests/test_native_export.py` includes both native formats, explicit pinned
binary refusal, missing goal, source-bundle retention, directory permissions,
no-overwrite, independently reimported messages and tamper detection even if
checksums are re-sealed. On a host with the pinned binary and bubblewrap:

```sh
OWL_TEST_MOIRAI_BIN=/absolute/path/to/pinned/moirai \
  python3 -m unittest -v tests.test_native_export

OWL_TEST_MOIRAI_BIN=/absolute/path/to/pinned/moirai \
  sh ops/owl-offline-wheel-smoke.sh
```

CI without external pinned binary still runs the deterministic negative
tests, and skips tests that require invoking the external executable.
