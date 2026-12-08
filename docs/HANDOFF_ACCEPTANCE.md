# OWL handoff acceptance and deployment gate

This runbook is for **isolated, non-production** validation of the Open Work Ledger (OWL) portability path. Do not infer live Asya deployment from CI success.

## Verified today

- PR #14: OpenRouter optional assistant metadata parsing; five-job CI passed.
- PR #15: synthetic OpenRouter reply -> OWL v2 bundle regression; five-job CI passed.
- Hermes staging and local fake-model loopback are exercised in CI. These are not a real provider-to-live-Asya test.

## What the real OpenRouter test did and did not establish

A single user-authorized paid request on 2026-10-30 reached OpenRouter, but the strict parser rejected the returned assistant-message structure. No successful OWL return archive was produced. The original provider response shape is **not yet verified**. Do not claim the optional metadata fix necessarily covers it. Do not automatically retry the POST.

## Next acceptance gates

1. **Redacted provider fixture**: Obtain a nonsecret copy of the actual response shape, without credentials, private prompts, hidden reasoning, or user content. Preserve only field names, JSON types and synthetic placeholders. If original raw response was never saved, record this as unavailable rather than reconstructing it.
2. **Offline parse and archive**: Add a test that uses the redacted shape, verifies strict fail-closed handling, appends a synthetic assistant turn, produces an OWL v2 archive and validates it with the independent reader.
3. **Explicit paid approval**: Only if the offline shape cannot resolve the issue, request separate authorization for a new bounded provider call. Enforce the reviewed lifetime key cap and single-attempt marker. Never use an uncapped or monthly $50 key under the lifetime-capped workflow.
4. **Staging runtime**: Verify OWL export -> import -> resumed turn -> OWL return in a disposable Hermes/Asya environment, without production messages, credentials or tools.
5. **Production readiness**: Require a reviewed rollback plan, secret isolation, audit evidence and a distinct human approval. No automated promotion from this workflow.

## VPS access when restored

- Read-only inventory first: repository checkout, revision, service status and available disk.
- Compare VPS revision to GitHub main. Do not overwrite uncommitted changes.
- Run offline tests and staged import/export before considering service changes.
- Keep the production Asya process running unless an approved deployment window and rollback exist.

## Evidence and archival

Record commit SHA, CI run URL, test results, archive hash and known limitations. Keep raw provider responses, secrets and personal chats out of GitHub artifacts and CI logs. Vault is the intended knowledge destination, but an archive is not considered uploaded until the destination confirms the write.
