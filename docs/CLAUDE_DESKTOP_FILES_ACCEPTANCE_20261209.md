# Claude Desktop and Cowork local files on Mac

The free wizard's `desktop-files` source accepts a saved file or a dedicated
local output folder. It copies available bytes into a verified private resource
kit with an inventory and a missing-reference report. The recipient is a label
for the kit. The wizard displays the report before asking for confirmation and
ends without opening a client. The kit is plaintext, with no backup passphrase.

Cowork can create files in an authorized local directory. Claude also offers
individual exports for supported artifacts. Either can supply local input
without an account-export ZIP. An individual design ZIP stays intact when
selected as a file. Other files receive digest-prefixed names in the kit, so
HTML with relative assets may require reconstructing that layout from the
inventory before opening it.

See Claude's [Cowork desktop guide](https://support.claude.com/en/articles/16761823-claude-cowork-and-chat-are-one-claude)
and [artifact export guide](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them#view-and-export).

## Verified on macOS arm64, Python 3.11.16

### Personal saved file

The owner selected one personal JSON file in Finder. Follow-up identified it as
a multipart export manifest. The selected file's macOS download metadata points
to a Claude domain. The owner confirmed the account scope, and the metadata does
not identify the downloading client.

The installed wizard from anonymous public source `ccfb098` matched all 116
installed Python modules to source. It previewed six unresolved references
before confirmation, then saved one byte-identical file in the private kit.
`owl resources verify` passed. The original bytes and file metadata stayed
unchanged. The sandbox denied network, outside reads, external execution and
writes to the source. File names, paths, hashes, URLs and contents of the
personal artifact are omitted from this record.

### Follow-up on the six references

The six entries declare ZIP names and HTTPS `export_url` links. The manifest
contains none of the ZIP payloads. A metadata-only search of Downloads, Desktop
and Documents to three directory levels found no matching regular files or
common partial-download and duplicate names. A Spotlight name query also covered
Projects and returned no matching regular files. The search opened no unmatched
downloads or Claude profile data and fetched no links.

The resource parser now recognizes `export_url` on file records. Clean
engineering (`397c475`) and anonymous public (`f85c4c8`) installations
reprocessed the same personal manifest in isolation. Both saved one
byte-identical JSON file and reported six `link_only` entries before approval.
Both kits passed integrity verification. No companion ZIP could be tested on
personal data because none was found within the search scope. The synthetic
regression saves a supplied ZIP and reports it as a filename-only candidate
while an absent part stays `link_only`.

All 35 focused tests and 11 release-gate tests passed. The full suite ran 1,102
tests with 23 skips and no failures.

### Download attempt

An authenticated browser opened one of the original links and Claude displayed
`Link expired`. No ZIP was downloaded in this attempt. A fresh export was
requested through Claude's Privacy settings with the full conversation date
range selected. The requester still needs the new delivery email. The
real manifest-plus-ZIP acceptance run remains pending. In a separate clean
installation trial with synthetic inputs, the wizard preserved one manifest
and all six ZIPs byte for byte. The kit passed verification, and the six ZIP
matches were reported as filename-only candidates.

### Synthetic regression checks

- The engineering runtime `3d560ed` passed 34 focused tests and the full
  1,101-test suite with 23 skips. All 11 release-gate tests passed.
- Clean install from engineering source and anonymous public GitHub checkout
  `58c6035` with a local wheelhouse. All 116 installed Python modules matched
  source in each run. A PTY ran the actual installed
  wizard on synthetic HTML, its SVG dependency and a design ZIP. All three
  saved files matched the originals byte for byte. The wizard reported a
  missing PDF before confirmation. The original inputs stayed unchanged and
  the installed `resources verify` accepted the kit.
- The runtime sandbox refused network access, external execution and a read
  outside the test scope. Credentials were excluded from the environment.
- A separate single-file run from anonymous public source `6e2a969` copied
  synthetic HTML byte for byte. With only the HTML selected, the report showed
  two missing references, including the SVG next to the source file. Original
  bytes and file metadata stayed unchanged. The sandbox also denied source
  writes during this run.

Installed Claude Desktop was identified by application metadata. Its profile
contained multiple Cowork namespaces. No user profile contents were inspected.
Download provenance metadata identified files attributed to the Claude app, but
provided no account attribution. No candidate file contents were opened during
discovery. The personal run read only the owner's selected file.
The wizard rejects both the Claude Desktop application profile and directories
that contain it before opening resource files. Live artifact state, cloud-only
content, Desktop chats, account import and native session continuation are
outside the verified scope. No model or hosted CI was used.

See the [resource inventory guide](RESOURCE_INVENTORY.md) for the user workflow.
