# OWL reviewed project → multiple model interfaces (offline)

This is a **bounded, purely offline handoff**. It preserves selected project files, input context, response text and verifiable request lineage across successive provider API adapters. There is no live inference, external authentication, tool replay, or native agent/account migration.

## Quickstart

1. Prepare the exact source project with `owl-project-source prepare`. See [Project Source Bridge](PROJECT_SOURCE_BRIDGE.md) for mandatory reviewed file list and source-file selection.
2. Save an explicitly supplied provider-format JSON response to `reply.json`. It can be a synthetic fixture or a response the operator obtained separately. OWL **does not authenticate its origin**.
3. Continue into another interface:

```sh
owl-project-flow next ./initial-source-route ./reply.json ./first-hop \
  --provider anthropic --model claude-sonnet-4-5
owl-project-flow verify ./first-hop
```

For subsequent hops:

```sh
owl-project-flow next ./first-hop ./second-response.json ./second-hop \
  --provider openai --model gpt-4.1-mini
owl-project-flow verify ./second-hop
```

Each new package stores: `previous/` (unchanged verified parent package), `accepted/` (OWL context after supplied reply), `next-request/` (provider-specific inert request) plus `receipt.json` and `READY.json` digests. A fresh output directory is mandatory and no file is overwritten. No project code, deployment settings, skills, or automation definitions are executed.

## Verification boundary

- The initial project capsule is revalidated at each hop. The original selected source content, file hashes and tool-free context are still transmitted through the next provider request.
- All OWL `accept` and `prepare` receipts are rechecked with the real parsing and hashing implementation.
- Every newly accepted reply is linked to the exact previously prepared request bytes; the next request is linked to the accepted archive.
- Metadata explicitly records `model_calls_by_owl=0`, `native_agent_resumed=false` and `provider_origin_authenticated=false`. No inference is claimed merely because a supplied reply has model-shaped JSON.
- Maximum three completed hops. Recursive package size grows with each hop; keep only reviewed, bounded synthetic evidence. Each source project selected by `owl-project-source` is limited to 24 files, 16 KiB per UTF-8 file and 48 KiB total.

## Acceptance

Four focused regressions cover a three-hop chain, original source persistence, malformed digest rejection and non-overwrite. Combined with the selected-project bridge, an additional test covers all 16 ordered pairings of OpenAI, OpenRouter, Anthropic and Gemini request layouts with fixture completions. These demonstrate *format and file-context continuity*, not actual hosted-model acceptance.

## Still required for MVP

Complete one **actual provider-generated source-bound response** with a separately bounded and authorized key; bring its provider usage evidence into OWL and verify its return. Then demonstrate a real coding agent consuming the package in an isolated workspace, performing one approved file edit, and producing a verified before/after diff. Do not transfer company materials to a personal destination without recipient/data-handling authorization.

## Real artifact-based handoff update (2026-11-06)

The first two historically listed acceptance gates are complete in the independent source-bound pilot: real Gemini continuation from the original Claude-authored seed ([run 42091584214](https://github.com/vsdsgn/open-work-ledger/actions/runs/42091584214)), followed by a fresh Claude Code coding task with three new files and nine passing Node tests. See [verified end-to-end evidence](REAL_SOURCE_TO_CODE_E2E_20261106.md). The `owl-project-flow` subcommand itself remains offline and does not automatically authenticate responses or invoke providers. A packaged user-facing handoff, native runtime/session migration and authorized external side effects are still outstanding.
