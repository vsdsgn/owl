# OWL: reviewable user-global definitions (opt-in)

**Scope:** User-global skill documentation and sanitized MCP *names* for Claude Code, Codex, and Gemini CLI. Nothing is installed, registered, connected, executed, or reauthorized.

## Discovery and preparation

```sh
# Count only. No copy, no account call, no raw config content displayed.
owl global preview --from claude codex gemini

# Create new review-only folder, using explicit consent:
owl global snapshot --from claude codex gemini \
  --destination /private/new-owl-global-snapshot \
  --acknowledge-global-config

owl global verify /private/new-owl-global-snapshot
```

The scanner recognizes only `SKILL.md` in immediate named skill directories under `~/.claude/skills`, `~/.codex/skills`, `~/.agents/skills`, `~/.gemini/skills`. It **does not** copy scripts, dynamic resources, plugins, hooks, binaries, CLI sessions, user-global instruction files or other files. Each copied markdown definition is inert and stored with a checksum under `skills/<provider>/<number-name>/SKILL.md`.

Supported settings for MCP *metadata* only: `~/.claude/settings.json`, `~/.codex/config.toml`, `~/.gemini/settings.json`. OWL records server **names** and whether they use a command or remote transport. It never exports command strings, arguments, URLs, environment variables, bearer tokens, OAuth credentials, settings contents, or `~/.claude.json`. Each MCP entry is `requires_reauthorization: true`. An invalid settings file is counted as unreadable rather than logging its contents.

Safety bounds: at most 64 definitions, 128 KiB per `SKILL.md`, 1 MiB combined text. Symlinks and hardlinks are skipped. Known token patterns are rejected conservatively, but this is **heuristic, not proof that an innocuous-looking skill is free of sensitive information**. Review any snapshot before sharing. Definitions are plaintext in a private, 0700 directory; files are 0600. The independent `READY.json` and `GLOBAL_CAPABILITIES.json` records verify byte hashes and disallow extra files.

## Simplified project-wide flow

```sh
owl continue from-project --project /path/to/project \
  --to codex --destination /private/new-owl-transfer \
  --goal 'Continue work' \
  --acknowledge-private-history \
  --include-global-definitions \
  --acknowledge-global-config
```

All supported project files and scoped session messages are already exported as a batch. With the two additional opt-in flags, OWL **also snapshots** user-global safe-looking SKILL.md definitions and sanitized MCP names into a **separate** `global-definitions/` review directory. The new workspace under `continuation/workspace/` does **not** automatically activate those skills or MCPs. The original global configuration and project stay unchanged. To invoke the native model, use `--approve-model-call`, and to allow local project edits add `--approve-workspace-write`.

For interactive use, start `owl`, select **Continue task**, choose a project folder and explicitly type YES when asked about user-global definitions.

## What remains unsupported

- Native skill installation and cross-provider adaptation of instructions/actions.
- Reauthorization or auto-connection of MCP clients; settings can include executable hooks and secret-bearing commands, which OWL intentionally omits.
- Credential/secret migration, native global permissions, running schedules, in-flight tasks and automation effects.
- Proof that arbitrary SKILL.md files do not contain private data: review required.
- Encrypted-by-default direct project-and-history transfers and target-side provider import APIs.

The snapshot does not access the network and does not require Paperclip.
