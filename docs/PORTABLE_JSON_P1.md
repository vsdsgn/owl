# OWL v2 portable JSON profile P1 (provisional)

**Status:** alpha implementation profile, not final OWL v1. This profile is a **strict interoperable subset** of the existing Python bootstrap v2 format. It is not a silent change to previously published v1/v2 archives.

## Purpose

The original Python producer uses `json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)`. JavaScript can read much of this output, but floating-point values, negative zero and integers outside the safe IEEE-754 range can be reserialized differently. Hashes and detached signatures are byte-sensitive. An agent handoff must **reject incompatible data instead of silently changing values**.

The `P1` subset is the intersection currently tested by independent Python and Node implementations. New producers can explicitly opt into this subset. Older Python v2 archives with floating-point JSON remain valid **Python-bootstrap** archives but are not guaranteed to be portable to P1 consumers.

## Canonical JSON bytes

A P1 document is exactly one UTF-8 JSON value with no BOM, leading/trailing whitespace, or trailing newline. A P1 OWL envelope is a JSON object.

- **Object keys:** unique Unicode scalar strings, sorted by Unicode code-point order, not locale or UTF-16 code-unit order.
- **Strings:** Unicode scalar values only; unpaired UTF-16 surrogates are forbidden. Non-ASCII characters are emitted directly in UTF-8. Quotes, backslashes and JSON control characters use the compact JSON escaping conventions shared by the current Python and Node implementations.
- **Numbers:** integers only, from `-9007199254740991` through `9007199254740991`. No fractions, exponent notation, non-finite values, or negative zero. No implicit conversion of a decimal or large integer to a string.
- **Other types:** JSON `null`, booleans, arrays and objects. No `undefined`, binary values, NaN or Infinity.
- **No duplicate object keys**, including nested objects. Consumers must reject noncanonical bytes and invalid UTF-8 rather than normalize or reserialize them silently.
- SHA256 hashes are calculated over the exact canonical UTF-8 bytes. A detached Ed25519 sidecar signs the SHA256 of the **whole ZIP file**, not a reserialized semantic object.

P1 does not define canonical ZIP bytes: Python and Node can produce different valid ZIP streams containing identical logical envelope and asset bytes. Their SHA256 archive digests and detached signatures will then differ. This is expected.

## Conformance examples

| Value | P1 JSON bytes | Result |
|---|---|---|
| `{"z":1,"a":2}` | `{"a":2,"z":1}` | Accepted after canonical writing |
| `{"text":"Привет 🦉"}` | UTF-8, non-ASCII unescaped | Accepted |
| `{"n":9007199254740991}` | Same decimal digits | Accepted |
| `{"n":0.5}` | — | Rejected |
| `{"n":9007199254740992}` | — | Rejected |
| `{"n":-0}` | — | Rejected |
| `{"a":1,"a":2}` | — | Rejected |
| Unpaired UTF-16 surrogate | — | Rejected |

## Cross-language acceptance

GitHub Actions generates synthetic Python v2 bundles for independent Node reading, then generates synthetic Node v2 bundles for both the Python producer's reader and an **independent Python stdlib reader**. Fixtures cover Unicode, binary assets, safe integers, opaque tool events, detached Ed25519 signatures, ZIP bounds and corrupt archives.

Run `node --test interop/js/test-consumer.mjs interop/js/test-producer.mjs interop/js/test-cli.mjs` after generating fixtures, followed by `PYTHONPATH=. python interop/js/verify_node_fixture.py <node-fixtures-directory>`.

**Not yet covered:** arbitrary floating-point JSON, large integer semantics, cross-language decimal canonicalization, full Unicode escape equivalence for every scalar value, or a final standards-track format. Before stable OWL v1, evaluate a versioned RFC 8785/JCS profile and publish golden vectors. Migration must be explicit, non-lossy and must not overwrite or silently re-sign old archives.

## Security boundary

Valid JSON and SHA256 do not establish trust. A signed bundle is authenticated only against an independently trusted public key. Never execute imported tool events, fetch attachment URIs or restore API keys from a bundle by default.
