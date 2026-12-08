# OWL reviewed cloud routing — standalone, no Paperclip

**Milestone:** Select exactly which exported projects, conversations and checklist task candidates can travel to each recipient. This is an **encrypted handoff preparation** feature, **not a consumer-cloud native import**. It runs offline without Paperclip, model APIs, browser credentials or account modifications.

## Workflow

Start with an owner-authorized encrypted source collection created using `owl cloud collect`.

```sh
owl cloud-review routes
owl cloud-review create /private/combined.owlcloudsealed \
  --to chatgpt-web claude-web gemini-web codex \
  --output /private/selection-review.json \
  --acknowledge-plaintext-review
```

The program asks for the local collection's passphrase, then creates **one plaintext review file** with owner-only `0600` permissions. That file includes conversation/project titles and task candidate text. Keep it on a trusted local volume, do not place it in Git, shared disks or cloud backup folders, and delete it after verification.

By default **nothing is selected**. Edit the JSON before distributing:

- Each entry in `objects` has a stable opaque `id`, source provider, kind (conversation/project/activity), title and `send_to: []`. Add exact recipient names such as `"codex"`, `"gemini-web"`.
- Each entry in `tasks` has a stable ID, source conversation reference, candidate text, and `approved_for: []`. Add a recipient name only after reviewing that task and only if its conversation is selected for the same recipient.
- Do not change origin IDs, titles, source hashes or destination list. OWL validates all immutable metadata against the original encrypted archive and rejects conflicts.
- A selected task becomes a **user-reviewed task candidate in a portable context**, not a native task object.

### Fast path: explicitly select all conversations and projects

For a full local handoff without editing every JSON entry, use:

    owl cloud-review create /private/combined.owlcloudsealed --to claude codex gemini --select-all-for claude codex gemini --acknowledge-full-disclosure --output /private/full-selection.json --acknowledge-plaintext-review

This is deliberate full-history disclosure to each selected recipient, not the default. It still creates an owner-private plaintext review file and requires a separate apply confirmation. All explicit user checklist task candidates remain unapproved until reviewed manually. Native tasks and cloud account chats are not created.

### Dry run before distributing

    owl cloud-review preview /private/combined.owlcloudsealed --review /private/selection-review.json

The dry run authenticates the source and validates the edited review against its provenance. It shows per-destination conversation/project/activity counts, approved task candidate counts, known source loss counters, route type, and whether each recipient has a selection. It never prints conversation or task text and makes no account changes. Apply is refused for recipients with no selected objects.

After selecting at least one conversation/project/activity per recipient:

```sh
owl cloud-review apply /private/combined.owlcloudsealed \
  --review /private/selection-review.json \
  --destination /private/reviewed-recipients \
  --confirm-reviewed-disclosure

owl cloud-review verify /private/combined.owlcloudsealed \
  --review /private/selection-review.json \
  --destination /private/reviewed-recipients
```

The output folder contains one **separately encrypted** `<recipient>.owlcloudsealed` per destination, a corresponding `<recipient>.route.json` receipt, and a `READY.json` manifest. Every packet has its own random salt/nonce and contains only that recipient's explicit selections. Outputs are never overwritten and a partial failure removes the new output directory. Verification reopens all encrypted packets, compares them to the reviewed source selections, checks origin hashes, task decisions and the completion receipts.

For **local agents**, a reviewed packet can then be opened with:

```sh
owl cloud prepare-local /private/reviewed-recipients/codex.owlcloudsealed \
  --to codex --destination /private/codex-context \
  --acknowledge-multi-recipient-disclosure
```

That produces a **new local Codex-compatible context directory**, not the original native session ID or a running agent.

## Destination capability and actual limits

| Destination in review | Implemented output | External account changes |
| --- | --- | --- |
| `codex`, `claude`, `gemini` | Per-recipient encrypted portable collection → local CLI context | None |
| `gemini-web` | Encrypted OWL reference packet and official manual route instructions | **Not implemented**: Gemini's native ZIP importer expects an ORIGINAL ChatGPT/Claude export, **not** an OWL packet; account/region eligibility applies |
| `claude-web` | Encrypted reference packet and Claude's memory-import route | **Not implemented**: no automatic native chat/project recreation; memory importer requires compatible reviewed memory text |
| `chatgpt-web` | Encrypted reference packet and manual reference-upload route | **Not implemented**: no native ChatGPT project/history restoration |

Each `*.route.json` explicitly records the chosen route, count of conversations/projects/activities/task approvals, origin/selection hashes and `native_cloud_account_imported=false`. The packets are not falsely advertised as native vendor import files. No actual online provider API calls occur.

## Security

The source archive is authenticated before review; password entry is hidden and not stored in arguments. The review document is deliberately plaintext, so **opt-in consent is mandatory**. All transferred histories are untrusted; imported content must not run tools, automation, payments or arbitrary instructions. Token redaction remains heuristic. Published recipient packets are encrypted (AES-256-GCM + scrypt, optional secure dependency). A password is required for verification and later local preparation. The software does not overwrite existing files, write into Paperclip, or silently send any data outside the local host.

## Checks

`tests/test_cloud_review.py` validates: zero-selection default, owner-only review file, per-recipient selective sharing, task-source coupling, source/provenance immutability, malformed recipients, wrong encrypted contents, rollback on partial failure, completed receipt verification, and complete `owl cloud-review create/apply/verify` CLI cycle.

## Remaining work

- Native provider-specific account import/export adapters with user authorization and actual post-import verification.
- Proper native task objects, project assets, dedup/conflict UI, cloud sync and checkpoints.
- Native end-user interaction for review (currently JSON editing) and privacy-preserving title/task previews without a temporary plaintext review file.
- A verified client-friendly installer/update mechanism for multiple desktop OSes.
