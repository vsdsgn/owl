# Bounded navigation for a named transferred session

The 2026-11-30 real Claude write attempt exhausted its 12-turn limit before
editing. Its goal already named the source session, but the client still spent
turns searching the combined large history and exploring source. The native trace
and that failed acceptance remain retained; this follow-up makes no new model call.

The normal continuation command builder, used by CLI and wizard execution, now
adds concrete line pointers when a Claude goal explicitly names a session present
in the existing verified index. Each hint includes the complete session range
and a tail window of at most **80 lines**. For a latest-task request the client
can read that window directly; an older question still needs the appropriate
earlier part of the indexed range. At most three hints are emitted, without
removing sessions from the index or limiting access to their full history.
No matching named session means no generated hint or invented "latest" session.

The helper reads only the bounded v1 index, not dialogue text. Identities match
whole tokens; unsafe fields, duplicate identities and invalid ranges are refused.
Before any actual invocation, the existing workspace verifier still compares the
index with the imported archive. The index format, archive, task manifest and
saved preparations are unchanged. These pointers are navigation metadata, not
summaries, authorizations or proof that the client read any session.

For approved Claude write mode the prompt also states the existing 12-turn limit,
suggests at most four initial source/test reads for a small fix, and reserves
turns for edits and a final answer. Source-file hints now follow task/history
navigation instead of a conflicting "start with these files" instruction.
The prompt accurately states that native shell/test-execution tools are absent.
No tools, permissions, provider routes, retry policy or turn limit were expanded.

## Offline validation

Five new regressions cover index-only access without history mutation, exact
identity matching, short-range/off-by-one boundaries, bounded hint count with an
unchanged complete index, malformed ranges/duplicates/links, and write/read-only
prompt and permission behavior. **50 targeted tests PASS**.
The full current-checkout suite passes **994 tests (23 skipped)** on macOS arm64 /
CPython 3.11.16, and **11 release gates PASS**. Test environment excludes model/API
credentials and live-test opt-ins. The source change is commit **a8f5414**;
the installed artifact was not rebuilt or replaced.

A separate check on the retained **real 49-session preparation** produces the
session range **45230–47418** and tail **47339–47418** (80 lines). That window
contains the owner's actual full-history task, **Message 473**, byte-exact after
decoding its readable fragments and comparing the canonical transferred message.
The index, readable history and canonical context remain byte-identical.
Their hashes also match the retained fingerprints from the earlier verified
preparation. [Sanitized offline evidence](../tests/evidence/history-navigation-20261208.json)
records pointers, scope, test counts, resource-governor tasks and log hashes;
private retained logs contain no newly supplied credentials or copied dialogue.
This establishes correct pointers for the previous case, not successful native
continuation or an improved measured inference cost. No fresh native invocation
has been authorized or performed.

All tests/build work uses the owner's `resourcectl run … background` governor.
Hosted CI remains owner-deferred. Installed dce727a, frozen bundles, previous real
read-only PASS, real write FAILED_MAX_TURNS, 14/20 route matrix and independent
human acceptance are unchanged. The newly mentioned OpenRouter account/key is
**not configured or tested by this follow-up**. Secrets must stay out of chat,
Git, test output and public evidence; future paid API work needs an explicit
spending/call limit. No account/access change, model/API call, merge/release/deploy
or Asya/Paperclip operation was performed.
