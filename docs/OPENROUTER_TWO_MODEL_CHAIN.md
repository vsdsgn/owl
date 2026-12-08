# OWL: two live model turns with a verified context boundary

**Experimental opt-in proof, not a universal migration.**

This scenario uses *two real OpenRouter-paid model requests* on a **strictly
synthetic** task. The first model drafts a minimal app specification. OWL
records a verified text-only continuation. The second model receives the
complete, exactly preserved dialogue and performs a critical review.

Models are pinned:
1. `google/gemini-3.1-flash-lite` (draft)
2. `openai/gpt-4.1-mini` (review)

Both are accessed via OpenRouter. No real Claude history, secrets, Asya state,
private documents or tool events are included in the prompts.

## Execution

This is **NOT** a scheduled workflow. In GitHub Actions, choose the existing
workflow `OWL OpenRouter One Paid Probe`, choose the manual dispatch input
`TWO_MODEL_SYNTHETIC_CHAIN`, and explicitly run it. It reads the existing
`OWL_OPENROUTER_TEST_KEY` repository secret only in the isolated job.
No key is stored in OWL archives. Each step checks the provider-side key
limit (at most $50 current period, management/provisioning keys disallowed,
BYOK included) by a free GET. Each POST is capped to 280 output tokens,
one attempt only, no streaming, tool execution or retries. A receipt is
written before each paid attempt.

The provider's reported cost must be <= $0.25 **per request** to mark
successful evidence. This is checked **after** a request, so it is not a
hard per-call billing limit. The actual provider-side key allowance is
$50 per billing period. No claim of a lifetime $50 cap is made.

## What to verify

The job runs `python -m workledger.openrouter_two_model_chain
$RUNNER_TEMP/owl-two-model-synthetic-evidence --confirm-two-paid-calls`
and then, in a separate process, `--verify-only`.
The bounded synthetic artifact is available for seven days.

Expected evidence inventory:

- `source.owlpack` — identical deterministic 2-message synthetic seed
- `first/attempt.json`, `first/provider-shape.json`,
  `first/returned.owlpack`, `first/receipt.json`
- `second/attempt.json`, `second/provider-shape.json`,
  `second/returned.owlpack`, `second/receipt.json`

The first returned archive has four text turns; the second has six.
The second request must include the complete first answer as a preceding
assistant turn; the verifier checks exact prefix preservation and byte
digests, not merely matching counts. It also checks model identity, token
and usage reports, source hashes, reasoning-loss receipts, and that no tools
or native sessions have been resumed. Offline verification makes **zero**
network calls.

On an uncertain timeout or crash, do not replay a failed stage automatically.
The `attempt.json` marker deliberately records outcome unknown. Provider
responses are not cryptographically signed; SHA-256 only validates internal
consistency and transferred bytes. Authenticity remains unproven without an
independent signed provider receipt.

## Limitations

- Real text inference is proven only for the exact model names and API
  response structures observed in a successful run.
- No native account migration, memory import, hidden chain-of-thought,
  MCP tool state, token cache or worktree effects are transported.
- A **synthetic** cross-model continuation cannot validate a real private
  agent session or user account export.
- A successful result means *text-in/text-out continuation with two real
  providers behind one OpenRouter API*, not native independent agent
  executors. Next milestones: real scoped agent tool execution and
  separately authorized private-history handoff.


## Real model replies → actual native Hermes agent, no extra paid inference

The second manual mode `HERMES_TWO_MODEL_REPLAY` downloads the already
recorded, **synthetic** live two-model evidence from run `42007632549`
(default; can be set to another run of the same strict fixture).

Before importing Hermes, OWL verifies the exact source fixture, both model
identities, preserved six-message transcript, costs, token counts and
provenance receipts. The script
`interop/hermes_real_model_chain_e2e.py` then uses the pinned genuine
NousResearch Hermes v0.21.6 native `SessionDB.import_foreign_history` API
and its real `AIAgent.run_conversation` loop. Hermes must send **both**
actual provider-written visible answers to its **127.0.0.1 scripted mock
model** in the next turn, persist the mock reply, and re-export the combined
history to an independently verified OWL archive, including a second-process
CLI export.

This replay does **not** call any external LLM or execute tools, and it does
not install or use Asya's production database. GitHub job permissions are
restricted to `contents: read` and `actions: read`; no OpenRouter secret
is supplied to the Hermes job. Hermes source is pinned to the reviewed
commit rather than downloaded at an unpinned moving release.

A pass proves cross-provider text history can be consumed by an actual
separate agent runtime and returned through OWL. It does not prove native
migration of the original Claude/Codex session or model-powered Hermes
execution (its new turn intentionally uses a loopback mock model).


## Actual acceptance results — 2026-11-05

- GitHub [live two-model run 42007632549](https://github.com/vsdsgn/open-work-ledger/actions/runs/42007632549):
  `VERIFIED_TWO_REAL_MODEL_TEXT_HANDOFF_EVIDENCE`, 2 input messages,
  6 returned, two real OpenRouter-model calls. Provider-reported total
  **$0.0005681** ($0.0002485 Gemini and $0.0003196 GPT-4.1 mini).
  The exact six-turn artifact was independently downloaded and validated on
  the owner's Mac, with zero network calls during that second check.
- GitHub [Hermes replay 42009278978](https://github.com/vsdsgn/open-work-ledger/actions/runs/42009278978):
  `REAL_PROVIDER_CHAIN_TO_NATIVE_HERMES_LOOPBACK_VERIFIED`,
  real Hermes agent runtime, 6 imported messages, **8 exported messages**,
  one localhost model response, **zero** additional external model calls,
  **zero** tools executed and no production DB access.
  The first Hermes replay exposed JSON-string escaping in the test assertion
  and a duplicate configuration stanza; both were fixed in `892beba`
  before this successful replay.
- Both hosted CI runs for `892beba` passed: `42009262896` and
  `42009250472`.

This is evidence of **live provider-to-provider text transfer followed by
isolated native agent-context consumption**, *not* native Claude/Codex state
migration or a third real-model agent turn. All provider billing figures are
reported by OpenRouter rather than independently audited charges.

## Experimental native Hermes THIRD real-model turn (explicit opt-in)

The new workflow mode `HERMES_NATIVE_ONE_REAL_TURN` uses the already verified
**synthetic** two-model artifact and its real Gemini/GPT-4.1-mini answers.
It imports the six-message OWL history into an isolated genuine Hermes agent,
then asks Hermes to continue with **one live low-cost Gemini Flash Lite model
turn**, through a strict localhost gateway forwarding to OpenRouter.

The workflow **first runs a full Hermes mocked-provider exercise** (native
SessionDB, genuine AIAgent, guarded localhost HTTP, persisted response and
independent OWL return), *with no paid model calls*. The real call is permitted
only if this full mock acceptance succeeds. The secret
`OWL_OPENROUTER_TEST_KEY` is supplied only to the explicitly opted-in real
step, removed from the process environment before Hermes is loaded, and never
included in the HTTP request body or OWL output.

Guards: provider key <=$50 **current period** (not lifetime), dedicated
non-management key, no automatic retry, one POST allowed, 200 output tokens,
16KiB request cap, tool executions forbidden, no media, no arbitrary URLs,
no live private history, and a durable SHA-256 attempt marker before the POST.
A reported cost >$0.25 rejects the evidence **after the charge**; it is not
a billing hard stop. The provider's own key cap is the only enforced account
spend bound. The 127.0.0.1 gateway rejects unauthenticated local requests.
Visible responses must match the pinned model, be final plain-text and include
provider-reported cost and token counts.

On success Hermes must export **all 8 messages** to an independent OWL reader
and also through a separate Hermes CLI process. The returned artifact contains
no API key and discloses that provider receipts are unsigned. `READY.json`
binds the source and returned OWL archives, the before-POST attempt marker and
the receipt. The independent verifier separately compares the original
six-message chain against the Hermes source archive. The mocked acceptance
mode is explicitly labelled `MOCK_ONLY` and **cannot pass the real verifier**.

Manual dispatch example:

```sh
gh workflow run openrouter-one-shot.yml \
  -R vsdsgn/open-work-ledger \
  --ref goal/llm-compatible-mvp-20261101 \
  -f confirmation=HERMES_NATIVE_ONE_REAL_TURN \
  -f evidence_run_id=42007632549
```

A pass demonstrates **two live model text turns -> OWL -> real Hermes agent
process -> one additional live model turn -> OWL**, under a strict synthetic
fixture. It still does not migrate native Claude/Codex account sessions, user
memory, private secrets or workspace/tool effects; the native agent is running
inside an isolated CI sandbox, not production Asya.
