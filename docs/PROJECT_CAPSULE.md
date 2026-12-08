# OWL project capsule — cross-agent **files**, not account identity

A reusable offline adapter for continuing a coding project in another Claude
Code workspace. This is not a clone of an account, native agent process,
permissions, tool effects, or production deployment.

## Four commands

First create an **explicit, reviewed file list** (one relative path per line),
including `CLAUDE.md`, source, tests, `config/automations.json`, deployment
definitions and `.claude/skills/` (if any). Never put credential paths in it.

```sh
owl-project pack ./reviewed-project ./transfer.zip --paths-file ./files.txt
owl-project verify ./transfer.zip
owl-project restore ./transfer.zip ./new-claude-workspace
owl-project verify-restore ./transfer.zip ./new-claude-workspace
```

The destination directory must not exist. The CLI never starts Claude,
connects Slack, executes scripts, creates automations, or deploys. It uses
stdlib Python 3.11+, owner-only temporary paths and SHA-256 manifests with
fixed file inventories, structural validation and replay-free restoration.
A successful restore is a **byte-checked copy of the allowed static files**
only. The capsule stores relative paths, SHA-256s and executable flags.

## Hard boundaries

- At most 1,000 allowlisted files, 4 MiB each, 32 MiB total, 36 MiB compressed.
- Reject traversal, symlinks and hardlinks, untrusted absolute/hidden paths,
  nonempty secret values in `.env.example`, common literal credential
  patterns, OAuth/user token store filenames and runtime directories.
- Normal project files such as `src/users.js` and
  `scripts/oauth-access-test.js` are allowed; actual credential stores
  `users.json`, `auth.json`, `oauth.json` are not.
- The only allowed path under `data/` is
  `data/users.example.json`, a **template**; review its actual contents.
- No secret scanner can prove that arbitrary prose/code contains no secrets.
  The operator must review files and the intended destination's access.
- Provider/author authenticity is NOT established by SHA-256; a hostile
  person could forge a self-consistent capsule. Use trusted signatures and
  verify the GitLab commit if provenance is required.
- The recipient must review `CLAUDE.md` and bundled skills as potentially
  executable instructions; never auto-enable agent tools, schedules, or
  external writes as part of import.

## Real pilot: Design Bro

Canonical EMCD project was copied from corporate GitLab `design/design-bro`
at commit `9d7c3fb` to a restricted staging path on its existing authorized
VPS. The original VPS checkout is at `4cdf5d7`, with 7 dirty entries.
The four local sets below are deliberately kept separate:

1. **Canonical code/config/deployment/skills** — the importable static layer.
2. **Historical Git bundle + WIP patch + untracked files** — separately
   encrypted, cannot be blindly applied against newer `main`.
3. **Claude context, state and workflow artifacts** — restricted encrypted
   internal archive; must be sanitized, access-reviewed and restored only
   into approved storage, not sent to an unrelated provider account.
4. **External identities/operations** — Slack app, Jira/Confluence/Figma/
   tl;dv OAuth, Claude Team, GitLab CI and corporate GitOps/Argo/Vault:
   reauthorize, dry-run, preserve old job deduplication, and explicitly
   cut over. **Do not export credential values into the capsule.**

A first standalone tar restore and a second clean recipient restore both
passed `npm run smoke` with empty environment and no production tokens.
The project capsule is a reusable **third independent acceptance path**,
not proof that another Claude account is authenticated or authorized.

Before any actual Design Bro transfer to another Claude tenant, obtain
corporate authorization for recipient identity, model retention policy,
access scope and data handling. Do not publish the capsule to personal
GitHub, personal Vault, public CI or any external storage merely because
its secret scanner passes.

## Completeness is explicit

`owl-project` packs **only the paths supplied in the reviewed file list**.
Compare against the authoritative tracked Git tree. A successful capsule
does not mean untracked files, K8s PVC, automations hosted in ChatGPT,
external webhooks, or private Claude sessions have migrated. Always
maintain an exclusions/remaining-dependencies list and test an isolated
recipient before requesting cutover.
