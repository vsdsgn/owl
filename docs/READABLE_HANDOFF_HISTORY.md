# History that native file tools can actually read

Fresh continuation workspaces contain `OWL_HANDOFF_HISTORY.md` alongside the
canonical `OWL_HANDOFF_CONTEXT.json`. The native launch prompt and project
instructions point to the readable view first. The canonical JSON schema and
message content remain unchanged.

The real Codex task transfer to Gemini/OpenCode/Hermes exposed a limitation of
file tools: they shorten long individual lines. A 5,569-byte one-line context
started with a 2,205-character source instruction message, placing the actual
task and its agreements beyond the returned prefix. Gemini reported shortened
lines; OpenCode's read result omitted the agreed error format. Correct archives
and hashes alone had not established usable context.

The view labels each session/message and emits its content as JSON string
fragments of at most 200 original characters. Concatenating decoded fragments
within a message without separators reconstructs the exact original text,
including whitespace, control characters, Unicode and code. Even worst-case
escaped fragment lines stay below common native 2K per-line truncation limits.
Total view size is bounded to 4 MiB; the original context remains bounded to 2 MiB.
Messages are reference data, not permission grants or tool commands.

OWL creates the view privately (0600), tracks it in the preparation manifest and
excludes it from static-source capability inventories. Native file policies allow
reading it and deny model writes to OWL metadata. Verification reconstructs the
view from the immutable verified import and checks both it and the canonical
context before invocation. Mutating either fails without starting the model.

Older preparations without this view retain their JSON fallback. For a native
client with line-limited reads, prepare a fresh continuation from the retained
archive; this feature does not rewrite existing preparations or remove evidence.
The readable view currently belongs to prepared continuation workspaces, including
the wizard's **Migrate and continue** path. Older/plain bulk recipient folders
continue to expose their existing project-history JSON.

The launch prompt also states the actual read-only/write approval, prioritizes
historical agreements relevant to the current request and lists available file
tools. Write approval asks for implementation before the summary; no terminal,
search or test-execution permissions were added to the three file-only clients.
Up to eight verified file paths mentioned in the current goal and latest source
user requests form an initial task focus. Exploratory assistant messages do not
expand that list. This is a starting hint, not a new permission grant; all existing
file policies still apply. File tools can still paginate large histories—the view
fixes per-line shortening, not unlimited model context.
Gemini has a 16-turn ceiling and Hermes 12, within their existing process budgets
(150 seconds overall, Hermes CLI 140). Detailed native event logs are capped at
4 MiB; final answers stay capped at 256 KiB. A native response alone still does
not prove task completion; project acceptance checks remain separate.

Regressions cover long-line truncation with exact reconstruction, Unicode/control
characters, total-size limits, private file permissions, pre-call tamper rejection,
legacy fallback, explicit execution modes, client budgets, large recovered tool
errors and separate evidence/answer bounds. The real-project native runs and their
earlier failures are recorded separately in the acceptance evidence.
