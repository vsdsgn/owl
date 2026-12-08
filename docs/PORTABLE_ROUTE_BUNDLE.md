# OWL route bundles: one-file verified handoff

Introduced 2026-11-03 (alpha). **`.owlroute` is a deterministic local ZIP
holding the full verified `owl-route` directory**, including the
`context.owlpack` core, `loss-report.json`, `READY.json`, optional
`target.json`, and exact `source.original` bytes when source was not
already an OWL archive.

This is intentionally an *outer transport container*. `.owlroute` is
**not** the same as `.owlpack`; do not feed it directly to provider APIs
or native agent session importers. The inner `.owlpack` remains available
once extracted. No native agent, model inference, tools or account memories
are invoked or transferred by the bundling command.

## CLI

```sh
# Source must be selected explicitly; target must be a new directory.
owl-route convert wire-openai ./approved-wire.json 'Continue project' \
    request-anthropic ./new-route --model example-model

# Inspect and verify the route, then bundle into one new private file.
owl-route verify ./new-route
owl-route pack-route ./new-route ./portable.owlroute
owl-route verify-bundle ./portable.owlroute

# On another system with OWL installed, restore exact original artifacts:
owl-route unpack-route ./portable.owlroute ./restored-route
owl-route verify ./restored-route
```

All extraction is strict: only a fixed list of known names; no absolute or
relative ZIP traversal paths, symlinks, duplicate entries, zip comments,
compressed payloads, hidden executable members or existing output overwrite.
Archive limit 32 MiB; each member at most 12 MiB. Original source and all
outputs are private owner-only files (`0600`) inside owner-only directory
(`0700`). The input route is semantically verified before packing. During
archive verification and extraction the **outer SHA256 manifest** and the
**inner original-source -> OWL -> target and loss-policy receipts** are
checked independently. The ZIP has deterministic filenames, timestamps and
member ordering; two bundles from the same directory are byte-identical.

## Optional encrypted transfer with age

OWL uses the installed and independently maintained **age** command-line
utility for public-key encryption; it does not implement cryptographic
primitives itself. Only an explicit public recipient key is needed to encrypt.
The private identity is never packaged or transmitted by OWL.

```sh
# Recipient device: generate and safely back up your secret identity.
age-keygen -o my-owl-identity.txt
chmod 600 my-owl-identity.txt
age-keygen -y my-owl-identity.txt  # share ONLY the age1... public key

# Sender device: convert/pack as above, then encrypt to recipient public key.
owl-route encrypt-bundle ./portable.owlroute ./portable.owlroute.age \\
  --recipient age1YOUR_REAL_PUBLIC_KEY

# Recipient device: decrypt to a NEW private local archive, then verify & extract.
owl-route decrypt-bundle ./portable.owlroute.age ./received.owlroute \\
  --identity ./my-owl-identity.txt
owl-route verify-bundle ./received.owlroute
owl-route unpack-route ./received.owlroute ./restored-route
```

Multiple `--recipient` flags are supported. Encryption and decryption
validate the inner OWL route before publishing a destination; incorrect keys,
invalid encrypted data, tampered archives and existing destination files fail
without creating/overwriting the requested output. Test-only identities may be
generated in temporary directories; no user key-generation automation exists.
The ciphertext file is owner-only. The decrypted `.owlroute` and extracted
source remain **plaintext**, so store/delete them carefully. This protects
confidentiality to the holders of the age private keys, not the **identity of
who sent it**; sender authentication/signatures require a separate mechanism.
Never place a secret identity or unencrypted source files in Git, a public
Vault entry or a publicly accessible URL. If a private identity is lost,
previously encrypted files may be unrecoverable.

## Limits and privacy

- **Plain `.owlroute` is not encrypted.** Original JSONL/export files may
  contain private chats, titles, tokens, credentials, tools, PII or sensitive
  system prompts. Protect originals and decrypted copies with encrypted
  storage or approved E2E transfer. Do not upload unencrypted archives to a
  public repository, bucket or shared artifact.
- SHA256 verifies local consistency, not source authenticity. An attacker
  controlling both source and receipts may create internally consistent but
  untrustworthy evidence; verify trust/authentication out of band.
- Refuses native semantics unsupported by the strict text router.
  Explicit source-loss consent is required *even though original bytes are
  preserved*; copies of source metadata are not the same as safe native
  restoration of the agent's state.
- Current router inputs: 9 formats; targets: 6 **inert/portable** formats.
  No real Codex/Claude/OpenCode runtime resume or consumer account migration.
- Bundling does not import proprietary memory, worktree state, attachments
  or tool execution into target systems. These need separate adapters and
  independently verified native runtime acceptance.

See [UNIFIED_ROUTER.md](UNIFIED_ROUTER.md) for supported endpoint matrix
and loss-consent taxonomy and [NATIVE_AGENT_ACCEPTANCE.md](NATIVE_AGENT_ACCEPTANCE.md)
for current native runtime blockers.

## Verification evidence

`tests/test_route_bundle.py` exercises all 54 supported synthetic
text-only route pairs through `route -> pack -> verify -> unpack -> verify`
with byte-level equality, deterministic ZIP bytes, no-overwrite, duplicate
entries, symlinks, bad member names, corrupted source, resealed manifests
and CLI use. Installed offline wheel smoke also packs and extracts a
synthetic provider request and, when `age` is available, encrypts and decrypts
it with an ephemeral local recipient identity — without network calls.
