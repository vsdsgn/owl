# Provider response: visible-text import with **explicit** reasoning loss

The strict OWL parser rejects OpenRouter/OpenAI chat responses containing
nonempty `reasoning_details`. This is deliberate: those contents are
**not** part of the plain visible conversation history and must not be
silently flattened into ordinary messages.

For a **caller-authorized, locally saved, complete JSON provider response**,
there is a separate opt-in:

```sh
owl-provider-response openrouter \
  ./existing-context.owlpack ./private-supplied-response.json \
  ./new-private-output --allow-reasoning-loss

owl-handoff inspect ./new-private-output/context.owlpack
owl-interop project anthropic ./new-private-output/context.owlpack \
  fixture-model ./outbound-request.json
```

Without `--allow-reasoning-loss`, nonempty `reasoning` or
`reasoning_details` causes an error before any output is published. With
explicit opt-in, the **visible assistant text** is copied to the OWL v2
conversation; hidden reasoning *values* are not copied or logged. The loss
report discloses **field names** that were dropped, whether explicit loss was
accepted, and cryptographic hashes of the raw response and visible text.
Full provider response portability remains **false**, including when there
is no hidden reasoning: token/cost fields and vendor response metadata
are not reconstructed in the context. Refusals, tool calls, audio/media,
unknown message fields, incomplete/multichoice output, and nontext responses
still fail closed.

Output is a private `context.owlpack`, metadata-only `loss-report.json`,
and `READY.json` last. Existing destination directories/symlinks are not
overwritten. No source credentials, HTTP requests, paid inference, or tool
replay are performed. The supplied response **is not cryptographically
authenticated**; this command cannot confirm that it came from OpenRouter.

**Important live-incident limitation:** The OpenRouter one-shot test on
November 1, 2026 persisted only a *redacted response shape*, not its full
response. Therefore it **cannot be used as input** to this general command.
A separate, narrow recovery tool (`owl-openrouter-recovery`) can reconstruct
**only** the fixed public synthetic marker after verifying its SHA-256 against
the shape-only receipt. It does not recover arbitrary text, hidden reasoning,
or full model output.

For future real experiments, preserve a user-approved response only in a
trusted, private environment and sanitize secrets; never write raw provider
content to CI logs or public issue comments.
