# Compatibility and loss policy

`owl formats` is the machine-readable source of truth.

| Input | Supported subset |
|---|---|
| `owlpack` | OWL v2 text envelope; exact original goal |
| `moirai-chat` | Generic text turns; possible model metadata loss |
| `codex-jsonl` | Selected completed visible turns, no tool execution |
| `claude-code-jsonl` | Selected completed visible turns, no native state |
| `opencode-export` | Strict session text, no unsupported metadata |
| `wire-openai` | OpenAI chat-completions text |
| `wire-openrouter` | OpenRouter text |
| `wire-anthropic` | Anthropic Messages text |
| `wire-gemini` | Gemini generateContent text |

Outputs: `openai`, `openrouter`, `anthropic`, `gemini`. Default
output is **inert JSON**. The optional explicit `owl live` command supports
only verified OpenRouter handoffs to `google/gemini-3.1-flash-lite` or
`openai/gpt-4.1-mini`; it does not support live native sessions or the
other provider credentials. `owl retask` preserves all finished text
messages and deliberately changes the goal in a fresh archive. It does not
migrate native agent state or automatically spend money. Some otherwise valid conversations fail if
roles, tools, media or message states cannot be represented. Detected metadata
loss is rejected by default; opt in only after reviewing the exact class.

**Not guaranteed:** any full consumer account import; native session,
memory, filesystem, hidden reasoning, binary attachments, credentials,
MCP connections, tool replay or autonomous long-running agent state.
