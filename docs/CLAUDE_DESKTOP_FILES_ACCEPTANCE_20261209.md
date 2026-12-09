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
discovery.
The wizard rejects both the Claude Desktop application profile and directories
that contain it before opening resource files. Acceptance with a real,
explicitly identified personal saved artifact is pending. Live artifact state,
cloud-only content, Desktop chats, account import and native session continuation
are outside the verified scope. No model or hosted CI was used.

See the [resource inventory guide](RESOURCE_INVENTORY.md) for the user workflow.
