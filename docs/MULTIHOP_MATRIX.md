# OWL 3-hop interoperability matrix (offline)

Run:
```sh
owl-matrix --new-report ./matrix.json
owl-matrix --verify-report ./matrix.json
```

This deterministic **synthetic** test exercises all **64 routes** of three
successive hops through four independent **API adapters**: OpenAI, OpenRouter,
Anthropic and Gemini. OpenRouter is a gateway interface, not a fourth
independent LLM vendor. The tool uses OWL's real `bridge.prepare`,
`verify_prepared`, `accept` and `verify_accepted` implementations to
exercise 192 adapter-to-adapter continuations.

At every hop, OWL must:

- Deliver the previous assistant's *exact* JSON artifact text to the
  next provider-native request, not a paraphrase or re-serialized guess.
- Preserve project name, three immutable requirements
  (persistent IDs, idempotent completion and no network), append a
  monotonically increasing revision and bind it to SHA-256 of its parent.
- Verify both the provider request and supplied response checkpoint,
  original transcript prefix, output package and absence of tools/media.
- Reject malformed JSON, changed invariants, missing prior assistant
  text, unexpected role structures and corrupted checkpoint receipts.

All response bodies are **hard-coded synthetic fixtures**, not outputs from
real model inference. No network, paid tokens, accounts, OAuth, model
execution, native session state, or file side effects. The CLI stores only
a compact metadata report, with owner-only permissions and no overwrite;
`--verify-report` reruns the deterministic matrix before accepting the
report. A local digest is integrity, not identity/authenticity.

Existing **real** separate acceptance tests remain:
- Gemini Flash Lite -> GPT-4.1 mini (GitHub run 42007632549), with exact
  provider transcript continuity verified by OWL.
- The original two real model turns imported into genuine Hermes and a
  further real provider invocation (run 42019416675).
- Fresh Claude Code authored a synthetic Pocket Tasks input separately,
  and separately continued the merged Gemini/GPT results. It did NOT
  author the input originally sent to Gemini. That merged experiment's
  final file-verification tool operation was blocked, so its final output
  is not claimed independently accepted.

## What still remains for product MVP

True user-facing ANY-supported LLM -> ANY-supported LLM with
heterogeneous real live model calls, user-approved account connectors,
structured file artifacts, versioned semantic diffing, genuine target
agent tools, authorization and side-effect reconciliation, and
privacy/retention guarantees. This matrix only proves deterministic
text-JSON data fidelity of four currently implemented API adapters.
