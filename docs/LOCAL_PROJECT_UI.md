# OWL Local Project UI — reviewed static-file handoff

This is the first **usable local browser interface** for OWL. It does not call AI models. It prepares, checks and continues verified project packages through an explicit review-and-consent flow.

## Start on your own Mac or computer

Python 3.11+ is required. From the OWL checkout:

    python3 -m pip install -e .
    mkdir -p "$HOME/.owl/handoffs"
    chmod 700 "$HOME/.owl/handoffs"
    owl-project-ui --workspace "$HOME/Projects" --output-root "$HOME/.owl/handoffs" --port 8765

The workspace must contain **project subfolders with an ordinary CLAUDE.md**. The interface lists eligible files only (not hidden credential files) and requires explicit file selection. Copy and open the complete http://127.0.0.1:8765/#token=… URL printed by the terminal. After the page loads, the session token is removed from browser URL history and held only in page memory. On refresh, reopen the original terminal URL.

The server **only binds to 127.0.0.1**. Never publish it or put it behind a public reverse proxy.

## Three-step flow

Choose a project, select 1–24 eligible UTF-8 files (including CLAUDE.md), choose the source artifact and target provider/model, and describe the continuation goal. Click **Проверить перенос** to see each file's SHA-256 and explicit limitations. Original file contents are not printed in the preview.

Approve both disclosures. **Создать пакет** re-reads every file and refuses any drift since review; it publishes a new verified archive and a provider-native request in the private output directory. **Повторно проверить целостность** checks it again. Optional continuation accepts a user-supplied provider-shaped JSON response with explicit acknowledgement and prepares another request, without inference.

All actions reuse the existing OWL project validation, including secret/path and binary-denial checks.

## Security

- Ephemeral random URL-fragment session token; API requires X-OWL-Session.
- DNS-rebinding/CSRF defense: strict localhost Host and same-origin Origin validation; 96 KiB JSON body cap; no CORS.
- Static HTML/CSS/JS, no external scripts, CDNs, images or fonts. Strict CSP disallows inline scripts and framing.
- No provider calls, credential transfers, skill/tool/automation execution, deployment or native agent-session migration.
- Selected files are included as plaintext in the output package. If the user later sends the request to a provider, that provider will receive their contents.
- Source project paths must be immediate directories under the explicit workspace, and handoff outputs must be outside that workspace.
- For VPS access, use a trusted SSH port forward to localhost; never open the port publicly.
- Synthetic fixtures only for release verification. Do not export corporate Design Bro data to an unapproved destination.

## Current limitations

This is a local web shell, not a public SaaS, iOS/Android installer, or multi-user remote service. Four supported provider formats prepare API requests, but the UI does not invoke models. Native session/account, hidden reasoning, live tool state, executable skills, OAuth authorizations and automations are unsupported.

The separately verified real-model artifact pilot is described in REAL_SOURCE_TO_CODE_E2E_20261106.md.

## QA

    python3 -m unittest discover -s tests -p test_project_ui.py -v
    node --check workledger/project_ui.js
    python3 -m unittest discover -s tests

The HTTP suite covers Host/Origin/token authorization, file scoping, preview/prepare/verify/next, altered secondary-file rejection, JSON limits and secret non-disclosure.
