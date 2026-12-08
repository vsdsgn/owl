# Full large Codex project history, without model execution

Later scoped result, 2026-11-30: [one real personal-subscription Claude read-only
check](CLAUDE_HISTORY_READONLY_ACCEPTANCE_20261130.md) retrieves two exact owner
answers from this prepared history with traced reads and unchanged workspace.
The offline preparation evidence below is retained; this does not imply all
sessions were read or an editing task completed.

The owner's actual OWL project exposed three practical limits: 49 selected Codex
sessions, a roughly 90 MB raw journal and about 23 MB of visible text across the
sessions. The previous 12-session/64 MiB raw/2 MiB combined caps prevented this
handoff. Some source messages also exceeded the 100,000-character envelope limit.

The wizard now supports **project** at the source prompt, one exact project path,
then **codex** as the history source. It uses only that project's non-archived
entries from the existing local Codex `state_5.sqlite` thread table. This avoids
opening unrelated project bodies, other native stores or credentials. Every
selected JSONL is still checked against the project throughout export. Unsafe,
missing, conflicting or unexportable indexed sources stop the transfer; there
is no automatic chat selection, summarization or silent truncation.
An indexed session with no supported visible text is retained as an empty
projection with recorded omissions; no filler text is invented. Legacy direct
single-session export still rejects an empty projection by default.

The index is read as an immutable main-database snapshot, creating no sidecars.
WAL-only/unindexed/archived threads are outside that declared selection; this is
not a claim to have found every session in every Codex version. The owner-selected
49 entries are the concrete acceptance target.

Large raw journals are streamed with SHA-256 before/after export. Raw JSONL is
not copied into the transfer. Limits remain explicit: 256 MiB raw source,
4 MiB record, 1,000 original visible messages / 3 MiB redacted text per session,
128 sessions and 32 MiB combined history. Existing archive bounds still apply.
Source mutation, scope changes and over-limit inputs fail before publication.

Long visible messages are redacted **before** being split into envelope frames
of at most 100,000 characters. Ordered, typed, complete fragment metadata restores
the exact original role/text, up to one Mi character per original message. The
global envelope limit is unchanged. Archive counters describe original messages,
not fragments. The recipient's project JSON and task context contain reconstructed
original messages; hashes and validation detect changed/missing/reordered fragments.

Only verified generated history gets the larger file allowance. Ordinary source
files retain their 4 MiB bound. A large continuation additionally includes a
verified `OWL_HANDOFF_INDEX.json` mapping all sessions to line ranges in the
existing line-bounded `OWL_HANDOFF_HISTORY.md`. Its instructions tell Claude to
read the index first and then the needed session ranges; the full JSON remains
available. An index is not proof that a model has read those sessions.

Supported visible text is preserved after recorded token redactions. Hidden
reasoning, tools/results, duplicate event streams, native identity, auth and
runtime state remain explicit omissions. This does not reconstruct a native
Claude conversation or prove that Claude uses the history; no model call is
needed to prepare and independently verify it.

Ten offline regressions cover 49-session preparation, empty indexed sessions, long-message framing and
Unicode/redaction reconstruction, indexed project isolation, path/view rejection,
scope changes, raw streaming beyond 64 MiB, changed sources/record bounds and the
exact-project wizard with model decline. The older combined-cap test now injects
a smaller configured bound instead of treating every history above 2 MiB as invalid.

## Real installed handoff — no Claude execution

Frozen product **dce727ab9dffe78e4246eccc8c98f31d90ef0118** is installed in a new
daily-runtime release alongside the retained previous runtimes. All **116 package
files** match the wheel. The same `~/Applications/OWL.command` starts it, with
the existing separate OWL config; the practice environment and old global CLI
are untouched. Wheel/sdist reproduction passes, without downloads:

| Artifact | SHA-256 |
| --- | --- |
| Wheel | `0bb3cbecea680178dd1a358dd4b9e5c0be07c006c6a1f7b30b524def71ac04ff` |
| Sdist | `121873985db9069f6692ed36ce7fc74b96997692221e6a17ffd2f3e06ab44ddb` |

An actual installed wizard used **project → ~/Projects/owl → codex → claude**,
with no manual chat selection, created an encrypted backup and prepared the task.
It retained **all 49 indexed sessions**, including one with zero visible messages.
An independent oracle with no OWL imports verifies **2276 original visible
messages / 23,247,110 UTF-8 bytes after 7 approved redactions**, in the nested
archives, recipient context, task context and all indexed readable ranges.
All **516 selected source files** match; **518 archive entries** include generated
metadata/instructions. The report records **14 excluded filesystem entries** and
**24,949 omitted nonpublic/duplicate records or blocks**; no selected session is
silently dropped. These counters do not promise a complete native-state inventory.

The first real attempt exposed the empty-visible-session blocker and was retained
with its private diagnostics. It produced no final preparation and called no
model. The final attempt succeeds after that fix. Its first independent comparison
correctly noticed a concurrent append in another active project session: 34
messages at the precheck versus 35 at export. The final oracle requires every
pre-transfer message to remain intact and every exported message to be an exact
source prefix bounded by pre/post captures. It verifies immutable native prefixes
while allowing later appends. One concurrent visible append was included. This
is a per-source snapshot, not an atomic freeze or ongoing sync of live agents.
Two additional checker regressions reject loss, reordering, fabrication and
future data while accepting a valid append. Historical source files are checked
against the recorded project commit when follow-up QA/docs have changed them.

A second installed wizard process reopens the task by catalog number without a
second backup password, displays losses and declines Claude again. The prepared
task remains byte-identical, with no call evidence. Private result/report/key
locations are retained locally; no dialogue, source index, raw journal or backup
passphrase is committed to Git. The user-facing result identifies the actual
workspace, index, backup and private password file.

Final frozen **extracted-sdist suite: 979 tests OK, 27 skipped**; **11 release
gates PASS**. Ten product regressions are included; two later append-oracle
regressions pass separately. The earlier 978-test checkout/source checkpoint is
retained. One initial sdist QA run used a build-only venv without cryptography;
its failures are retained and the corrected run uses the secure QA interpreter.
No test expectation was weakened to resolve environment errors.

[Sanitized acceptance and log hashes](../tests/evidence/full-codex-owl-history-20261126.json).
This proves full **supported visible-text preparation for the selected 49
sessions**, not native-session recovery or actual Claude use. No model/hosted CI,
merge, release, deploy, account/access or corporate/Asya/Paperclip change occurred.
No new live-route or independent-human acceptance is claimed.
