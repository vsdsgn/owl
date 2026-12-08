# OWL offline MVP — installation and 60-second quickstart

**Scope:** a portable, independently verifiable **text-only** context handoff
between supported exported LLM/agent formats, via OWL v2. No Asya dependency.
**This is not native account migration, agent process resume, autonomous tool
replay, or an interactive chat client.** Provider API requests are generated,
not executed. Alpha quality; see limitations below.

## Install

Python 3.11+ and a reviewed copy of the repository:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-deps .
.venv/bin/owl-mvp --help
```

For an offline, reproducible wheel installation with no package downloads,
use `ops/owl-offline-wheel-smoke.sh` after build tools have been installed.
Never put unencrypted private chat archives in public GitHub Actions logs.

## One command, zero API keys

The directory `/tmp/owl-mvp-demo` must not already exist:

```sh
.venv/bin/owl-mvp demo /tmp/owl-mvp-demo \
  --provider anthropic --model claude-sonnet-4-5
.venv/bin/owl-mvp verify /tmp/owl-mvp-demo
```

This produces an **offline synthetic** example. Files:

| Path | Meaning |
|---|---|
| `handoff.txt` | Human-readable conversation and exact goal |
| `route/context.owlpack` | Portable OWL v2 content |
| `route/target.json` | Inert provider API request shape |
| `route/loss-report.json` | Explicit source/target loss and consent |
| `handoff.owlroute` | Self-contained portable transfer archive with evidence |
| `manifest.json`, `READY.json` | Version, limitations and integrity receipts |

All written files are owner-only and the directory uses mode `0700` on Unix.
Verification independently reconstructs the request and readable text,
validates both ZIP formats and checks their exact SHA-256 receipts. It does not
authenticate the sender or contact any provider.

## Convert an exported conversation

For a selected official ChatGPT text export:

```sh
.venv/bin/owl-handoff list-chatgpt conversations.json /tmp/selected-index.json
.venv/bin/owl-handoff import-chatgpt conversations.json \
  YOUR_CONVERSATION_ID "Continue the selected conversation" \
  /tmp/selected.owlpack
.venv/bin/owl-mvp prepare owlpack /tmp/selected.owlpack \
  "Continue the selected conversation" /tmp/owl-selected-mvp \
  --provider gemini --model gemini-2.5-flash
.venv/bin/owl-mvp verify /tmp/owl-selected-mvp
```

The selected goal **must match** the archived OWL goal. Other accepted text
sources for `prepare` include `moirai-chat`, `codex-jsonl`,
`claude-code-jsonl`, `opencode-export`, and provider wire JSON:
`wire-openai`, `wire-openrouter`, `wire-anthropic`, `wire-gemini`.
These are **format adapters** only; neither valid vendor account data nor
native agent compatibility is implied. The `owl-route matrix` and
`owl-route check` commands describe supported tiers.

The initial conversion rejects unacknowledged loss. If an import explicitly
reports a supported loss such as source-only model metadata, inspect
`docs/ROUTE_SUPPORT_MATRIX.md` first and opt in to that exact category:

```sh
.venv/bin/owl-mvp prepare moirai-chat ./synthetic-moirai-chat.json \
  "Continue synthetic thread" /tmp/owl-consented \
  --provider openrouter --model google/gemini-3.1-flash-lite \
  --allow-loss source-model
```

Never blanket-acknowledge unknown loss. Unsupported tool calls, binary media,
message extensions and hidden reasoning cannot be carried as active target
operations by the text MVP. They fail closed rather than being silently replayed.

## Transfer, restore, and use

Copy `handoff.owlroute` through a private channel. On a trusted recipient:

```sh
.venv/bin/owl-route verify-bundle /path/to/handoff.owlroute
.venv/bin/owl-route unpack-route /path/to/handoff.owlroute /tmp/verified-route
.venv/bin/owl-route verify /tmp/verified-route
```

Paste `handoff.txt` into a compatible model interface, or have your **own**
authorized integration consume `route/target.json`. The `body` inside
`target.json` is a request body, not a permission to contact an API.
Any external inference, usage billing and output import must be separately
authorized and verified. A generic paid provider caller is not part of this
offline MVP.

## Security and acceptance

- No API keys, network requests, executed tools, agent account changes or
  background services. Existing Asya processes and production data untouched.
- Non-overwriting atomic directory publication, SHA-256 integrity receipts,
  ZIP limits, bounded file reads, fail-closed unknown content.
- Sender authenticity requires separately trusted signatures; SHA-256 alone
  does **not** authenticate provenance.
- Imported conversation plaintext remains in local files and ZIPs; use private
  directories and encrypt archives before sharing.
- ChatGPT real account exports and arbitrary proprietary agent sessions have
  **not** all passed independent real-user compatibility tests.
- Linux/macOS synthetic CLI supported; Windows acceptance is not claimed.
- Run unit tests, `ops/owl-release-gate.sh`, and
  `ops/owl-offline-wheel-smoke.sh` before treating a commit as releasable.
  A release tag without passing these checks is not an accepted MVP.

**Exit criteria:** fresh-process import → OWL v2 → model request + readable
handoff → independent ZIP/route verification → wheel installation →
GitHub CI, with explicit loss and limitations. A live native-agent migration
is an additional, separately gated milestone.
