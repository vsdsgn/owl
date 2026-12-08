# OWL works WITHOUT Paperclip: one-to-many migration

OWL is the independently installed migration tool. Paperclip is an optional team orchestration service and must not be required for individual users.

## Three different use cases

1. One local OWL encrypted backup to Claude Code, Codex and Gemini CLI: implemented as fresh local agent workspaces.
2. Multiple local projects to multiple local agents: implemented for explicit workspace parent directories and bounded project counts.
3. Consumer ChatGPT, Claude.ai and Gemini Apps cloud accounts: NOT YET automated by OWL. Cloud accounts are not interchangeable with the CLI agents; vendor-native import flows and authorized access are different.

## One encrypted archive to three local recipient workspaces

    owl distribute capabilities
    owl distribute plan /private/project.owlsealed --to claude codex gemini --destination /private/recipients
    owl distribute apply /private/project.owlsealed --to claude codex gemini --destination /private/recipients --approve-destinations --acknowledge-multi-recipient-disclosure

The plan does not decrypt encrypted content without consent. Apply prompts for the backup passphrase, authenticates the contents and verifies every recipient. The outputs are staged workspaces, not native cloud account projects/chats. Plaintext archives require an explicit allow-plaintext flag. Existing destination directories are never overwritten.

## Multiple projects in one migration

    owl library scan --root /Users/example/Projects
    owl library migrate --root /Users/example/Projects --to claude codex gemini --goal 'Continue each project' --destination /private/owl-library --approve-destinations --acknowledge-private-history --acknowledge-multi-recipient-disclosure
    owl library verify /private/owl-library

The scan only reads direct subfolders under the EXPLICIT workspace root and only if recognizable project markers exist. It does not scan the entire home folder or all cloud accounts. Maximum 30 source projects, maximum 12 scoped supported sessions per project. It creates a separately encrypted backup for every project, then a target-specific project and history context per recipient. Passwords are requested interactively.

Files such as TASKS.md, TODO.md and BACKLOG.md are preserved as files. The tool DOES NOT create native task objects, tickets, cloud conversations, automation triggers, or workflows in other services. Imported local session histories are historical context, not resumed native session IDs.

## Official cloud import/export paths OWL must integrate separately

- ChatGPT personal account export can be uploaded into another ChatGPT conversation as reference but does not recreate chats or move projects: https://help.openai.com/en/articles/9106926-transfer-exported-conversations-between-chatgpt-accounts
- ChatGPT desktop and Codex CLI now have a built-in Import from another agent flow supporting selected local tools such as Claude Code, Cowork and Cursor: https://learn.chatgpt.com/docs/import
- Claude supports memory import and user data export; exporting chats is not the same as importing them as native separate Claude chats: https://support.claude.com/en/articles/12123587-import-and-export-your-memory-from-claude
- Gemini Apps can import eligible ChatGPT/Claude ZIP chat history and memory but its feature is unavailable in the EEA, Switzerland and UK: https://support.google.com/gemini/answer/16868299?hl=en

User must authorize native provider export/import. OWL cannot silently fetch a consumer account or claim to restore its entire experience. Separate adapters must track permissions, data losses, user approval and actual post-import verification.

## Boundaries and safety

OWL distribute and OWL library have zero Paperclip dependency and make no provider API calls. A sealed backup requires a password and explicit multi-recipient approval. Plaintext is temporarily staged in an owner-only local directory and deleted after, without secure forensic-erasure guarantees. Restored workspaces are plaintext. Native OAuth, running agent state and skills/automation execution are not transferred.

Project and session limits and unsupported source formats fail visibly. No current capability is described as lossless consumer account migration.
