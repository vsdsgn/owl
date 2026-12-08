# OWL route support matrix: capability claims (alpha, 2026-11-03)

**Product requirement:** any *supported* source LLM/agent -> OWL -> any
*supported* destination LLM/agent. Current OWL is an offline, strict-text
portability layer. A generated vendor request is NOT a completed model call,
and a JSONL file is NOT proof of actual Codex/Claude runtime session resume.

## Commands

```sh
owl-route matrix
owl-route check codex-jsonl request-anthropic --require offline-text
owl-route check codex-jsonl request-anthropic --require native-resume
owl-route convert codex-jsonl ./approved-session.jsonl 'Continue task' \
  request-anthropic ./new-route --model example-model \
  --allow-loss source-metadata --require offline-text
```

`check` returns machine-readable JSON with `can_proceed`,
`verification_basis`, `target_output_class`, `refusal_reason`, and
explicit booleans for native resume, provider calls and account migration.
`matrix` lists all 9 inbound x 6 outbound = **54 combinations** of
**synthetic, restricted-text projections**. It explicitly reports
`verified_native_resumes: 0`, `verified_live_provider_routes: 0`.

## Conversion requirements

| --require flag | Current result | Meaning |
| --- | --- | --- |
| `offline-text` | Allowed subject to text/role/loss checks | Project to OWL, generic chat, or inert API request |
| `native-resume` | **Refused** | No native target runtime task continuation proof |
| `live-provider` | **Refused** | No provider call; only staged request files |
| `consumer-account` | **Refused** | ChatGPT/Claude consumer account history import unsupported |

An unsupported requirement is refused **before reading the source or writing
a destination**. This is separate from the existing loss-consent gate:
even if `--allow-loss source-metadata` is explicitly set, it does not
allow a native-resume claim or execute imported tools. Default `offline-text`
retains the existing behavior and versioned route receipts.

One narrower opt-in synthetic Codex agent loopback now completes a new turn via a local scripted provider and returns to OWL. This result does **not** extend to arbitrary pairwise native runtime resume, real model inference, paid transports or consumer account migration. See [CODEX_AGENT_LOOPBACK.md](CODEX_AGENT_LOOPBACK.md).

This matrix intentionally reports the **lowest independently verified tier**.
It is not a dynamic detection of installed provider versions, a quality score,
a promise of support for multimodal messages, or a claim that all historical
exports are parsable. The 54 fixtures are examples of narrow, strict inputs.
Many real transcripts contain unsupported tool events, hidden content, files,
branches, or account-only memory and will be rejected, not flattened.

## Acceptance for a higher tier

A native target may be promoted only after an actual target runtime recognizes
the imported session, hydrates its original turns and continues the task in a
disposable profile with safe tool limits, followed by an independent export to
OWL and a measured loss inventory. For live providers, an explicitly authorized
and budget-limited API request plus independently validated response is needed.
Consumer-account import remains unsupported unless the vendor offers and
accepts an authenticated import flow. See
[NATIVE_AGENT_ACCEPTANCE.md](NATIVE_AGENT_ACCEPTANCE.md).

`tests/test_route_support.py` verifies every pair has unambiguous claims,
refusal of three unproven capability levels across 54 pairs, no source read or
destination creation on refusal, CLI JSON output and normal offline behavior.
Installed-wheel smoke independently checks `matrix` and `check`.
