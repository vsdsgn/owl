# OWL interoperability matrix — evidence, not marketing

Updated 2026-11-02 (structured history capabilities; other rows retain historical evidence). All tests are synthetic unless a live source is explicitly identified. **No real vendor API inference or production agent resume has been verified.**

| Capability | Python bootstrap | Independent Python receiver | Independent Node.js receiver | External vendor/agent |
|---|---|---|---|---|
| OWL v1 checkpoint ZIP | Read/write | Not in v2-only receiver | Not implemented | Not tested |
| OWL v2 binary bundle | Read/write | Read and validate **Node-written** ZIPs | **Read/write** (safe-integer JSON subset); Python accepts Node ZIPs | Not tested |
| SHA256 attachment integrity | Yes | Yes, including Node-produced binaries | Yes, including Node-produced binaries | Not tested |
| ZIP structural validation | Yes | Yes | Yes, CRC32 and bounded inflation; atomic no-overwrite writer | Not tested |
| Opaque tool event records | Preserve, never execute | Preserve, never execute | Preserve, never execute | No runtime replay |
| OWL Structured History v1: message DAG/branches, call/result links and mixed media ordered parts | New offline `owl-structured` pack/verify/extract; metadata-only status, exact binary roundtrip, never execute | OWL v2 asset storage verified; structured semantic graph not yet separately implemented | OWL v2 asset bytes preserved; structured semantic graph not yet independently decoded | **No native agent resume; image-only inert API projection below available** |
| Offline multimodal request projection | Image to four providers; PDF to Anthropic/Gemini; WAV/MP3 audio and short MP4 video to Gemini; explicit branch-loss report and no executable tools | Reads OWL v2 assets; separate native projector not implemented | Reads OWL v2 assets; separate native projector not implemented | **API-shaped inert request only**; no paid model/image/audio inference or proven client-side capability |
| OWL image-bearing selected branch -> API request | Offline OpenAI/OpenRouter/Anthropic/Gemini body builder; original archive retained, explicit branch-loss receipt | OWL archive binary integrity only; provider request not independently decoded | OWL archive binary integrity only; provider request not independently decoded | API shapes checked; **no live image inference, tool replay, audio/PDF projection or native client state transfer** |
| Ed25519 detached signatures | Sign/verify | Separate Python signature module | Verify Python-signed v2 archives with separately trusted public key | Not tested |
| Text-only OpenAI/OpenRouter request JSON | Offline builder | N/A | N/A | **No HTTP or actual inference** |
| Text-only Anthropic/Gemini request JSON | Offline builder | N/A | N/A | **No HTTP or actual inference** |
| Multi-provider continuation | Synthetic supplied responses | Reads generated OWL bundles | Reads generated OWL bundles | No real model calls |
| Hermes/Asya/Codex/OpenCode/Claude Code task resume | Actual pinned Hermes **local fake-LLM** turn and Hermes→OWL text return verified; Asya production not tested | N/A | N/A | No paid model or deployed Asya integration |
| Cross-language float canonicalization | Python-specific JSON encoding | Same Python behavior | Rejects floats and unsafe integers | Not standardized |
| Production secrets/session migration | Forbidden by default | Not implemented | Not implemented | Not supported |

## Acceptance gates before OWL v1

1. Agree a language-neutral canonical JSON standard and versioned migration rules, including numbers, Unicode and duplicate-key rejection.
2. Extend the now-bidirectional Python ↔ Node synthetic conformance suite to **full numeric canonicalization**, version negotiation, more hostile ZIP/Unicode cases, and signatures with trusted-key handling.
3. Add explicit tool-call and multimodal adapter semantics with per-tool permission boundaries; never execute imported tool events automatically.
4. The pinned Hermes Agent local-loopback E2E now passes. Next run **real paid provider** synthetic end-to-end with provider-enforced spending limits and independently inspect usage/provenance receipts.
5. Verify actual import, task resume and export with separate Hermes/Asya, Codex, OpenCode, Claude and Gemini clients, recording unsupported features.
6. Complete security review and stable release process; never export secrets or private chats without approval.

This matrix is a testable boundary on claims. A model's ability to *read JSON* does not imply it can reconstruct a proprietary agent's session or safely resume its tools.
