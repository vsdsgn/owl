# ChatGPT text-only import (offline MVP)

This is **not** full ChatGPT account migration. Import one conversation by its
export `id` and the selected `current_node` ancestry path. Other branches,
metadata, attachments, tool calls and multimodal content are **not** migrated.
The audit reports omissions; unsupported selected turns stop import.

Run on your own machine or an authorized private VPS. Chat exports contain
sensitive information: do not upload them to a public issue or commit them.

```sh
python -m workledger.handoff_cli list-chatgpt conversations.json index.json
python -m workledger.handoff_cli audit-chatgpt conversations.json CONVERSATION_ID audit.json
python -m workledger.handoff_cli import-chatgpt conversations.json CONVERSATION_ID 'Continue task' context.owlpack
python -m workledger.handoff_cli inspect context.owlpack
python -m workledger.handoff_cli text context.owlpack handoff.txt
python -m workledger.handoff_cli request context.owlpack anthropic MODEL request.json
```

`request.json` is inert: no inference, network call or memory migration occurs.
The audit is metadata-only; it reports skipped branches and field names without
including private message content or conversation titles. The importer refuses
non-text messages on the selected path, duplicate IDs, invalid parents and
cycles. The export must be a JSON list no larger than 32 MiB; a larger export
requires an explicit split (no silent truncation). Files are created only if
absent; do not overwrite a previous audit/archive without inspecting it.

Known limits: only plain-text parts with role `system`, `developer`, `user`, or
`assistant`; no attachments, tools, images, audio, video, alternative branches,
account memory, projects or custom instructions. Provider request mapping may
reject roles or turn sequences it cannot represent without loss.

`list-chatgpt` creates a local JSON index of conversation IDs, branch availability
and node counts. Titles are omitted by default; use `--include-titles` only on
a private machine if you need them to identify a conversation. The index never
contains message bodies.

**Selected-turn safety:** the pre-release importer now rejects tool-directed,
non-final and visually hidden messages rather than flattening them into public
text. Audit shows unsupported selected turns without their contents.
`pack` and `import-chatgpt` atomically refuse existing destination names,
including dangling symlinks. This is synthetic-tested alpha code, not yet a
complete or real-export-certified migration.
