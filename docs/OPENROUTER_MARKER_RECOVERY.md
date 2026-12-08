# OpenRouter known-marker recovery from shape-only diagnostics (alpha)

This is a narrow **post-incident repair** for the Nov 1, 2026 synthetic
one-shot provider test. It is NOT a general-purpose model-response importer.
It reads only local, already-recorded `attempt.json` and
`provider-shape.json` that contain no raw provider message text. No API key,
HTTP call, retry, model execution, or production agent is involved.

## Verified incident

The authorized single-use OpenRouter test with the existing $50/month key
returned one `google/gemini-3.1-flash-lite` completion with
`finish_reason=stop`, a plain nonempty assistant text string and one
`reasoning_details` array. It failed the strict text-only OWL parser because
that extra reasoning structure is unsupported and must not be silently
flattened.

GitHub workflow: https://github.com/vsdsgn/open-work-ledger/actions/runs/41321329360

The **SHA-256** of the assistant text exactly matches the fixed public
synthetic marker `OWL_REAL_PROVIDER_HANDOFF_OK`, and the recorded text length
matches too. Thus this *particular fixed marker* can be reconstructed without
requiring or guessing a private dynamic model response. Source content and
hidden reasoning are not copied from the diagnostic logs.

Provider-reported cost for the diagnostic call: **$0.00002475** (39 prompt,
10 completion tokens). A read-only GET reported key balance $49.99997525
after the earlier one-shot attempt and before this diagnostic call. The
monthly limit remained $50. These are provider-reported figures, not an
independently audited payment record.

## Offline recovery and projection

Use an **existing** directory with its one-shot evidence:

```sh
owl-openrouter-recovery recover ./owl-diagnostic-evidence ./owl-recovered
owl-handoff inspect ./owl-recovered/context.owlpack
owl-openrouter-recovery project-all ./owl-recovered/context.owlpack ./owl-next-requests
```

The recovery writes `context.owlpack`, `loss-report.json`, and `READY.json` with
private permissions and refuses existing output paths. The archive contains
only the fixed synthetic OWL source conversation and its hash-verified public
marker. The loss report says `reasoning_details_present_unpreserved=true`,
`raw_response_available=false`, `full_response_lossless=false`, and
`response_origin_cryptographically_authenticated=false`.

`project-all` produces **inert**, offline JSON requests for OpenAI, OpenRouter,
Anthropic, and Gemini. It does not send them, execute tools or use credits.
All outputs contain the public synthetic marker; none contain the missing
`reasoning_details` or complete raw provider HTTP response.

This mechanism **cannot recover arbitrary text from its SHA-256**, cannot
reconstruct proprietary reasoning, prove provider authenticity, or claim
lossless user-account history portability. For future paid tests, preserve
shape-only diagnostics before strict parsing, and treat nonempty private
reasoning structures as a documented compatibility gap rather than silently
dropping them. These acceptance tests operate on synthetic fixtures only;
source evidence from the live diagnostic run was independently checked.

## One-command acceptance package for a recorded real shape

The commands above can be executed as one strict, offline acceptance package:

```sh
owl-openrouter-recovery accept-evidence \
  ./downloaded-one-shot-evidence ./new-accepted-evidence
owl-openrouter-recovery verify-acceptance ./new-accepted-evidence
```

The accepted folder contains private, nonsecret diagnostic evidence
(`source/attempt.json` and `source/provider-shape.json`), the recovered
OWL v2 context, four provider request JSON files, a metadata-only
`acceptance.json` inventory with SHA-256 digests of all artifacts, and
last-write `READY.json`. Existing destinations are never overwritten.
`verify-acceptance` rechecks the exact *byte content* of each file,
the fixed public marker hash, archive history and loss notice, and the
inert provider request bodies. It rejects missing, edited or substituted
artifacts and unexpected files. Neither command accesses network, secrets,
paid models, or agent tools. Hashes prove local integrity, not authenticated
provider identity.

This is a **single known-marker test**, not an arbitrary recovery of
proprietary text from its hash or full agent resumption. Any reasoning payload
present in the real provider response remains unpreserved and is explicitly
disclosed. To test arbitrary visible responses, preserve a caller-authorized
provider response and use the separate explicit-loss adapter in
`docs/PROVIDER_RESPONSE_LOSS.md`.
