# Security and vulnerability reporting

Use GitHub **private security advisories / Report a vulnerability** in the
public repository. Never post private transcripts, credentials or unredacted
proof-of-concept data in public issues.

OWL treats imported text, JSON and ZIP archives as **untrusted data**.
The public core makes **no network calls by default**, and never executes
imported tools. An optional `owl live` command contacts **only OpenRouter**
after explicit paid/context/loss acknowledgements; it reads its API key from
`OPENROUTER_API_KEY`, does a free provider-side key limit preflight,
pins a reviewed model, and performs **at most one non-streaming POST** per
new evidence directory. It never automatically retries ambiguous outcomes.

The key limit is provider-enforced per reset period. The $0.25 per-call
reported-cost review threshold is checked only after the request and is
**not** a guaranteed hard single-call cap. Caller-provided context is sent
to the provider, potentially including personal information. Never run live
on another person's data without consent. Both provider metadata and OWL
hashes are unsigned, not independent proof of origin or billing.

Offline conversion bounds and validates inputs, checks portable hashes,
requires explicit loss opt-in, and never overwrites an output directory.
A checksum is **not** a cryptographic sender signature.

All local archives can contain **plaintext user conversation text**.
Restrict filesystem and backup access; encrypt data before sharing.
Generated provider requests must be inspected and explicitly submitted
by a user-owned, separately authenticated integration.

The alpha release does not claim production-grade security certification,
universal vendor compatibility, Windows acceptance, account import or
native agent tool-state migration.
