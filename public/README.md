# Open Work Ledger (OWL)

**Local-first, verifiable context portability for supported AI models and agents.**

OWL converts an approved local conversation export into a portable archive,
a human-readable handoff, and an inert OpenAI/OpenRouter/Anthropic/Gemini
request. Unsupported content is rejected; representational loss requires an
explicit acknowledgement. **No model is contacted by the default CLI.**

**Status:** 0.2.0a1 public-preview. Python 3.11+. License: MIT.

## Install and try

```sh
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/owl doctor
.venv/bin/owl formats
.venv/bin/owl demo ./owl-demo --to anthropic --model claude-sonnet-4-5
.venv/bin/owl verify ./owl-demo
.venv/bin/owl inspect ./owl-demo
```

`owl-demo` must be a new directory. For a verified selected OWL v2 source:

```sh
owl convert --from owlpack --input ./selected.owlpack \
  --goal "Continue this task" --to openrouter \
  --model google/gemini-3.1-flash-lite --output ./private-handoff
owl verify ./private-handoff
```

Outputs include `handoff.txt`, `handoff.owlroute`,
`route/context.owlpack`, `route/target.json`,
`route/loss-report.json` and verifiable receipts.

Supported inputs include OWL, selected Claude Code/Codex/OpenCode text
exports, generic chat and four strictly parsed provider wire formats. For a
ChatGPT `conversations.json` export use `owl-handoff list-chatgpt` and
`owl-handoff import-chatgpt` to select **one conversation** before converting.
See [compatibility](docs/COMPATIBILITY.md).

**Privacy:** generated archives contain plaintext conversation content.
Store privately and encrypt when sharing. Never upload personal exports to
public issues or CI. SHA-256 protects integrity, not sender authenticity.

**Optional live provider:** `owl live` performs **one** explicitly approved
OpenRouter API call from a previously verified `owl convert`/ `owl demo`
package targeting OpenRouter. This requires `OPENROUTER_API_KEY` in the
environment, three consent flags, and a provider-side capped key. It supports
only two reviewed low-cost models. For a key capped at $1 or less:

```sh
owl demo ./owl-openrouter-demo --to openrouter --model google/gemini-3.1-flash-lite
export OPENROUTER_API_KEY="your-key-in-your-own-terminal"
owl live ./owl-openrouter-demo --output ./live-evidence \
  --confirm-paid --acknowledge-context --acknowledge-reasoning-loss \
  --max-key-cap-usd 1
owl verify-live ./live-evidence
```

To hand the completed answer to another supported text model, explicitly
set a new objective and create a new verified route:

```sh
owl retask ./live-evidence/returned.owlpack \
  --goal "Review the previous answer critically" --output ./next.owlpack
owl convert --from owlpack --input ./next.owlpack \
  --goal "Review the previous answer critically" \
  --to openrouter --model openai/gpt-4.1-mini --output ./next-route
```

A second `owl live` requires **another** explicit confirmation and can
incur a second charge. There is no automatic autonomous loop.

Never paste credentials in chat, screenshots, issues or shared shell history.
A POST can still be charged if an error or timeout occurs: OWL **never
retries automatically**. The $0.25 reported-cost threshold is checked
*after* the POST, not a guaranteed per-request hard billing cap.
See [security](SECURITY.md).

**Not included:** consumer account import, native agent process/memory/tool
migration or autonomous orchestration. Native Hermes/Codex research remains
separately gated and is **not part of this public core**.
See [architecture](docs/ARCHITECTURE.md).

Run `python3 -m unittest discover -s tests -q` before contributions.
Read [contributing](CONTRIBUTING.md) and [security](SECURITY.md).
