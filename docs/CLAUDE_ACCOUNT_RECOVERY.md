# Keeping work when a Claude account or organization is blocked

OWL works on data you can actually download or already have locally. It does
not sign into Claude, request passwords/cookies, fetch inaccessible artifacts or
restore deleted server data. Corporate exports stay on your computer; do not put
them in public issues, logs or test fixtures.

## Choose the path for each person

| Available data | Free OWL path | Current result |
| --- | --- | --- |
| Downloaded supported Claude JSON/ZIP export | `owl` → Enter → `export` | Supported history/project metadata, supplied resource copies and explicit project/chat index; encrypted conversation collection and loss report (resources are plaintext) |
| Local project files or Claude Code history | `owl` → Enter → `auto` or `project` | Supported files/static assets and scoped visible local history; working copy, encrypted backup, report and saved task |
| Export resource declarations and/or downloaded artifacts/files | `owl` → `r` (resources), or `owl resources preview/save/verify` | Inventory available bytes, historical snapshots, missing/link-only/ambiguous references; save supplied regular files, including PDF/Office, separately from conversation transfer |
| No export or local copies | Obtain data through the official account/organization route first | OWL cannot manufacture missing content or remove an access restriction |

No API key or model call is needed for these transfers. Starting another model
later is separate and may use that client's subscription/API.

## If export has not been obtained

For Team/Enterprise, the Primary Owner can request an organization export at
Organization settings → Data and privacy. Owners can enable member self-export
for each person's own chats. Availability still depends on access and retention;
deleted data is not included in later exports. See the
[official organization-export guide](https://support.claude.com/en/articles/13346720-export-your-organization-s-data).

Claude documents export/appeal options on the restricted-account screen, with
possible data restrictions. An organization placed on hold has its own review
route; an individual-account export option is not proof that every blocked
organization can export immediately. Use the applicable
[official account/organization instructions](https://support.claude.com/en/articles/8241253-safeguards-warnings-and-appeals).

## Preserve original material

Keep the downloaded export untouched. Retain separately downloaded artifact
source/code, project instructions, knowledge files and generated documents where
available. Keep separate copies of split export ZIPs. Current OWL import accepts
supported `conversations.json` / `projects.json` variants, not every possible
organization-export layout.

The ordinary Claude export does not include uploaded-file contents; artifact
records can be links rather than the artifact's actual content/version history.
Such links may require access to the old account and may stop working. Claude
also states that an export cannot be imported into another personal Claude
account. See [official export limits](https://support.claude.com/en/articles/9450526-export-your-claude-data).

For a new Claude web account, use accessible content as reference or manually
recreate permitted project resources. OWL does not create the original chat list,
native project IDs, permissions or artifact runtime there. Claude **Code**, the
CLI recipient in OWL, is distinct from a Claude web account.

## Preserve resources and see what is missing

The separate [resource inventory](RESOURCE_INVENTORY.md) reads common file/artifact
declarations in supplied exports and local copies. It preserves available bytes,
inline historical content and extracted text with their source/origin, and reports
missing resources, remote-only links, ambiguous/name-only candidates and blocked
files. Name-only candidates and historical snapshots do not prove that an
original/latest file was recovered. Unlisted resources remain unknown.

The unified export wizard can include this resource kit with history and a
project/chat index in each recipient folder. Optional downloaded copies are
reviewed in the same batch. Unknown/conflicting scope remains visible; project
names alone do not establish links. Standalone `r` remains available.

The resource kit is plaintext and separate from the encrypted conversation
collection. Keep both and the complete original export privately. The wizard
requires explicit review/consent; it does not download links or inspect accounts.

## What still needs work

The current export adapter retains supported visible conversation text and
basic project metadata only. Resource inventory is an additional local path;
it does not recreate web project knowledge, original uploads, custom skills,
settings, permissions, artifact version history/runtime or inaccessible content.
Its generic field readers are not acceptance of every organization export layout.
The ordinary project/archive route still has its own file-type limits; preserving
a resource kit does not extend that archive format or a recipient's capabilities.

Reference views for known projects are available; broader genuine export-schema
acceptance and final artifact-state reconstruction remain open. Complete blocked-account recovery and native new-account
restoration are **not accepted**. No real corporate data or blocked account was
accessed during the public-source tests; export tests use a synthetic schema fixture.

Official-documentation check: 2026-12-08. Provider behavior and export schemas can
change; unknown layouts must fail or be disclosed instead of inventing data.
