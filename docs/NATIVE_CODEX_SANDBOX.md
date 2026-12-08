# OWL -> Codex sandbox native artifact -> OWL (2026-11-02)

**Verified limited milestone:** A synthetic text-only OWL v2 archive was
exported as strict generic chat, converted by SessionPort 0.3.2 into a
**separate, freshly created Codex JSONL store**, independently parsed by
SessionPort's CodexReader, imported back into OWL by OWL's strict Codex
importer, and compared to the exact source user/assistant message roles,
order and texts. 3/3 matching turns including an explicit OWL continuation goal.

**Do not advertise native Codex task resume yet.** No Codex process ran,
no model called, no actual user history/credentials were touched, and no
real Codex runtime accepted or resumed the produced session. This is a
file-format + third-party reader check, NOT end-to-end agent runtime proof.

## Reuse decision

- Moirai (Apache 2.0) remains the preferred candidate for native harness
  compatibility. Its then-current GitHub release `v0.1.2` has **no binary
  assets**; it requires Go 1.26.8+ for source build, which is absent from
  this VPS. Rather than install a new global compiler in a cluttered
  environment, used a smaller pinned package solely for a sandbox proof.
- SessionPort synthetic importers are now protected with a committed **47-file SHA-256 manifest** generated from the exact pinned tarball. Before either native probe imports its modules, the complete package inventory and each file hash must match the manifest; only a **private verified byte snapshot** is dynamically imported. Altered package JavaScript, unchanged-but-forged name/version and added files are rejected. See `qa/native_reuse/pinned_sessionport.mjs` and `tests/test_sessionport_pinning.py` (opt-in with `OWL_TEST_SESSIONPORT_PACKAGE`). This remains test-only, not production code.
- SessionPort (MIT), `sessionport@0.3.2` from npm; inspected packed package,
  SHA-256 of downloaded tarball:
  `b334911c06fdecdc7cbf978880a983ad404313cfd6b541c08025f04eded3a5fb`.
  No npm install scripts or persistent global installation were invoked:
  only `npm pack --ignore-scripts` and tar extraction to a dedicated
  non-home directory. The script uses its **internal** JS importers rather than
  a stable public API; **do not ship this as a production dependency** before
  security/version review and explicit upstream compatibility.
- Other alternative: adopt Moirai's canonical and native writers after
  auditing capabilities, real target version and licensing, instead of
  duplicating new native-database readers/writers in OWL.

## Repeatable synthetic acceptance

From a dedicated isolated OWL staging checkout (not Asya production):

```sh
# In /opt/owl-isolated/staging/native-bridge-sandbox, or another clean sandbox:
npm pack sessionport@0.3.2 --ignore-scripts --pack-destination .
sha256sum sessionport-0.3.2.tgz
mkdir -p unpacked
tar -xzf sessionport-0.3.2.tgz -C unpacked

cd /opt/owl-isolated/staging/reuse-audit-20261102
sh ops/owl-native-reuse-smoke.sh \
  /opt/owl-isolated/staging/native-bridge-sandbox/unpacked/package \
  /opt/owl-isolated/staging/native-bridge-sandbox
```

The smoke creates a **new** private sandbox for each run and does:
1. OWL `owl-moirai import-chat`, `verify`, `export-chat --include-goal`.
2. SessionPort's `CodexImporter` with **explicit output sandbox root**.
3. SessionPort's `CodexReader` to verify the same text roles/order.
4. Verify/normalize a **known documented upstream mismatch**: SessionPort
   0.3.2 emits assistant `input_text`; OWL's conservative Codex parser
   expects `output_text`. Only the known assistant plain-text response field
   is normalized; unknown or structured events fail, not flattened.
5. Correct generated `turn_context` from SessionPort's unsafe
   `approval_policy=auto` and workspace-write sandbox to `on-request`
   and `read-only` **in the isolated copy**. Imported tool events are never
   executed and are not accepted as this text-only route.
6. Import explicit native JSONL back via `owl-agent import-jsonl codex`
   and compare 3/3 messages with source generic chat.
7. Reject a system-role input rather than silently discard it; verify no
   destination is created. No network provider call, native agent launch,
   account mutation or private source file scanning.

The output receipt includes `real_runtime_resumption_verified=false` and
`native_agent_process_invoked=false`. Do not interpret SHA-256 as sender
authentication or the receipt as a true native Codex acceptance certificate.
Source model metadata is not carried within OWL's current text-only envelope.

## Risks and blockers before advertising native Codex write support

- Native Codex CLI may use other record fields, model policies and versions.
  SessionPort's reader validating its own output is not independent Codex
  acceptance; requires a disposable Codex account/config/runtime acceptance
  that neither spends nor executes imported instructions automatically.
- Upstream SessionPort module exports exclude its internal importers;
  direct internal imports can change without notice. Pin commit/package,
  test formats on new versions, and audit installation dependencies.
- `on-request`/read-only safety settings are sandbox intentions, not proof
  that an actual native runtime will enforce them. Never launch without
  separate explicit permission/security review.
- Tool calls, model reasoning, branches, media, system/developer messages,
  workspace files and native account memory are **outside this proof**.
- A provider API response round-trip does not imply that cloud ChatGPT or
  Claude accounts can be populated with these conversations.

## Next milestone

Repeat the synthetic code path using **Moirai's native Codex/Claude Code
writers** after a reproducible, secure build of a pinned tag. Then test
the actual target's safe import/recognition in disposable profiles; only
then upgrade the corresponding capability row from `destination.write`
to `destination.resume`. Finally test cross-provider continuation and
return with measured loss inventory.
