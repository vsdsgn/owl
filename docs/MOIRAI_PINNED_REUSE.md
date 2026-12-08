# Pinned Moirai native reuse study — 2026-11-03 (synthetic only)

**Decision:** OWL should interoperate with Moirai's native codecs rather than
reimplementing vendor-specific session readers/writers. This is a
version-pinned **sandbox proof** and is NOT shipped as a production adapter.

## Supply-chain record

- Upstream: `october-dev/moirai`, release tag `v0.1.2` dated 2026-09-02.
- Annotated tag object: `9a7aafc35c4ce42db0f60bdbb246459abcd23152`;
  resolved commit `f1e9f7c399f426c69b1d03091bbbf1fb604453e7`.
- Tag is **unsigned**; authenticity beyond its HTTPS GitHub reference is
  not proved. Latest release has no attached binary. Do not report a signed
  or trusted upstream binary.
- Building isolated source required Go `1.25.8`, itself acquired from
  `go.dev/dl/go1.25.8.linux-amd64.tar.gz` and independently SHA256-verified:
  `ceb5e041bbc3893846bd1614d76cb4681c91dadee579426cf21a63f2d7e03be6`.
- Go modules resolved with `GOSUMDB=sum.golang.org` and isolated
  `GOMODCACHE`, `GOCACHE`, `HOME`; no global Go/toolchain installation.
- Isolated built binary (test only) SHA256:
  `7932f5bf7d21558ce7286f938b3d5d6d3b27ed7b4443daace3feb782f83f939a`.
  Build path: `/opt/owl-isolated/staging/moirai-native-validation-20261103/bin/moirai`.
  Do not copy it as an unreviewed release binary.

## Verified flow

```
OWL text archive
   -> owl-route moirai-chat target (Moirai v0.1.2 "simple" codec)
   -> Moirai native Codex JSONL / Claude Code JSONL
   -> independent OWL Codex/Claude source importer
   -> exact 3/3 text/role/order comparison
```

Reproduction in a **disposable synthetic-only** sandbox:

```sh
cd /opt/owl-isolated/staging/reuse-audit-20261102
sh ops/owl-moirai-native-smoke.sh \
  /opt/owl-isolated/staging/moirai-native-validation-20261103/bin/moirai \
  /opt/owl-isolated/staging/native-bridge-sandbox
```

Results: **Codex 3/3 PASS; Claude Code 3/3 PASS** on visible plain text,
explicit objective appears as a final user turn. The Moirai `simple`
importer successfully read the exact `owl-route` `moirai-chat` JSON without
special adapter. The test creates only fresh sandbox files and does not
call model inference, company tools, native agents or credentials.

Important distinction: Moirai `v0.1.2` calls this wire representation
`simple`. Our previous `moirai-chat` label referred to its generic text
shape, NOT the full Moirai native session schema or a user account import.

## Official Codex acceptance: partial, not complete

Compared with historical SessionPort `0.3.2` (invalid UUID), pinned Moirai
v0.1.2 emits a standard UUID, proper `input_text` / `output_text` events.
Using **Codex CLI 0.153.0's official read-only app-server** with isolated
HOME/CODEX_HOME, a manually staged synthetic Moirai Codex JSONL was:
- `initialize`: success
- `thread/read` with UUID: success, ID matched
- `thread/read includeTurns=true`: **0 returned turns**
- `thread/list`: **0 listed sessions**

Thus metadata-level recognition improved, but actual conversation restoration
inside Codex **has NOT been demonstrated**. No `thread/start`, agent
`resume`, tool execution, inference, or real-account mutation was attempted.
The previous Codex issue #22 remains open until actual native read of all
turns and disposable runtime resume is proven. This independent Moirai test
does not modify the previously blocked SessionPort normalizer.

Claude Code 2.1.302 was **not** invoked or asked to resume a session;
independent OWL import is not evidence of native Claude runtime acceptance
(issue #23).

## Production gates

Before adoption, audit the unsigned upstream source and dependency closure,
pin upstream commit and Go toolchain, run hostile binary/media/tool fixtures,
establish exact source/target version compatibility, verify native Codex turns
(3/3), session discovery, safe actual resume with explicit permission, and
separately prove Claude Code native recognition. Never execute imported tools
automatically. Keep credential/material and production Asya stores out of test.
