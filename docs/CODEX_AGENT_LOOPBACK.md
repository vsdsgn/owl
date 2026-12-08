# OWL → official Codex turn/start → OWL: offline scripted-model E2E

**Verified 2026-11-04.** This is a genuine **Codex 0.153.0 app-server
conversation turn** executing over a **locally scripted fake Responses API**.
It is not proof of real model reasoning, paid provider interoperability,
cross-account import, or native Claude Code continuation.

## Tested chain

1. Create synthetic OWL history (3 text messages) with an explicit
   continuation objective, using `owl-route`.
2. Export through the SHA256-pinned Moirai v0.1.2 binary to native Codex
   JSONL, then stage a separately verified Codex 0.153.0 history-event
   candidate. Preserve the original full `.owlroute` as evidence.
3. Launch the **official** Codex app-server in an isolated disposable
   `CODEX_HOME`. Network and PID namespaces are isolated with mandatory
   `bubblewrap --unshare-net --unshare-pid`, real HOME/auth unavailable,
   no writable system directories, read-only agent sandbox and approvals
   set to `never`.
4. In the **same network namespace**, launch a local Python HTTP server
   bound to `127.0.0.1` serving a deterministic mock `/v1/responses`
   stream. Set the resumed thread's **`modelProvider=owl_local`** and
   local provider base URL explicitly. Without that override, Codex tried
   its default `wss://api.openai.com/v1/responses`; external DNS was
   blocked by the network namespace. That unsuccessful attempt did NOT
   reach the public network.
5. Call `initialize`, `thread/resume`, `turn/start` with a new synthetic
   user prompt, wait for `turn/completed`, then `thread/read`.
6. Inspect the HTTP request to the local fake model and confirm the
   imported synthetic context marker **and** the fresh prompt both appear.
   Verify that official Codex persisted the new user and assistant
   messages.
7. Reconstruct the 5-message user/assistant text transcript, preserve the
   original OWL goal, publish a new `returned.owlpack` and a versioned
   explicit metadata-loss receipt. Independently verify with both OWL's
   `unpack_bundle` and the `interop.independent_consumer.consume` reader.

**Observed result:** 3 original messages + 1 new user message + 1 new
scripted assistant reply = **5/5 exact**. The real Codex conversation engine
executed a new turn and its local Responses client sent the preserved history.
Only the response content was fake, to avoid external inference. The
isolated mock returned a fixed string without doing any reasoning.

## Reproduction (opt-in; staging only)

```sh
cd /opt/owl-isolated/staging/reuse-audit-20261102
OWL_TEST_CODEX_LOOPBACK=1 \
  python3 -m unittest -v tests.test_codex_local_loopback
```

Files:
- `interop/codex_local_loopback_e2e.py` — verified OWL source and
  Codex history staging; bubblewrap launch; returned OWL v2
  archive plus no-overwrite receipt.
- `qa/native_reuse/codex_fake_provider_child.py` — isolated local
  deterministic Responses API and actual Codex JSON-RPC driver.
- `tests/test_codex_local_loopback.py` — opt-in assertion of native
  turn, original-history preservation, fresh answer, 0 external API calls,
  owner-only file permissions and independent OWL archive readback.

An isolated sample artifact was produced in
`/opt/owl-isolated/staging/native-bridge-sandbox/real-codex-loopback-20261104`.
It contains only synthetic test data, not real conversations. Output
directories and files are owner-only, never overwritten. The default CI
without explicit opt-in skips the runtime test but still compiles its code.

## Explicit limitations and loss policy

This E2E **does not** test:
- A real OpenAI/OpenRouter/Anthropic/other model response, quality of answer,
  reasoning, token billing or runtime cost accounting.
- Native Claude Code input/output or task continuation.
- Real credentials, user account migration, encrypted source handling,
  tool calls/effects, images/files, branching, compaction, hidden reasoning.
- Reliability with version changes, complex projects and multiple agents.

The exported OWL archive is a **text projection**, not a perfect clone of
Codex's runtime. The receipt explicitly discloses loss of runtime metadata,
per-event timestamps, token accounting, tool runtime state and provider model
identity. It does not execute or replay tools. Preserve native source evidence
and check independently before broader release.

The global `owl-route --require native-resume` capability remains denied:
this test demonstrates one specific **synthetic Codex 0.153.0 loopback**,
not general import/resume across arbitrary supported LLMs and agents.

**Next gates:** an authorized bounded real LLM completion on a disposable
task, official Claude Code runtime recognition and continuation, then a
verified Codex ⇄ OWL ⇄ Claude cross-agent E2E with real task outcomes.
