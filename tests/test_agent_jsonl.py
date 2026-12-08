"""Strict offline Codex and Claude Code local JSONL import projections."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.agent_jsonl import import_agent_session
from workledger.agent_cli import import_to_directory
from workledger.assets import unpack_bundle
from workledger.portable import digest

SECRET = "SYNTHETIC_SECRET_TEXT_DO_NOT_EXPOSE"
CLI = [sys.executable, "-m", "workledger.agent_cli"]


def records(root, items):
    source = root / "session.jsonl"
    source.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
    return source


def codex(turn_mode="response_item"):
    items = [{"type": "session_meta", "payload": {"id": "synthetic-id"}}]
    if turn_mode in ("response_item", "both"):
        items += [
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                       "content": [{"type": "input_text", "text": SECRET}]}},
            {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                                                       "content": [{"type": "output_text", "text": "Synthetic answer"}]}},
        ]
    if turn_mode in ("event_msg", "both"):
        items += [
            {"type": "event_msg", "payload": {"type": "user_message", "message": SECRET}},
            {"type": "event_msg", "payload": {"type": "agent_message", "message": "Synthetic answer",
                                               "phase": "final_answer"}},
            {"type": "event_msg", "payload": {"type": "token_count", "total": 5}},
        ]
    return items


def claude():
    return [
        {"type": "user", "uuid": "one", "parentUuid": None, "message": {"role": "user",
                                                                      "content": SECRET}},
        {"type": "assistant", "uuid": "two", "parentUuid": "one", "message": {"role": "assistant",
             "content": [{"type": "text", "text": "Synthetic answer"}]}},
    ]


class AgentSessionTests(unittest.TestCase):
    def test_codex_response_item_event_msg_and_duplicate_streams(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for variant in ("response_item", "event_msg", "both"):
                with self.subTest(variant=variant):
                    envelope, report = import_agent_session("codex", records(root, codex(variant)), "Continue")
                    self.assertEqual([m["role"] for m in envelope["messages"]], ["user", "assistant"])
                    self.assertEqual(envelope["messages"][0]["content"], SECRET)
                    self.assertTrue(report["omitted_records_or_metadata"])
                    self.assertFalse(report["full_session_lossless"])
                    self.assertNotIn(SECRET, json.dumps(report))

    def test_codex_rejects_tool_calls_reasoning_compaction_and_conflicting_streams(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cases = [
                codex() + [{"type": "response_item", "payload": {
                    "type": "function_call", "name": "shell", "arguments": "{}"}}],
                codex() + [{"type": "response_item", "payload": {"type": "reasoning"}}],
                codex() + [{"type": "compacted", "payload": {}}],
                codex() + [{"type": "event_msg", "payload": {"type": "agent_message",
                                                             "message": "Different"}}],
                codex() + [{"type": "event_msg", "payload": {"type": "agent_message",
                                                             "message": "Intermediate", "phase": "commentary"}}],
                [{"type": "event_msg", "payload": {"type": "user_message", "message": SECRET}}],
            ]
            for items in cases:
                with self.subTest(items=items), self.assertRaises(ValueError):
                    import_agent_session("codex", records(root, items), "Continue")

    def test_codex_response_items_must_be_completed_and_known(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for marker in (
                {'status': 'in_progress'}, {'status': 'incomplete'},
                {'status': 'failed'}, {'status': 'mystery'},
                {'status': 123}, {'end_turn': False},
                {'end_turn': None}, {'end_turn': 'true'},
                {'unknown_finality': True},
            ):
                with self.subTest(marker=marker):
                    sample = codex()
                    sample[-1]['payload'].update(marker)
                    source = records(root, sample)
                    with self.assertRaisesRegex(ValueError,
                                                'status|unfinished|unsupported'):
                        import_agent_session('codex', source, 'Continue')
                    output = root / 'reject-output'
                    with self.assertRaises(ValueError):
                        import_to_directory('codex', source, 'Continue', output)
                    self.assertFalse(output.exists())
            for marker in (
                {'status': 'completed'},
                {'end_turn': True},
                {'status': 'completed', 'end_turn': True},
            ):
                with self.subTest(marker=marker):
                    sample = codex()
                    sample[-1]['payload'].update(marker)
                    envelope, report = import_agent_session(
                        'codex', records(root, sample), 'Continue')
                    self.assertEqual(len(envelope['messages']), 2)
                    self.assertEqual(report['message_count'], 2)

    def test_codex_requires_session_metadata_as_first_record(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            valid = codex()
            self.assertEqual(len(import_agent_session(
                'codex', records(root, valid), 'Continue')[0]['messages']), 2)
            invalid = [
                valid[1:] + valid[:1],
                [valid[1], valid[0], valid[2]],
                [{'type': 'turn_context', 'payload': {}}, *valid],
                [valid[0], valid[1], valid[0], valid[2]],
            ]
            for items in invalid:
                with self.subTest(items=items):
                    with self.assertRaisesRegex(
                            ValueError, 'session metadata'):
                        import_agent_session('codex', records(root, items), 'Continue')

    def test_claude_simple_text_user_and_assistant(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelope, report = import_agent_session("claude-code", records(root, claude()), "Continue")
            self.assertEqual(envelope["messages"], [
                {"role": "user", "content": SECRET},
                {"role": "assistant", "content": "Synthetic answer"},
            ])
            self.assertIn("parent_links_not_ported", report["omitted_records_or_metadata"])
            self.assertNotIn(SECRET, json.dumps(report))

    def test_claude_rejects_tool_use_thinking_sidechains_orphan_and_uuids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bad = [
                claude() + [{"type": "assistant", "message": {
                    "role": "assistant", "content": [{"type": "tool_use", "id": "x"}]}}],
                claude() + [{"type": "assistant", "message": {
                    "role": "assistant", "content": [{"type": "thinking", "thinking": "private"}]}}],
                claude() + [{"type": "user", "isSidechain": True, "message": {"role": "user", "content": SECRET}}],
                [{"type": "user", "uuid": "x", "parentUuid": "unknown",
                  "message": {"role": "user", "content": SECRET}}],
                claude() + [{"type": "user", "uuid": "one", "message": {"role": "user", "content": SECRET}}],
                claude() + [{"type": "user", "message": {"role": "assistant", "content": SECRET}}],
            ]
            for items in bad:
                with self.subTest(items=items), self.assertRaises(ValueError):
                    import_agent_session("claude-code", records(root, items), "Continue")

    def test_claude_requires_uuid_on_each_conversation_message(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cases = []
            absent_first = claude()
            absent_first[0].pop('uuid')
            absent_first[0].pop('parentUuid', None)
            cases.append(absent_first)
            absent_all = claude()
            for record in absent_all:
                record.pop('uuid', None)
                record.pop('parentUuid', None)
            cases.append(absent_all)
            absent_second = claude()
            absent_second[-1].pop('uuid')
            cases.append(absent_second)
            for case in cases:
                with self.subTest(case=case), self.assertRaisesRegex(
                        ValueError, 'Claude Code message UUID'):
                    import_agent_session('claude-code', records(root,case),'Continue')

    def test_claude_fork_and_second_root_do_not_flatten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fork = claude()
            fork.append({"type": "user", "uuid": "three", "parentUuid": "one",
                         "message": {"role": "user", "content": "Sibling branch"}})
            with self.assertRaisesRegex(ValueError, "diverging or disconnected"):
                import_agent_session("claude-code", records(root, fork), "Continue")
            second_root = claude()
            second_root.append({"type": "user", "uuid": "three", "parentUuid": None,
                                "message": {"role": "user", "content": "Second root"}})
            with self.assertRaisesRegex(ValueError, "diverging or disconnected"):
                import_agent_session("claude-code", records(root, second_root), "Continue")

    def test_hidden_channels_and_tool_metadata_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            hidden_codex = [
                {"type": "session_meta", "payload": {"id": "synthetic-id"}},
                {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                    "channel": "analysis",
                    "content": [{"type": "output_text", "text": SECRET}]}},
            ]
            tool_codex = [
                {"type": "session_meta", "payload": {"id": "synthetic-id"}},
                {"type": "response_item", "payload": {"type": "message", "role": "assistant",
                    "recipient": "python",
                    "content": [{"type": "output_text", "text": SECRET}]}},
            ]
            for case in (hidden_codex, tool_codex):
                with self.subTest(case=case), self.assertRaises(ValueError):
                    import_agent_session("codex", records(root, case), "Continue")
            claude_hidden = claude()
            claude_hidden[-1]["message"]["thinking"] = "private synthetic"
            with self.assertRaises(ValueError):
                import_agent_session("claude-code", records(root, claude_hidden), "Continue")
            claude_tool_result = claude()
            claude_tool_result[0]["toolUseResult"] = {"content": "synthetic"}
            with self.assertRaises(ValueError):
                import_agent_session("claude-code", records(root, claude_tool_result), "Continue")

    def test_malformed_jsonl_partial_input_and_source_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "truncated.jsonl"
            raw.write_text(json.dumps(codex()[0]) + "\n" + '{"type":"response_item","payload":')
            with self.assertRaises(ValueError):
                import_agent_session("codex", raw, "Continue")
            symlink = root / "link.jsonl"
            symlink.symlink_to(raw)
            with self.assertRaisesRegex(ValueError, "regular local"):
                import_agent_session("codex", symlink, "Continue")
            with self.assertRaises(ValueError):
                import_agent_session("unknown-agent", raw, "Continue")

    def test_cli_output_contains_verified_private_archive_not_message_body(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = records(root, codex())
            output = root / "converted"
            result = subprocess.run(CLI + ["import-jsonl", "codex", str(source), "Continue",
                                           str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(SECRET, result.stdout + result.stderr)
            envelope, assets, _ = unpack_bundle(output / "context.owlpack")
            self.assertEqual(envelope["messages"][0]["content"], SECRET)
            self.assertFalse(assets)
            self.assertEqual((output / "context.owlpack").stat().st_mode & 0o077, 0)
            report_raw = (output / "loss-report.json").read_bytes()
            ready = json.loads((output / "READY.json").read_text())
            self.assertEqual(ready["loss_report_sha256"], digest(report_raw))
            self.assertNotIn(SECRET, report_raw.decode())
            repeat = subprocess.run(CLI + ["import-jsonl", "codex", str(source), "Continue",
                                           str(output)], capture_output=True, text=True)
            self.assertNotEqual(repeat.returncode, 0)
            self.assertEqual(unpack_bundle(output / "context.owlpack")[0], envelope)

    def test_no_archive_on_unhandled_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = records(root, claude() + [
                {"type": "assistant", "message": {"role": "assistant",
                                                 "content": [{"type": "tool_use", "id": "x"}]}}
            ])
            output = root / "no-output"
            with self.assertRaises(ValueError):
                import_to_directory("claude-code", source, "Continue", output)
            self.assertFalse(output.exists())
            self.assertFalse(list(root.glob(".owl-agent-*")))


if __name__ == "__main__":
    unittest.main()
