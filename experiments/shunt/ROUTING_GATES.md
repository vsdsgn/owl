# Shunt routing acceptance gates

1. The hook may intercept only `Read` on files inside a staging allowlist, larger than 350 lines. Targeted Read must pass.
2. In `observe`, record metadata only and let Read through.
3. In `enforce`, deny a full Read but allow targeted Read.
4. Future `route` must return a cited, bounded summary before denying the original Read. On any failure, allow original Read (fail open).
5. Keep model output untrusted. Never include source content or credentials in the audit log.
6. Use a capped existing OpenRouter key, one request without retries, and report provider usage and whole-task cost.
7. Verify summary correctness and time-to-answer against ordinary Claude Code reading, not only raw token counts.
8. Do not modify global Claude settings or Asya/Hermes production during staging tests.

State: workflow infrastructure and synthetic A/B tool exist, but live paid A/B has not run and current VPS hook does not perform automatic delegation.
