# OWL — retain inert tool evidence across a continued agent conversation

**Alpha; offline evidence retention only.** A text-only agent continuation
cannot replay native Claude, Codex or Hermes tools, persist arbitrary shell
side effects, or restore credentials. Never describe preserved historical
tool records as tools executed by the new agent.

## Proven text-only path

The real synthetic interoperability proof is:

1. Google Gemini 3.1 Flash Lite makes a bounded OpenRouter call.
2. OWL verifies the four-message continuation, with model and usage receipt.
3. OpenAI GPT-4.1 mini receives the verified history and replies.
4. Genuine isolated Hermes v0.21.6 SessionDB imports the six-message history,
   then **its own agent loop makes one more real OpenRouter model call**.
5. Hermes returns eight messages in a native DB; OWL independently verifies
   and exports the eight-message history. No production Asya code is touched.

Evidence: GitHub Actions run
[42019416675](https://github.com/vsdsgn/open-work-ledger/actions/runs/42019416675),
two-model source run
[42007632549](https://github.com/vsdsgn/open-work-ledger/actions/runs/42007632549).
The provider reports $0.00017025 for the third model call (459 input and
37 output tokens). No cryptographic provider-origin signature exists.

This is a live *text* handoff; it does not prove original Claude session
resumption or a native tool grant migration.

## New inert tool-evidence carry-forward

`owl-inert-tools reattach` takes a **previously verified**
`owl-route project-owl-text` directory and a **separately verified**
text-only continuation OWL archive. It reconstructs a new OWL archive that
preserves the source tool-event records as opaque historical evidence, without
ever exposing them to the destination model or executing the old commands.

```sh
owl-route project-owl-text original-with-completed-tools.owlpack \
  ./tool-text-source --acknowledge-tool-loss

# Continue with your separately authorized provider/agent.
# Supply an OWL archive containing the full original visible prefix plus
# explicit new user/assistant turns. This command does not call any model.
owl-inert-tools reattach ./tool-text-source continued-text.owlpack \
  ./verified-continuation --acknowledge-inert-tools
owl-inert-tools verify ./verified-continuation
```

The output contains exact original source and text archives, original loss and
READY receipts, returned text archive, a *new* OWL archive that reattaches
source tool records, and independent continuation receipts.

**Requirements and fail-closed behavior:**
- The source text handoff must be a full, verified OWL projection with
  explicitly acknowledged *finished* tool evidence.
- New dialogue must preserve the original visible prefix exactly, and add
  complete user/assistant pairs; no injected tool/system/developer turns.
- Historical tool records remain semantically identical. Executions are
  not replayed or newly authorized.
- Source and destination media/attachments are not silently carried.
- No provider connection, credentials, paid inference, or native resume.
- All output is local plaintext; owner-only files; use an encrypted channel
  before sharing; SHA-256 is integrity, **not** sender authentication.
- No support for pending asynchronous tools or applying historical file edits
  to another filesystem.

**Acceptance gap:** Real Claude Code source history has been imported in an
isolated private fixture, but live provider continuation from the full
14-message source and actual controlled tool execution inside a target agent
remain outside this proof. Genuine native tool state needs per-tool capability,
permission and side-effect reconciliation before it may be enabled.
