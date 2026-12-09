# Preserve available artifacts and files

## Saved Claude Desktop and Cowork files

In free transfer, choose `desktop-files` and supply a local output folder or an
already saved artifact file. Select a recipient label and review which files and
references OWL found before saving. The wizard produces a private plaintext kit
and prints the paths to its files and report. Read `inventory.json` to map the
original names to preserved copies. For integrity verification, run
`owl resources verify` with the kit path.

Use a dedicated folder containing only the files you want to transfer. Cowork can
write directly to an authorized local folder. Artifacts can also be exported from
Claude when the artifact offers a download. A design ZIP supplied as a file stays
intact. Individual file copies have digest-prefixed names, so opening a saved
HTML file may require restoring its original relative asset layout separately.
OWL shows missing and link-only dependencies in the report. The application profile,
cloud chat cache, live artifact state and native tasks are outside this workflow.
See the [Cowork desktop guide](https://support.claude.com/en/articles/16761823-claude-cowork-and-chat-are-one-claude)
and [artifact export guide](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them#view-and-export).

On a Mac, start with **Downloads** in Finder or the output folder you chose in
Cowork. Sort by date and locate the saved file by the name you recognize. A
download attributed to Claude can come from any account used in the app. On a
shared Mac or a Mac with personal and work profiles, select an individual file
whose account you know, or a dedicated folder with only the intended files.

A Claude multipart export manifest lists ZIP parts and their download links.
The manifest itself contains no ZIP payloads. The report marks a part with an
`export_url` as `link_only` when no matching local file is supplied. If you
already have the parts, put the manifest and intended ZIPs in one dedicated
folder and select it. OWL preserves the ZIP bytes subject to the local file
limits. A match by filename alone is reported as `candidate_by_name`.

If Claude says a download link has expired, request a fresh export in Claude
under Settings → Privacy → Export data and use the new email link. Keep the
new manifest with the parts from that same export. OWL's offline wizard needs
the local ZIP files to include their bytes in the kit.

## Standalone resource kit

Resource recovery is local and free. Start `owl` and choose **r. Save
resources/files**. Supply an already downloaded export or local folder and,
optionally, separately downloaded files. Review the inventory before approving.
OWL saves all available resources in that selection without per-file selection.
It never signs into an account, fetches a URL, starts a model or replays a tool.

The normal unified **export** transfer also inventories resources automatically.
Press Enter at the Claude export file prompt to find candidates in `~/Downloads`,
then choose the intended source. OWL inspects only ZIP entry lists during this
search. A member manifest alone does not supply conversation data.
Its short wizard accepts an optional downloaded file/folder, previews resource
and association losses, and copies all available resources to the selected
recipient with the supported conversation history. One transfer confirmation
covers the listed private data; the backup passphrase encrypts the conversation
collection, **not the resource files**. Keep original exports and backups privately.

Local project/auto transfer retains its existing file/archive limits; this change
adds resource integration to the unified cloud-export path. Standalone resource
kits remain a separate plaintext reference bundle, not a runnable saved task.

## Projects, conversations and resources together

Each resource-enabled cloud recipient has:

- `OWL_CLOUD_CONTEXT.json`: all supported normalized history/project metadata.
- `OWL_RESOURCE_INDEX.md` / `.json`: project/chat associations and unassigned items.
- `projects/p-<digest>/OWL_PROJECT_CONTEXT.json`: a known project's metadata and
  associated conversation history, with references to the shared resource index.
- `OWL_RESOURCES/`: the verified kit, available file bytes and missing-data report.

The agent instruction file points to the index. Project grouping is a reference
view, **not an access boundary**: the recipient receives all selected history and
resource files, including unassigned ones. A cloud-only transfer still does not
prepare or launch a native saved task.

Only explicit project/conversation identifiers establish scope. Nested conflicting
IDs are reported as `conflicting_scope`; absent IDs stay `unassigned`, unknown IDs
stay `unknown_scope`. No grouping by title or filename. A known conversation can
retain its resource association when project metadata is missing, explicitly
marked `linked_conversation_unknown_project`; no project is fabricated. Gemini's
existing supported conversation-URL parser can supply an explicit conversation
ID. This does not extend the Takeout text codec's supported schemas.

File identity remains a separate question: known chat/project scope cannot
promote a name-only candidate to an original file. Missing files keep their
declared scope and unresolved status. Historical/derived snapshots are marked
as such. Unknown or contradictory scope and unreferenced files remain visible.
The source-export byte hashes must match those in the encrypted conversation
collection; a resource kit from another export is refused before recipient output.

For an existing verified kit and encrypted collection, the main CLI also supports:

```sh
owl cloud prepare-local /path/history.owlcloudsealed --to claude \
  --destination /path/new-recipient-folders --resource-kit /path/private-kit \
  --acknowledge-multi-recipient-disclosure
owl cloud verify-local /path/history.owlcloudsealed \
  --destination /path/new-recipient-folders
```

Both commands ask for the local backup passphrase. Verification re-derives the
index/project contexts and checks resource bytes, membership, private permissions
and agent instructions. Legacy history-only handoffs retain their old format.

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
