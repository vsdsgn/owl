# Shunt — isolated bulk-read pilot for Claude Code

Status (2026-11-02): **staging only**. No paid A/B result; no production rollout.

## What is implemented

- `shunt.py`: allowlisted `Read` hook, >350-line threshold, offline index, opt-in OpenRouter summary, token/cost receipt, no retries.
- `hook_router.py`: optional automatic model delegation. Only when **all** of `SHUNT_PILOT_ENABLED=1`, `SHUNT_PILOT_MODE=route`, `SHUNT_PILOT_AUTOROUTE=1`, and `SHUNT_PILOT_NETWORK=1` are set; otherwise allow ordinary reads.
- Only allowlisted code/text files are eligible. Hidden files, symlinks, credential filenames, large payloads and outside-root paths are excluded.
- If the provider is unavailable, an answer is empty, a provider receipt is missing, or source citations are absent, the original `Read` runs normally. A successful route returns an explicitly untrusted model summary via Claude's hook denial reason and tells Claude to verify exact source lines before editing.
- `test_shunt.py` and `test_hook_router.py` cover both fallback and routing behavior with **mock** responses and no paid requests.
- `ab_probe.py` and a manual GitHub Actions workflow stage a separate synthetic baseline-vs-delegated A/B. This is **not** a direct measured Claude Code bill reduction.

## Installation boundary

VPS isolated directory: `/opt/owl-isolated/staging/shunt-pilot-20261102`.
It has a local project hook in **observe** mode; global Claude, live Asya and Hermes are unchanged.

To exercise the automatic hook offline:

```bash
cd /opt/owl-isolated/staging/shunt-pilot-20261102
python3 -m unittest discover -s . -p 'test_*.py' -q
```

No key values belong in Git or logs. The real OpenRouter key currently exists as `OWL_OPENROUTER_TEST_KEY` in GitHub Secrets; it is **not** automatically available to the VPS. Only send permitted synthetic/personal sources to third-party models and verify the provider-side limit before running paid requests.

## Acceptance before production

1. One completed, authorized paid A/B with provider-reported tokens, cost and latency, plus manual semantic accuracy review.
2. A separate Claude Code end-to-end run that confirms the hook summary actually reduces **whole-task** cost and does not increase corrections or latency unacceptably.
3. Confirmation of repository/data ownership and external-model permissions.
4. Explicit rollout decision after those measurements.

Do not mistake an offline fixture test or API token estimate for proven savings.


## Real synthetic validation — 2026-11-02

- A/B run: https://github.com/vsdsgn/open-work-ledger/actions/runs/41466021204
  - Three real OpenRouter requests, provider-reported total spend **$0.0015735**.
  - Baseline Sonnet: 4,755 input / 171 output tokens / 5.740s; provider `usage.cost=0`.
  - Gemini read: 5,796 input / 83 output tokens / 2.145s; billed $0.0015735.
  - Sonnet review: 153 input / 96 output tokens / 2.071s; provider `usage.cost=0`.
  - Static list-price estimate: baseline **$0.01683** vs delegated **$0.0034725**, or **79.37% nominal savings** and **26.55% API latency improvement**, on this *one* synthetic question. The nominal figures are **not billed savings**: the Sonnet provider charges were reported as zero, so comparing actual billed spend does not prove savings.
- Shunt hook live one-call run: https://github.com/vsdsgn/open-work-ledger/actions/runs/41467465880
  - Actual `Read` hook handler invoked with a 412-line synthetic fixture; returned denied original full read with a cited Gemini summary.
  - Provider cost **$0.00183525**, tokens **5,643 input / 283 output**. Answer correctly identified cache key, 300-second expiry, missing write API and invalidation with line citations.
  - This proves the model delegation code path, not yet a full interactive Claude Code task or sustained production economics.
  - 0 real project files transferred, no keys logged, no automatic retries.

**Next gate:** test within an actual isolated Claude Code session against a normal direct-read control, then assess the full-task cost, latency, and edit correctness before any production integration.


## Native Claude Code matched A/B — 2026-11-02

[Run 41497391923](https://github.com/vsdsgn/open-work-ledger/actions/runs/41497391923) successfully completed **two real Claude Code sessions** using the same OpenRouter GitHub secret and same 418-line synthetic task:

| Metric | Direct Read | Shunt to Gemini |
|---|---:|---:|
| Task cost (Claude CLI list-rate + Gemini charge) | $0.1119688 | $0.15109995 |
| Wall time | 5.119s | 12.400s |
| Ground truth checks | 5/5 | 5/5 |
| Gemini billed subcall | $0 | $0.00089495 |

**Result: Shunt was 34.95% costlier and 142.23% slower at this scale.** It caused Claude to perform additional targeted verification reads, so token savings from summarizing source did not translate into whole-task savings. These are *nominal task costs*, not audited OpenRouter billing for the Claude subcalls. This one synthetic comparison does not demonstrate general efficacy.

**Rollout decision:** remain staging/observe only; do not enable for all reads. The experimental router has a defensive default gate of **>=900 lines AND >=32768 bytes** before permitting autoroute, which has not yet demonstrated positive whole-task economics. Small-file routing from this benchmark should be skipped; no production rollout is authorized.

Native A/B runner: `experiments/shunt/native_pair_github.py`; GitHub workflow: `.github/workflows/shunt-native-pair-20261103.yml`. Files are synthetic; spending is capped per Claude invocation. The next validation should examine larger files and actual billing with multiple repeated tasks, and reject the feature if overall quality-adjusted savings are not positive.
