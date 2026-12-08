# OWL local auto package + Paperclip integration

**Status: static project auto-transfer pilot, not complete native agent migration.**

This restores OWL's original product direction: install a local command-line package, discover supported agent tools, and perform export/import/verification without manually selecting individual files.

## Installation

The existing Python project keeps the `owl` command as the primary entrypoint and also ships compatibility aliases `owl-auto` and `owl-paperclip`. Python 3.11+ is required.

```sh
python3 -m pip install .
owl detect
```

For an isolated personal installation use a dedicated virtual environment or `pipx install` from an authorized OWL checkout. No browser UI is required. The previous `owl-project-ui` remains an optional interface, not the core migration workflow.

## Auto export and import

```sh
owl detect
owl scan --project /your/project
owl export --project /your/project --from claude --output /private/backups/project.owlproject
owl verify /private/backups/project.owlproject
owl import /private/backups/project.owlproject --to codex --destination /your/new/project
owl verify-import /private/backups/project.owlproject --destination /your/new/project
```

The export command traverses **the explicitly selected project tree**, automatically collects supported, size-bounded source/config/docs files, ignores common secret and build directories, checks embedded credentials and creates a self-verifying OWL project capsule. Missing `CLAUDE.md` is synthesized only inside the archive; **the original project is untouched**. The import recreates a new directory, generates an appropriate recipient instruction entrypoint if missing, then verifies all archived bytes again. Existing target files/directories are never overwritten. Imported files do not execute.

The output extension is **`.owlproject`**, the existing OWL static-project capsule schema. This is intentionally distinct from `.owlpack`, which OWL uses for conversation envelopes and asset bundles. Do not conflate their verification formats.

### What is and is not automatic

- **Automatic now:** installed CLI detection, allowlisted project file collection, static project package creation, target-specific basic instruction entrypoint, hash verification, no-overwrite safe restore.
- **Explicitly not automatic yet:** reading/exporting user home-directory Claude/Codex/Gemini native session databases or private account history; restoring an active conversation ID; carrying API tokens, OAuth, background routines or mutable tool state; re-creating a deployed agent service; replaying side effects; cloud-hosted ChatGPT/Claude account export. Runtime detection only reports presence, not contents.
- A source may contain ignored assets, large files or unsupported types. The command reports exclusion counts and fails closed on oversized supported files or detected credentials. **Do not call it a lossless export of an entire agent.**
- Total static capsule limits: 1000 files, 32 MiB aggregate, 4 MiB per file. Native skills and automation definitions may be archived as inert files if they meet the allowlist, but not executed or registered.

## Paperclip: use the existing Asya Mission Control

Paperclip is the **control plane** for migration tasks, agents, budgets, approvals and execution. It is **not** the canonical storage for OWL archives; use the private approved storage/Vault for durable knowledge and backups.

On the authorized existing VPS the Paperclip service is already running on `127.0.0.1:3106` as `asya-paperclip.service`. `owl paperclip doctor` performs only a local health check, without authentication or remote writes.

```sh
owl paperclip doctor --url http://127.0.0.1:3106
owl paperclip process
owl paperclip config --workspace /approved/projects --output-root /private/owl-output
```

The proposed [Paperclip process adapter](https://docs.paperclip.ing/reference/adapters/process/) executes `python -m workledger.paperclip_integration process`, with **interval heartbeat disabled** and no implicit job execution. Its generated config is only a **proposal** until authorized by a Paperclip board administrator. A heartbeat reports readiness, not a migration.

For a later opt-in Paperclip job, the operator creates an exact, restricted JSON job file like:

```json
{
  "schema": "owl-paperclip-approved-job-1",
  "operation": "export",
  "project": "Synthetic",
  "archive": "synthetic.owlproject",
  "destination": "synthetic-restored",
  "source_agent": "claude",
  "target_agent": "codex",
  "explicit_operator_approval": true
}
```

Use `owl paperclip job --job-file APPROVED_JOB.json --workspace /approved/projects --output-root /private/owl-output`. This command limits both roots to direct children, refuses invalid paths or absent authorization, and is idempotent when the output exists and verifies successfully. A Paperclip heartbeat must not process free-form issue text into executable file paths or arbitrary shell commands.

**Current Paperclip authentication blocker:** the existing API returns HTTP 403 when querying companies without board/agent authorization. The new bridge only checks health and runs local authorized jobs; **no Paperclip agent has been registered and no company task has been created by this change**. Company registration requires an authorized board session and adapter config review. Do not attempt to circumvent authentication or modify production service/database.

### Future API integration

After approval, register a paused `OWL Migration Operator` agent on the existing Paperclip instance with the process config, connect a deliberately restricted project workspace, then test a single reviewed synthetic job through Paperclip's task/heartbeat protocol. Paperclip's own company export/import API can back up Paperclip governance state, but it is a separate format from OWL project and conversation payloads.

## Acceptance and security

Run `python3 -m unittest discover -s tests -p test_auto_cli.py` and `test_paperclip_integration.py`, then the full test suite. Test a clean install on Mac, run a synthetic project from a fresh directory, verify the restored files, and keep the production Asya/Paperclip databases unchanged.

The installation command itself never scans sessions automatically; `detect` inspects only known locations and CLI executables, while `export` reads only the explicitly selected project. All outward provider/model calls remain disabled in these new commands.

## Explicit v2 visible-history transfer jobs (not scheduled)

The read-only adapter now also accepts a **separately reviewed, private, one-shot** job schema `owl-paperclip-approved-job-2` with operation `export-transfer` or `import-transfer`, archive ending `.owltransfer`, a bounded `goal`, and `acknowledge_private_history=true` in addition to `explicit_operator_approval=true`. Its output uses the new unified verified project + redacted native visible-history archive. Repeated jobs verify the existing archive or import instead of rewriting it. The default Paperclip process heartbeat does not execute these job files. Board registration and automatic private-history jobs remain disabled.
