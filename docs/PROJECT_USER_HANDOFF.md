# OWL: Reviewed project handoff — offline MVP

A complete, **no-network** CLI workflow for choosing a source project, inspecting exactly what will be exported, explicitly approving the disclosure, preparing a recipient request, and verifying the result. It supports four provider request formats: OpenAI, OpenRouter, Anthropic and Gemini.

## Example

In your **own synthetic/disposable project**, create a file `files.txt` listing only approved, relative UTF-8 file paths:

```text
CLAUDE.md
artifacts/claude_seed.json
```

Review the exact source file selection, immutable hashes and recipient disclosure **before** exporting:

```sh
owl-project-user preview ./project \
  --paths-file files.txt --source-file artifacts/claude_seed.json \
  --goal "Continue this offline project" \
  --provider gemini --model gemini-2.5-flash > preview.json
```

Inspect `preview.json` (file names and SHA-256 only, no file contents). Then acknowledge both disclosure risks and produce one new, never-overwritten package:

```sh
owl-project-user prepare ./project ./handoff \
  --reviewed-preview preview.json \
  --acknowledge-plaintext --acknowledge-provider-disclosure \
  --paths-file files.txt --source-file artifacts/claude_seed.json \
  --goal "Continue this offline project" \
  --provider gemini --model gemini-2.5-flash

owl-project-user verify ./handoff
```

**What happens:** the command re-reads the selected project into an isolated temporary OWL capsule; re-hashes *every* selected file, the exact goal and intended provider/model, checks the full reviewed preview and all fixed loss disclosures, then publishes the verified package atomically. If *any selected file* changes, it refuses and requires a new preview. No source files are overwritten.

After independently obtaining a provider-shaped response, continue to a second destination **only after acknowledging that the supplied response is not authenticated by OWL**:

```sh
owl-project-user next ./handoff ./provider-response.json ./next-handoff \
  --provider openai --model gpt-4.1-mini \
  --acknowledge-unverified-response

owl-project-user verify ./next-handoff
```

Each step preserves and validates the original selected source context and checked lineage. You may complete up to three model hops. There is no implicit API invocation, tool execution, or deploy.

## Security and honesty boundaries

- This is a **reviewed static artifact handoff**, not native agent/account/session migration. Imported tool effects, hidden reasoning, OAuth, skills execution, live automations, and production state are unsupported.
- Files are held in plaintext in the private handoff archive, and their contents will be included in a provider request *if the user later sends it*. Inspect selected data and destination disclosure policies first.
- Sensitive paths, common embedded credential patterns, symlinks, unsupported binary formats, oversized files and unexpected content fail closed via the existing capsule checks. A secret detector cannot guarantee all secrets are caught.
- Previews list names and hashes, not private contents. An external adversary who can modify both files and preview could still forge unauthenticated local records; this is not a digital signature or multi-user authorization protocol.
- No unapproved network calls, customer data migrations, or implicit tool/automation replay.
- CI tests include changed primary *and secondary* selected files, altered provider/goal/risk preview, missing acknowledgments, source immutability, unverified response refusal and real CLI invocation.

The previous [real Claude → Gemini → fresh Claude Code demonstration](REAL_SOURCE_TO_CODE_E2E_20261106.md) remains separate evidence of an actual provider-to-agent artifact transfer. This CLI deliberately does not equate request creation with a completed inference.
