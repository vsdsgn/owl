# OpenCode JSON session -> OWL (strict offline alpha)

OpenCode exports are **JSON, not JSONL**. The user explicitly exports an
authorized local session using OpenCode's own `opencode export [sessionID]`,
or the relevant `opencode session export` command for the installed version.
A current OpenCode version may provide `--sanitize` to redact sensitive data.
Confirm its CLI version before exporting. Do not bypass workspace policies.

Convert a local JSON export with:

```sh
owl-opencode import-export ./approved-opencode-session.json \
    'Continue this task' ./new-private-owl-directory

owl-opencode verify ./new-private-owl-directory
owl-handoff inspect ./new-private-owl-directory/context.owlpack
owl-compat ./new-private-owl-directory/context.owlpack
owl-interop project anthropic ./new-private-owl-directory/context.owlpack \
    fixture-model ./outbound-anthropic-request.json
```

This adapter recognizes a **restricted subset** of OpenCode's export shape:
`{info:{id:...}, messages:[{info:{id,sessionID,role,...},parts:[{type:"text",text,...}]}]}`.
It retains plain-text user and assistant messages only, validates session
identifiers and assistant-parent links, and rejects missing/duplicate IDs,
unknown fields, tool-use blocks, hidden reasoning, file attachments,
nonfinal agent output and unsupported branches. It does **not** execute tools,
read the OpenCode database, launch OpenCode, call paid APIs or access credentials.

Output is a private, integrity-checked `context.owlpack`, a metadata-only
`loss-report.json` and final `READY.json`. The receipts report omitted
session/message metadata and mark `full_session_lossless=false`,
`agent_state_ported=false`, and `authenticity_verified=false`.
Actual supported content remains in the private archive; no conversation text
is printed in the report or CLI status.

**Limits:** 4 MiB input, 10,000 selected turns and 100,000 characters per
turn. OpenCode exports often contain tool, reasoning, step-start/step-finish,
multimedia, or other structured parts; **those exports will be rejected**,
rather than silently flattened. Full agent state import/export and native
OpenCode resume are NOT implemented. The importer was validated using synthetic
fixtures only, not with a real user-approved OpenCode export.

For a raw evidence-preserving archival workflow, see
`docs/AGENT_JSONL_IMPORT.md` (JSONL only); **do not assume JSON and JSONL are
interchangeable**.

## Verify after transfer

Run `owl-opencode verify ./new-private-owl-directory`. It checks the exact
set of expected files, rejects symlink substitution and unexpected files,
verifies report/archive SHA-256 hashes against `READY.json`, and validates
the OWL v2 archive plus expected message count. Integrity checks do not
authenticate the source or reconstruct OpenCode workspace state.
