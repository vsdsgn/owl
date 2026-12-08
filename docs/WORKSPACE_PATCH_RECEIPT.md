# OWL workspace change ledger (alpha, offline)

The CLI `owl-workspace` records an **independently verifiable before/after
file snapshot** around a bounded external agent task. It does not launch an
agent, execute a model, run tools, or apply patches itself.

## Use

Run in a disposable agent workspace and place evidence **outside** it:

```sh
owl-workspace before ./isolated-agent-worktree /tmp/owl-before \
  src/example.py tests/test_example.py docs/agent-note.md

# A separately authorized agent may now edit files, using a sandbox.
# Do not permit it to write into /tmp/owl-before.
owl-workspace finish ./isolated-agent-worktree /tmp/owl-before /tmp/owl-after
owl-workspace verify /tmp/owl-after
```

The output includes a verified copy of the baseline snapshot, an after-files
directory, strict change manifest, and SHA-256 receipts. Statuses are
`created`, `modified`, `deleted`, `unchanged`. All file contents are private
plaintext in owner-only directories; manifests and CLI stdout include only
path names, hashes, lengths, counts and statuses. Do not publish private
snapshots or upload real account exports to public CI.

## Safety and scope

- Maximum 32 explicitly allowlisted relative POSIX paths; each regular
  UTF-8 file at most 256 KiB; aggregate contents at most 2 MiB.
- Reject path traversal, duplicate paths, .git/.env/.ssh references,
  symlinks and hardlinks at the file, symlinked directories, unexpected
  archive files, missing receipts, digest mismatches, and overwritten outputs.
- Entire baseline and result directories must reside outside the agent
  workspace; output directories must not already exist.
- No automatic network, model calls, executable commands, or old tool replay.
- An explicit allowlist limits **what is recorded**, not what an external
  agent is physically allowed to modify. Use sandbox filesystem permissions
  plus an independent VCS status/diff review for all unexpected changes.
- SHA-256 proves **internal content consistency**, not cryptographic identity
  of the original author, data source, provider, or real-world side effects.
- A sufficiently privileged adversary who can rewrite all archive contents
  and receipts could fabricate a self-consistent snapshot. For provenance,
  separately sign the hashes with a trusted identity.
- The recipient must explicitly authorize any subsequent file application.
  This CLI itself never moves effects into another worktree and must not be
  described as native Claude/Codex workspace or tool-state migration.

## Current acceptance

The module has a real project-file use case: a source snapshot is captured
before editing OWL code/docs, then an independently verified after snapshot
identifies changed files. Synthetic edge-case tests additionally cover
path traversal, symlinks, hardlinks, four status classes, inventory tampering,
forged READY digests, no-overwrite and an independent subprocess CLI.

The direct Codex CLI attempt on the personal Mac was blocked by the account
message **"workspace is out of credits"**, before it changed any files.
No actual Claude Code -> Codex native coding task should be claimed from that
attempt. Live three-model text handoff to Hermes remains separately proven,
and native tool execution portability remains an open /goal milestone.
