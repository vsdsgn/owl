# OWL capability coverage: project files are not running agents

OWL now exposes a structured, byte-checked inventory of agent instructions, task notes, skill descriptions, tool configuration and workflow definitions **inside** the supported source project tree. It is designed to be offline, side-effect free and honest about remaining capability gaps.

## Preflight

```sh
owl inspect --project /path/to/approved/project
owl inspect --project /path/to/approved/project --details
```

The default command shows category counts and exclusions without printing file contents. The optional `--details` provides source-relative paths and SHA-256 hashes, so keep it private when project names reveal confidential information. OWL does not discover every user-global CLI config in the home directory.

Tracked categories: agent instruction files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`), scoped static skill/agent markdown under supported project folders, task documents (`TASKS.md`, `TODO.md`, `BACKLOG.md`, etc.), `.github/workflows` and workflow descriptors, recognized tool configuration files, project documentation and other supported project files.

Unsupported file types, disallowed hidden directories, executable/cache/build folders, symlinks and potential secrets remain excluded by the current OWL bounded scanner. Supported source SCSS/SVG and common image/font asset files are now retained as inert exact bytes within the per-file (4 MiB) and aggregate (32 MiB) project limits; arbitrary binary files are not supported. Not all unknown sources are detectable in advance; review the exclusion counts. The inventory does not itself export or restore live account state.

## One-command project migration

```sh
owl continue from-project --project /path/to/approved/project \
  --to codex --destination /private/unique-owl-run \
  --goal 'Continue the agreed task without changing files' \
  --acknowledge-private-history
```

The command automatically scans the exact approved project, discovers supported project-matched Claude/Codex visible sessions, exports source and history to `source.owltransfer`, verifies its bytes, and creates `continuation/workspace`. No need to first manually create an archive or select individual files. It makes **zero model calls** by default. Use `--approve-model-call` to run the native target model; to additionally allow its carefully restricted local copy edits, add `--approve-workspace-write`.

WARNING: `source.owltransfer` and the restored workspace contain **plaintext approved history and code**. The output root is owner-private (`0700`), but OWL does not claim encrypted at-rest source support for this command yet. Do not place the output in shared drives or a public repository. The source project is never overwritten.

Or start `owl`, select **Continue task**, and enter a local project folder (or existing `.owltransfer`), target agent and explicit goal. The wizard previews source file and matching history-session counts, then asks for an explicit confirmation before preparing everything in one batch.

## What happens with skills and automations?

- A project-local `.claude/skills/<name>/SKILL.md` definition, if supported by the scanner and present, is copied as **inert source data**, and listed with a hash in `OWL_CAPABILITY_INVENTORY.json`.
- A `.github/workflows/<name>.yml` file may also be copied as source data, but that does **not** create a new GitHub Actions workflow in another repository or trigger a run.
- Configuration file bytes may be copied but OWL does **not** copy OAuth tokens, secrets, install skills into native global stores, reconnect MCP servers, register hooks, create schedules or restore any in-flight agent job.
- Claude's own manual execution outside the OWL safe wrapper could load project-local instructions or plugins; OWL's controlled native runs use `--safe-mode --restricted --strict-mcp-config`. Users must review untrusted imported data before manually enabling any extensions.
- The capability inventory is authenticated against the independently verified import during `owl continue verify`, and mutable workspace changes are tracked separately. Copying a file never changes the inventory's `running_automations_restored=0` or `native_skills_installed=0`.

## Real repo dogfooding (2026-11-08)

The actual `vsdsgn/open-work-ledger` repository was selected (not a synthetic fixture). OWL's bounded conservative scanner accepted 316 source files into an `.owltransfer`, no matching private native session was found, and two `.github/workflows` files were present. The fresh Codex read-only agent correctly identified the two workflow paths from `OWL_CAPABILITY_INVENTORY.json` and recognized the `.claude` / `.github` root hidden-directory scanner exceptions from the actual `workledger/auto_cli.py`. Original repo was not modified. Running automations restored: **0**.

## Missing for full migration

- Automatic discovery and safe transfer of approved *user-global* agent skills/settings, including per-user permission review and cross-vendor compatibility.
- Native skill installation; MCP credential reauthorization; tool schemas and dynamic capabilities; scheduling/hook recreation with explicit side-effect approval.
- Native sessions' running state, unsupported or oversized binary assets/attachments and unrecognized proprietary formats.
- Actual cloud account project/task/history imports and post-import provider verification.
- Private, encrypted, resumable project-and-history archive generation for the direct command.
