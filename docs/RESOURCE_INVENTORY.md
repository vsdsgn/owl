# Preserve available artifacts and files

Resource recovery is local and free. Start `owl` and choose **r. Save
resources/files**. Supply an already downloaded export or local folder and,
optionally, separately downloaded files. Review the inventory before approving.
OWL saves all available resources in that selection without per-file selection.
It never signs into an account, fetches a URL, starts a model or replays a tool.

Use this alongside the normal conversation/project transfer. A resource kit is
a separate plaintext reference bundle, not an encrypted chat archive or a runnable
saved task. Keep the original exports and any backups separately.

## CLI

For several exports/local copies together:

```sh
owl resources preview --source claude=/path/to/claude-export.zip \
  --source chatgpt=/path/to/chatgpt-export.zip \
  --source cursor=/path/to/copied-project --local-copy /path/to/downloaded-files
```

Read the JSON inventory and copy its `review_sha256`. Save with exactly the same
inputs into a **new directory outside all supplied input folders**:

```sh
owl resources save --source claude=/path/to/claude-export.zip \
  --source chatgpt=/path/to/chatgpt-export.zip \
  --source cursor=/path/to/copied-project --local-copy /path/to/downloaded-files \
  --output /path/to/new-private-kit --review-sha256 REVIEW_HASH \
  --approve-private-resources
owl resources verify /path/to/new-private-kit
```

The save refuses changes since preview. Output includes `RESOURCE_REPORT.txt`,
`inventory.json`, inert `files/` copies and `READY.json` integrity metadata.
The wizard displays the report before consent and prints the saved report path.
Incomplete writes are retained for inspection and cannot pass verification.

## What can be preserved

- Available local/export-member bytes, including PDF, Office documents, images,
  code and other regular files. Their type is not a claim that a recipient can
  render or import them. Local ZIP copies remain opaque files; a source ZIP is
  inspected as an export container.
- Explicit inline artifact content; historical Claude artifact/create/rewrite
  payloads and GPT canvas creation payloads when present in supported common
  fields. Updates/patches remain **unapplied historical payloads**.
- Extracted attachment text, clearly marked as derived text. This does not
  reconstruct an original PDF, image or upload.
- Common resource fields in JSON/JSONL, Markdown/HTML links, ChatGPT file-service
  references and Gemini file URI declarations. Copied local Codex/Cursor/etc
  exports can be inventoried; native SQLite/VSCDB stores are **not decoded**.

Provider labels (`claude`, `chatgpt`/`gpt`, `codex`, `cursor`, `gemini`, `opencode`,
`hermes`, `generic`) record provenance. They do not certify every native vendor
export format. Tests use synthetic provider-shaped data and independent byte
checks; real corporate exports and blocked accounts have not been accepted.
Malformed/unknown metadata is disclosed. Absence of recognized declarations
does not prove that the account had no files.

## Read the report

| Status | Meaning |
| --- | --- |
| `available_path`, `available_id`, `available_hash` | Declared reference associated with supplied local bytes by path/ID/hash; no remote authenticity claim |
| `candidate_by_name` | One name match; still unconfirmed and unresolved |
| `ambiguous` | Conflicting candidate bytes; no automatic choice |
| `snapshot_only` | Historical content or extracted text exists, original/final file unconfirmed |
| `missing` | No corresponding supplied bytes found |
| `link_only` | Only a remote URL is available; no download attempted |
| `unsafe_reference` | Reference outside the supplied scope or an unsafe path; never opened |
| `hash_mismatch`, `invalid_hash` | Supplied bytes do not satisfy a usable declared digest |
| `blocked_*` (file rows) | Sensitive path/token, linked/special/oversized/unreadable/missing input; not copied |

Historical snapshots can accompany other unresolved statuses. File rows retain
source/name/origin and references retain their declaration location and candidate
IDs. Every report says **account completeness UNKNOWN**: undeclared/omitted server
resources, inaccessible URLs, deleted content and unknown version histories cannot
be counted or recovered. No native web account, artifact runtime or agent session
is restored. SHA-256 checks integrity, not authenticity.

## Privacy and bounds

Inputs are explicit. Reference paths never grant access outside those inputs.
Credential/configuration paths, known token patterns, databases, symlinks,
hardlinks and special files are refused or reported. Metadata URLs lose queries
and fragments. **Secret detection is heuristic**, especially for opaque binary
files; byte-preserved files may still contain private material. Review locally
and never publish a resource kit or private export in issues/CI.

Output is owner-only (directories 0700, files 0600). Filenames have digest
prefixes; scripts, HTML and agent instructions are stored as inert data, never
executed or installed. Originals are not modified, moved or removed.

Current limits per invocation: 12 inputs, 64 MiB per file, 256 MiB combined
read/expanded/derived bytes, 2500 file rows, 10000 scanned entries, 12000 references,
32 MiB JSON metadata and bounded nesting. Highly compressed, encrypted, unsafe
or duplicate ZIP entries are refused. Use smaller explicit batches when needed;
OWL does not silently truncate the inventory. Raw conversation metadata remains
in the original export; this kit preserves selected resource bytes/snapshots.

See [mixed Claude recovery situations](CLAUDE_ACCOUNT_RECOVERY.md).
