# OpenRouter continuation in the main CLI and wizard

OWL can request a **single Python-function replacement and a new test module**
for a verified saved task. This is a bounded API route, not a native client,
general coding agent, session recovery or automatic test runner. The current
model is `anthropic/claude-haiku-5.5`.

The default is offline preparation. A paid proposal does not change the workspace;
review and application require a separate explicit approval.

## Wizard

Run `owl`, choose **10. OpenRouter reviewed patch**, then enter a prepared task
folder or choose a saved task by number. Choose one source session and original
USER message (Enter selects its last USER message), an existing Python source
file/top-level function, a new `tests/test_*.py` file, and the active goal.
The test parent directory must already exist. The wizard displays transfer losses
and the exact context fraction: one of the task's original visible messages plus
the selected function. All other transferred history remains local.

Declining the API prompt leaves a reusable offline proposal. After consenting,
provide an owner-only **key file path**, not the key itself, and a persistent
budget directory. The wizard shows the untrusted diff before asking whether to
apply it **only in the copied workspace**. Declining application retains the reply.
Reopen the same task in menu 10 to review/apply the retained reply without another
payment or repeating context selection. An unknown attempt is never replayed.

## CLI

Inspect source-session metadata without displaying dialogue or calling a provider:

```sh
owl continue openrouter sessions /path/to/prepared-task
```

Prepare a request, with a new proposal directory outside the task workspace:

```sh
owl continue openrouter prepare /path/to/prepared-task \
  --output /path/to/new-proposal \
  --file src/tasks.py --function count_tasks \
  --test-file tests/test_count_tasks_handoff.py \
  --session SESSION_ID --message 12 \
  --goal 'Implement the agreed count behavior and add regressions'
```

`--session` can be omitted for a single-session task. `--message` can be omitted
to select that session's last USER message. Over-limit payloads are rejected
before dispatch; no silent summarization or truncation is performed.

Only after reviewing the disclosure and authorizing spending:

```sh
owl continue openrouter run /path/to/new-proposal \
  --key-file /path/to/private-key-file \
  --budget-directory /path/to/persistent-budget \
  --approve-model-call --acknowledge-history-disclosure

owl continue openrouter status /path/to/new-proposal
owl continue openrouter review /path/to/new-proposal
```

Review prints a SHA-256 bound to that request and candidate code. After reviewing
every line, explicitly apply the same candidate:

```sh
owl continue openrouter apply /path/to/new-proposal \
  --approve-reviewed-patch --review-sha256 HASH_FROM_REVIEW
```

Application replaces only the selected function and creates only the named new
test file. It does not run tests or imported code. Run independent project checks
afterwards. `status`/`review` are for still-pending proposals; after application,
the receipt is `applied.json`, and the edited task is no longer a reusable pristine
preparation. Preserve the resulting project copy for continued work.

## Limits and integrity

- Requests are <=16 KiB, one original USER message and the selected function;
  output <=4096 tokens. No tools, plugins, fallback, inherited client credentials,
  auto-installation or provider-account changes.
- Use the **same budget directory across attempts**. The shipped budget is $5
  total / three POSTs, with $0.05 reserved per price-filtered request. Server
  provider-price filters constrain prompt/completion/request prices. Reported
  costs must fit the reservation; they are not an independent payment audit.
  Do not create a new directory to bypass an exhausted budget or authorization.
- Key files must be ordinary owner-only files outside the workspace. A pasted
  OpenRouter key in the path field is rejected without echoing it as an error
  filename. Known secret patterns in the selected prompt are refused; this is
  not a complete secret scanner. The explicit disclosure is still necessary.
- The saved workspace, history/index and source are reverified before dispatch
  and review/application. Source drift, changed plans/replies, signature changes,
  protected metadata paths, existing test files, symlinks and traversal are refused.
- A durable attempt marker is written before the POST. Timeouts/unknown accounting
  block another call until manually reconciled; malformed/incomplete responses
  remain private evidence, not successful proposals. A known preflight/setup
  failure before dispatch remains retryable with fresh consent.
- Apply requires the exact review hash. Structural AST/syntax checks **do not prove
  generated code safe**. No shell or test execution is built into this route.
  A two-file application failure rolls back the newly created test if source
  publication fails. A receipt failure after publication reports that files were
  already applied and must be inspected, not blindly retried.

Budget implementation lives in `workledger`, so installed CLI/wizard execution
does not import repository-only QA code. The previous QA import remains a shim
for retained evidence runners. Native destinations and existing wizard menus
1–9 remain unchanged; this does not add an OpenRouter consumer account or native
session target to the transfer format.
