# ChatGPT conversations.json -> OWL batch handoff (offline alpha)

**This is NOT a full ChatGPT account, project, custom instructions, media, or
memory migration.** This command converts each *supported selected text branch*
into an independent OWL v2 `.owlpack`, while reporting skipped conversations
without silently discarding them. It neither invokes paid LLM APIs nor makes
network requests.

## Run on your own computer

```sh
owl-handoff batch-chatgpt conversations.json ./owl-chatgpt-export
# From the source repository (same behavior):
python -m workledger.handoff_cli batch-chatgpt conversations.json ./owl-chatgpt-export
# Or provide an extracted export DIRECTORY containing numbered shards:
owl-handoff batch-chatgpt ./unpacked-chatgpt-export ./owl-from-shards
```

Use a **new destination name** in a trusted, private working directory.
Outputs are created with private permissions. An existing directory, file or
symlink is never overwritten. On successful completion:

- `READY.json` is written **last**, containing total/imported/skipped counts and
  the SHA-256 digest of `loss-report.json`. If it is absent, the directory must
  be treated as an incomplete export, not a successful batch.
- `loss-report.json` contains a row per source conversation, ordered by original
  input index, with `imported`/`skipped`, the archive filename if imported, and
  any loss warnings or rejection counts. It contains no message bodies.
- Each imported item in `loss-report.json` includes `archive_sha256`: the
  SHA-256 digest of the exact `.owlpack` bytes, not just its context contents.
- `000001.owlpack`, `000002.owlpack`, etc. are independently verified OWL v2
  archives for supported conversations; their filenames use the original input
  index, so gaps are expected when an input is skipped.

Titles and original conversation IDs are **omitted by default** from the report.
To identify archived dialogs by title or original ID, opt in explicitly:

```sh
owl-handoff batch-chatgpt conversations.json ./owl-with-titles --include-titles --include-ids
```

Those flags intentionally place **private title/ID metadata** in the report.
Treat the folder as sensitive. The archives themselves contain complete selected
text turns and are private regardless of reporting options.

To use an archive, generate a plain-text handoff for a chosen LLM manually:

```sh
owl-handoff inspect ./owl-chatgpt-export/000001.owlpack
owl-handoff text ./owl-chatgpt-export/000001.owlpack ./handoff-000001.txt
owl-compat ./owl-chatgpt-export/000001.owlpack
owl-handoff verify-chatgpt-batch ./owl-chatgpt-export
```

## Numbered conversation files from larger ChatGPT exports

For large exports that arrive with files like `conversations-000.json`,
`conversations-001.json`, etc., point the same command to the extracted
**folder**. It loads only supported conversation filenames in numeric order
and ignores unrelated files such as `user.json` or `chat.html`. The report
includes `source_file_count` and a 1-based `source_file_index` per conversation.
The importer refuses a directory containing both `conversations.json` and
numbered shards, rejects gaps in the numeric shard sequence, and refuses
symlinked conversation files. **It cannot detect missing first/last shard
files** without a separately trusted source manifest. Confirm your extracted
export file list is complete before importing.

Do not pass the ZIP itself: extract it locally, without uploading contents to
untrusted services. The command is still selected-branch, text-only and does
not reconstruct account memory, projects or file attachments.

## Check a batch after moving it to another device

Run `owl-handoff verify-chatgpt-batch ./owl-chatgpt-export`. It compares all
per-archive SHA-256 hashes, opens every OWL archive using OWL's strict bundle
reader, validates `READY.json` and report counts, and refuses missing,
corrupted, extra or symlink-substituted files. Its output contains only counts
and status (never conversation text). Do not treat a folder without a passing
verification result as a complete transfer.

**Important:** integrity hashes detect accidental corruption but are not
cryptographic authentication. A malicious party able to replace both archives
and report/READY metadata can forge new hashes. Use separately trusted signing
keys to authenticate the source; this CLI does not attest ownership or content.

## Limits and failure policy

- Input is streamed as a UTF-8 JSON array rather than loaded as one giant JSON
  object. The old **32 MiB total-file limitation does not apply** to this batch
  command. Each individual conversation record is capped at 64 MiB of decoded
  text (characters); each resulting OWL bundle has its own 4 MiB context cap.
- At most 10,000 source conversations and 1 GiB of produced OWL archives per
  run. Split larger exports explicitly, rather than silently truncate them.
- Invalid/truncated JSON or a malformed overall export fails the entire run.
  No ready batch is published. The temporary staging folder is removed on
  normal exceptions; a sudden crash may leave a private `.owl-chatgpt-batch-*`
  staging folder that must not be mistaken for a completed migration.
- Unsupported selected content, invalid branches, duplicates, multimedia and
  oversize per-conversation OWL contexts are reported as **skipped**. An
  unsupported conversation never produces a falsely complete archive.
- Only the `current_node` ancestry path is imported. Alternate branches and
  unsupported metadata are not transferred; their omissions are reported.
- **The batch command has not been validated against a real private export**.
  Do not publish real exports in GitHub issues or logs. Consumer account memory
  and session state are not accessible through this command.

Until independent real-export acceptance and release review, this remains a
synthetic-tested alpha feature. No production Asya services are modified.
