# Shunt native Claude Code A/B — measured results (2026-11-03, Bangkok)

## Scope

Identical synthetic Cache source (~418–419 lines), Claude Code 2.1.302 routed through the existing OpenRouter GitHub Actions secret with a verified $50 key cap. No user or EMCD source was sent. Staging only; no changes to global Claude/Asya/Hermes settings.

### A/B 1 — source verification allowed

Run: https://github.com/vsdsgn/open-work-ledger/actions/runs/41497391923

| Measure | Direct Read | Shunt Gemini + Claude |
|---|---:|---:|
| Answer fact checks | 5/5 | 5/5 |
| Claude list-rate + Gemini provider billed USD | $0.1119688 | $0.15109995 |
| Wall time | 5.119 s | 12.400 s |
| Gemini receipt | None | $0.00089495 |

**Outcome:** delegated answer **34.95% more nominal cost**, **142.23% longer latency**. Claude performed two targeted source re-reads after seeing the summary. This is expected if source verification is important for correctness.

### A/B 2 — summary sufficient for a read-only explanation

Run: https://github.com/vsdsgn/open-work-ledger/actions/runs/41498085696

| Measure | Direct Read | Shunt Gemini + Claude |
|---|---:|---:|
| Answer fact checks after citation parser fix | 5/5 | 5/5 |
| Claude list-rate + Gemini provider billed USD | $0.2847642 | $0.10606198 |
| Wall time | 4.093 s | 11.687 s |
| Gemini receipt | None | $0.001873975 |

**Outcome:** delegated answer is **62.75% cheaper at nominal list rates**, but **185.54% slower**. The CI job reported invalid initially because the citation grader accepted 'Line 5' but not correctly cited 'synthetic_cache.py:5'. This was a validator false negative, not a defective answer. Fixed grader and added offline regression tests in commit `61bd6e4`; regrading these existing responses avoids paid retries.

### Important accounting limitations

- Claude Code's `total_cost_usd` is a **list-rate estimate**, not the independently settled OpenRouter invoice. Do not report nominal comparisons as actual billed savings.
- OpenRouter key remaining-balance checks are asynchronous and may incorporate concurrent requests: direct showed no immediate balance change; the second trial showed a decrease of $0.00738656 across the routed segment. That delta cannot be reliably attributed to one invocation.
- Only two one-pair tests were completed, with different prompts; no claim of statistically stable average or causal optimization outside these test fixtures.
- The hook is not appropriate as an unconditional router for every 350+ line file. It adds model latency and may trigger verification calls that erase savings.
- When editing code or analyzing risky operations, use original source/targeted reads, not AI summaries as authoritative.

## Recommendation / rollout gate

**NO-GO on universal production Shunt auto-routing.** Keep project-local `observe` mode, and consider explicit on-demand summarization only for low-risk, read-only bulk explanations when latency is unimportant. Measure a broader, representative task distribution before enabling automatic routing in Asya/Hermes.

All experiments were performed on synthetic source with the existing capped OpenRouter secret; no secret values logged or copied to VPS.
