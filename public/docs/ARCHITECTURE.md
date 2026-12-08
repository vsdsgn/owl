# OWL public core

```text
Selected local export -> strict format parser -> OWL context envelope
                                            |
                                  explicit loss negotiation
                                            |
                 human handoff + inert API request + portable .owlroute
                                            |
                              independent integrity verification
```

A portable `.owlroute` holds text, original source evidence and a loss report.
The `owl` CLI generates its standard output locally, with no account or
API-key access. The **optional** gated `owl live` reads an environment-supplied
OpenRouter key, verifies its provider-side cap, sends a single bounded text
request with tools disabled and produces an unsigned evidence receipt.
The `owl retask` command is offline and never overwrites the previous
archive; it preserves a completed text dialogue while creating the next goal.
Human-readable turns are JSON-quoted so embedded role-like strings cannot
forge independent conversation turns.

Main code areas: `workledger/portable.py` (bounded JSON/checksums),
`envelope.py` (text/tool evidence schema), `assets.py` (ZIP),
`router.py` (format negotiation), `mvp_cli.py` (portable output),
`public_cli.py` (end-user experience).

The larger private research workspace has additional experimental Hermes,
Codex and provider adapters. These are intentionally excluded from the
public core until separate conformance and permission acceptance.
