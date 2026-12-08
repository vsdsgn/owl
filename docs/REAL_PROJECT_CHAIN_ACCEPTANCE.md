# OWL — independent acceptance of a three-model project-artifact pilot

**Scope:** A private, synthetic Pocket Tasks coding/specification project.
**Date:** 2026-11-06. **Status:** Offline verification of recorded real-model evidence passed.
**Not:** consumer-account migration, full agent/tool migration, production deployment, or portable authentication.

## Reproduce on the authorized isolated VPS

```sh
cd /opt/owl-isolated/staging/owl-cross-llm-code-20261106
PYTHONPATH=. python3 -m workledger.project_chain_acceptance \
  /opt/owl-isolated/staging/owl-cross-llm-artifacts-20261106
PYTHONPATH=. python3 -m unittest discover -s tests \
  -p 'test_project_chain_acceptance.py' -v
```

The verifier independently checks:
1. Recorded OpenRouter **Gemini Flash Lite → GPT-4.1 mini** source, returned OWL archives, model IDs, request/response receipts and visible 6-message context continuity through the existing strict verifier. Two paid model calls are *recorded*, not repeated.
2. The two materialized `.md` files match the exact corresponding model output **plus one trailing newline**. This known newline normalization is explicit, not silently labeled byte-identical.
3. The saved upstream archive hashes, project provenance, reported model usage, origin markers and the source seed digest.
4. A Claude Code CLI **real-model completion record** with no recorded error and a separately verified created `artifacts/claude_resolution.json`. Three original requirements are still present.
5. The independently generated before/after workspace ledger: **one file created, zero modified/deleted, four originally tracked artifact files unchanged**. The additional two project documents (`README.md`, `CLAUDE.md`) are byte-compared directly.
6. The destination has exactly one new file and six unchanged originals; no unexpected file additions.

Success output: `VERIFIED_REAL_MODEL_PROJECT_ARTIFACT_HANDOFF`.

### Important limitations

- The Claude-authored source seed exists, but **was not sent in the Gemini request**. Therefore this is a Gemini → GPT → Claude continuation *with an accompanying Claude seed artifact*, not a demonstrated source-Claude → Gemini → GPT → destination-Claude roundtrip. The verifier explicitly emits `source_claude_seed_sent_to_gemini: false`.
- The provider completion records come from a previously saved private run. Local verification cannot cryptographically prove vendor origin, or establish original payment/account identity.
- Claude ran as a real CLI agent for the destination task, but **native agent session/account migration, tool state, OAuth, external automations and deployment settings did not migrate**. There is no production cutover.
- The new acceptance command is **specific to this Pocket Tasks pilot**; it is not a generic user data importer. The 6 extra unit tests use synthetic archive fixtures and mock only the prior OpenRouter receipt validator; the complete recorded pilot invokes the real validator on VPS.
- SHA-256 and manifests authenticate byte consistency against the saved local evidence, not its author or an adversarial replacement of all evidence. Keep the private pilot unshared and isolate signing keys.
- No model/provider network calls during verification. Reported chain cost: $0.00056810; recorded Claude completion: $0.00239811; combined: **$0.00296621**. This is evidence from prior runs, not a new charge.

## Next product acceptance gates

1. **Real source seed → real target continuation:** ensure the exact original source Claude artifact enters the next model request, and verify each intervening model's returned context/asset hashes. The existing recorded pilot does *not* meet this gate.
2. **User-facing flow:** choose a supported source agent, select approved files and context, preview losses/capabilities, transfer to a recipient agent, execute one sandbox task, and return a diff plus verifier receipt.
3. **Native agent adapters:** distinguish *text/context accepted*, *file restore accepted*, *native history accepted*, and *native active tool workflow resumed*. Only claim individually proven capabilities.
4. **Security:** explicit destination consent, refusal of credential export, sandbox tool execution, opt-in side effects, project allowlists, rollback/idempotency for deployed automation.
5. **Release:** clean branch and reproducible CI, independent host verification, private evidence retention, documentation and signed release. Never publish Design Bro corporate data or transfer to a different Claude tenant without company approval.

Project goal remains **in progress**. This acceptance closes the previously pending recorded Pocket Tasks Claude artifact verification only.
