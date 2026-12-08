# OWL / Moirai generic chat — offline interop alpha

**Scope:** verified subset of Moirai's documented generic `chat` JSON,
not a `.moirai` native archive or Claude Code/Codex/OpenCode native session.
See upstream `october-dev/moirai/docs/CHAT.md`.

This is the first explicit OWL ↔ external format route. The local file is
selected by the operator; no system discovery, model API, paid calls, storage
mutation, credential lookup or tool execution happens.

## Commands

```sh
cat > approved-chat.json <<'JSON'
{"model":"example/model","messages":[
  {"role":"user","content":"Continue the project"},
  {"role":"assistant","content":"Current decisions are captured"}]}
JSON
owl-moirai import-chat approved-chat.json 'Finish the next milestone' ./new-import
owl-moirai verify ./new-import
owl-moirai export-chat ./new-import/context.owlpack example/model ./new-export --include-goal
owl-moirai verify ./new-export
```

- **Import:** `context.owlpack`, metadata-only `loss-report.json`,
  `READY.json`; source model **is not stored in OWL**, and the receipt
  explicitly notes that loss. Exact selected user/system/assistant text remains.
- **Export:** `chat.json`, exact original `source.owlpack`,
  `loss-report.json`, `READY.json`.
- `--include-goal` explicitly appends a new **user** message with the OWL task
  objective, for continuation by the target. Without it, exported dialogue
  turns match OWL source dialogue and the objective is recorded as not ported.
- All output files are private; output directories are new and never replaced.
  `verify` validates exact inventory, digests and reconstructed text.
- Does not authenticate sender, transfer the source model into an OWL envelope,
  transfer native agent state, preserve tool executions or import into a live
  native agent. SHA256 is integrity, not authenticity.
- Unsupported roles, unknown fields, media, tools, extensions and arbitrarily
  shaped Moirai chat content **fail closed**; only strict text-only source
  `{model:string,messages:[{role,content:string}]}` is accepted.
- `model` must be explicitly given on export and should match a target harness
  that actually supports it. OWL makes no remote capability claim.
- Input and archive size budgets are bounded (4 MiB chat JSON). No overwrites.

Unlike source->target-specific converters, this supplies one inbound and one
outbound adapter. Other providers can use the OWL middle layer after their own
capability negotiation. See [UNIVERSAL_ROUTING.md](UNIVERSAL_ROUTING.md).
