# Keeping work when a Claude account or organization is blocked

OWL works on data you can actually download or already have locally. It does
not sign into Claude, request passwords/cookies, fetch inaccessible artifacts or
restore deleted server data. Corporate exports stay on your computer; do not put
them in public issues, logs or test fixtures.

## Choose the path for each person

| Available data | Free OWL path | Current result |
| --- | --- | --- |
| Downloaded supported Claude JSON/ZIP export | `owl` → Enter → `export` | Supported chat text, project names/descriptions and relationships in a local reference folder; encrypted collection and loss report |
| Local project files or Claude Code history | `owl` → Enter → `auto` or `project` | Supported files/static assets and scoped visible local history; working copy, encrypted backup, report and saved task |
| Only downloaded artifacts/files | Put copies in a local project folder, select `project` | Supported file types can be packaged; unsupported types are excluded/reported. Preserve all originals separately |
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

## What still needs work

The current export adapter retains supported visible conversation text and
basic project metadata only. It does not import artifact catalogs/contents,
project knowledge, uploads, custom skills or web-account settings. A local source
folder can carry supported text/code/images/fonts already saved separately;
PDF, Office and other unlisted formats are not silently treated as transferred.
Review the exclusions and retain the complete originals.

The next product priority is an inventory of available versus missing resources,
safe preservation of supplied artifact files and readable per-project handoffs,
with independent checks. Complete blocked-account recovery and native new-account
restoration are **not accepted**. No real corporate data or blocked account was
accessed during the public-source tests; export tests use a synthetic schema fixture.

Official-documentation check: 2026-12-08. Provider behavior and export schemas can
change; unknown layouts must fail or be disclosed instead of inventing data.
