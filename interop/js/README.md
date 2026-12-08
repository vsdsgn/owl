# Independent Node.js OWL v2 receiver — cross-language conformance

This is a **separate implementation** of the OWL v2 ZIP receiver **and producer** in Node.js 22. It uses only built-in `fs`, `crypto` and `zlib`, with **no npm packages**, Python runtime, network requests, file extraction or tool execution.

## What is tested

GitHub Actions first creates synthetic `.owlpack` files using the existing Python OWL producer, then runs the independent Node reader against them. The Node reader checks ZIP central/local headers, CRC32, bounded inflation, duplicate names, SHA256, canonical JSON, the envelope, attachment references and content types.

Acceptance cases: Python → Node binary+text+opaque-event handoff; empty bundle; rejection of tampered assets, mismatched media type, duplicate ZIP members, unexpected traversal paths and noncanonical JSON. Node also independently verifies **Python/OpenSSL-generated Ed25519 detached signatures** using a supplied trusted public key, and rejects wrong keys, forged signatures and archive hash mismatches. Synthetic signing keys are generated only in the disposable CI workspace and deleted after fixture creation.

```sh
PYTHONPATH=. python interop/js/make_fixtures.py /tmp/owl-js-fixtures
OWL_JS_FIXTURE_DIR=/tmp/owl-js-fixtures node --test interop/js/test-consumer.mjs
```

The reader **returns inert bytes and data only**; it never executes an imported tool record.

## Known limitation — numbers and canonical JSON

The Python bootstrap defines canonical JSON using Python `json.dumps(..., ensure_ascii=False, sort_keys=True, separators=(",",":"), allow_nan=False)`. This is **not yet a fully specified language-neutral canonical JSON standard**. JavaScript and Python can serialize floating-point numbers differently (for example, `1.0` versus `1`). The independent Node consumer therefore accepts **safe-integer-only numeric JSON** and fails closed on floats, integers outside the JavaScript safe range, or any JSON whose canonical bytes differ. A float-bearing Python-generated fixture is deliberately rejected in CI.

This is real cross-language compatibility **for the tested subset**, not universal v1 interoperability. Before a stable standard, OWL needs a versioned canonicalization rule (for example an evaluated RFC 8785/JCS migration), cross-language golden vectors for numbers/Unicode and independent security review. Do not silently reinterpret or round numeric values.

## Other limitations

This is not a live Claude/Codex/Gemini/Hermes/Asya integration, not an authentication or trust framework, and not a general ZIP extractor. Trust requires a public key verified through a separate trusted channel; a valid signature does not prove that its contents are safe. SHA256 and CRC32 alone do not authenticate the sender. Never import secrets or run tool events from untrusted bundles.


## Node → Python bundle production (bidirectional)

The Node producer in `producer.mjs` writes **stored ZIP** archives with the same v2 manifest, canonical JSON, content-addressed binary assets, and bounded sizes as the Python implementation. It refuses to overwrite existing destinations and validates its own temporary archive before linking it into place. It does **not** sign files, read secrets, or replay tool events.

GitHub Actions now checks both directions:
- Python `pack_bundle` → independent Node `consumeBundle` (binary evidence, signature verification, hostile fixtures).
- Node `packBundle` → Python `unpack_bundle` **and** independent Python `consume` (Unicode scalar text and keys, two binary assets, opaque tool records, safe integers, empty bundles).

Run the complete local cross-language test:

```sh
PYTHONPATH=. python interop/js/make_fixtures.py /tmp/owl-py-fixtures
OWL_JS_FIXTURE_DIR=/tmp/owl-py-fixtures node --test interop/js/test-consumer.mjs interop/js/test-producer.mjs interop/js/test-cli.mjs
node interop/js/produce_fixture.mjs /tmp/owl-node-fixtures
PYTHONPATH=. python interop/js/verify_node_fixture.py /tmp/owl-node-fixtures
```

## Offline Node CLI

```sh
node interop/js/owl.mjs inspect ./bundle.owlpack
node interop/js/owl.mjs verify ./bundle.owlpack ./bundle.owlpack.sig ./trusted-public-key.pem
node interop/js/owl.mjs pack ./canonical-envelope.json ./local-assets ./new-bundle.owlpack
```

- `inspect` prints counts and hashes, **not** private message text; it marks signatures **unverified**.
- `verify` checks the complete archive and detached Ed25519 signature against a **separately trusted** PEM public key.
- `pack` accepts only canonical UTF-8 envelope JSON within the portable safe-integer subset. Asset filenames must be lowercase SHA256 digests, with every attachment available locally. Symbolic-link assets are rejected. The destination must not exist.
- The CLI does not call providers, execute imported tools, download assets, or migrate credentials. A signed archive is not necessarily safe to execute.
