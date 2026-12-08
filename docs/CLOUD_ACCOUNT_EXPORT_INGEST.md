# OWL: Three cloud LLM exports → One encrypted portable knowledge collection

**Status: offline local export importer, NOT native cloud-account restore.** Paperclip is not required or accessed. No network calls, provider logins, OAuth or model inference.

For one supported downloaded Claude export, the short free wizard now accepts
`export` at its source prompt, without registering an account/export first.
It produces local reference contexts, not a native cloud account or runnable
saved CLI task. See [blocked/mixed Claude account situations](CLAUDE_ACCOUNT_RECOVERY.md).

## Export data using official UI

- **ChatGPT**: Settings → Data controls → Export data (eligible consumer accounts). Download official ZIP containing `conversations.json`. Official documentation: https://help.openai.com/en/articles/7260999-exporting-your-chatgpt-history-and-data . Business/Enterprise self-service export can be unavailable.
- **Claude**: Settings → Privacy → Export data (eligible accounts); official ZIP contains conversation data and sometimes project metadata. Team/Enterprise access depends on organization owner settings; original file attachments are not guaranteed in personal export. Official: https://support.claude.com/en/articles/9450526-export-your-claude-data .
- **Gemini Apps**: Google Takeout → My Activity / Gemini Apps → JSON format; contains activity data (not complete guaranteed responses). Official: https://support.google.com/gemini/answer/16920332?hl=en .

Do not upload third-party or employer confidential exports without permission. OWL does **not** request or store your account passwords, API keys or browser cookies.

## Prerequisite

Install OWL with its optional encrypted-backup dependency (`python -m pip install -e '.[secure]'` from the checked-out source). Offline `preview` works without it; encryption, verification and local handoff require the `secure` extra.

## Import all three into one OWL archive

```sh
owl cloud preview \
  --source chatgpt=/private/chatgpt-export.zip \
  --source claude=/private/claude-export.zip \
  --source gemini=/private/takeout.zip

owl cloud collect \
  --source chatgpt=/private/chatgpt-export.zip \
  --source claude=/private/claude-export.zip \
  --source gemini=/private/takeout.zip \
  --output /private/combined.owlcloudsealed \
  --acknowledge-private-history

owl cloud verify /private/combined.owlcloudsealed
```

Preview counts projects, conversations, messages, Gemini unlinked events, *unconfirmed* checklist task candidates and losses, without printing message text. Collect requires explicit private-history consent and a hidden passphrase, then stores normalized data in authenticated encrypted **AES-256-GCM + scrypt** `.owlcloudsealed`. No plaintext combined archive is published.

The collection contains provenance identifiers, sanitized visible text, supported Claude project names and descriptions, related project references where explicitly exported, Gemini Takeout activity and a loss report.

## Prepare the same collection for three *local* agent environments

```sh
owl cloud prepare-local /private/combined.owlcloudsealed \
  --to claude codex gemini \
  --destination /private/local-agent-handoffs \
  --acknowledge-multi-recipient-disclosure

owl cloud verify-local /private/combined.owlcloudsealed \
  --destination /private/local-agent-handoffs
```

This decrypts after a private passphrase prompt, publishes a separately checked local folder for Claude Code / Codex / Gemini CLI, and writes a target-specific instruction file that treats conversation content as *untrusted historical data*. Outputs are **plaintext** and must remain in a protected local workspace. The import does not create native conversation IDs, tasks, projects or memories in ChatGPT, Claude.ai or Gemini Apps, nor automatically schedule any agent.

## Parsing rules

- **ChatGPT**: uses `current_node` to select the active branch from `mapping`; abandoned regeneration branches are omitted and counted. Missing or corrupt active branch is an explicit loss. Text-only user/assistant messages; images, hidden/system/tool records skipped and counted. Project references are retained only when present; unavailable project metadata is never invented.
- **Claude**: flat ordered `chat_messages`, preferring structured `content[type=text]` blocks over rendering placeholders; optional `projects.json` provides project names and descriptions. Tool use, hidden reasoning and original file attachments are not assumed transferable.
- **Gemini**: Takeout `MyActivity.json` grouped by explicit conversation URL where available, with recognized Request/Response detail text only. Unlinked activity stays separately marked. Nested opaque `userInteractions` variants are not decoded yet; answers may be missing or truncated. Never mark reconstructed Gemini activity as a complete native chat.
- **Tasks**: only explicit Markdown checkbox lines in *user-origin* messages create candidate tasks. They are not accepted user commitments, nor inserted into another task manager automatically.
- **Deduplication**: same native provider+conversation key with identical contents is merged; a changed same-ID conversation across exports causes a conflict and stops. Exact cross-provider textual duplicates are counted but **not collapsed**, to preserve provenance and original project associations.

All imports are size-limited. ZIP extraction never takes place; ZIP traversal, duplicate member names, symlink members and extreme compression ratios are rejected. Embedded secrets matching common patterns are redacted, but this is **heuristic**, not a guarantee of sanitization. Encrypt the output and review before disclosure.

## Known limitations and next work

- No access to an account's web UI, export scheduling, cloud import APIs, user login, direct uploads or automatic cross-account changes.
- ChatGPT attachments/canvas/files, Claude file attachments and Gemini media are **not** migrated by this format adapter.
- Some versions of consumer exports differ; unsupported schema causes explicit failure or a reported omission rather than speculative conversion.
- Only local target-context directories are prepared. Official native import support differs by provider and plan; full direct cloud migration is not implemented.
- Next: official cloud export adapters and provider-native import integrations with user authorization, project/task schema extraction where supported, selective conflict resolution and end-to-end import verification.

**Test coverage:** `tests/test_cloud_exports.py` with synthetic representative ChatGPT tree, Claude conversations/projects, Gemini Takeout activity, redaction, branching, duplicates, encrypted three-source archive, wrong passwords, multi-agent local handoff, tamper prevention and partial-failure cleanup.
