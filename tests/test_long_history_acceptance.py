"""Bounded long-history acceptance for OWL: real transfer code, synthetic data only.

No network/model/provider calls; confirms explicit caps instead of truncating silently.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.unified_transfer import (
    MAX_SESSIONS, export_transfer, import_transfer, verify_transfer, _verify_import,
)


class LongHistoryAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-long-history-qa-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project = self.root / "synthetic-project"
        self.project.mkdir()
        (self.project / "CLAUDE.md").write_text("# Synthetic project context\n")
        (self.project / "TASKS.md").write_text("- [ ] Finish marker acceptance\n")
        self.sources = self.root / "sessions"
        for agent in ("claude", "codex"):
            (self.sources / agent).mkdir(parents=True)
        self.patch = patch("workledger.native_session_auto._stores",
                           return_value={agent: self.sources / agent
                                         for agent in ("claude", "codex")})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.output = self.root / "portable.owltransfer"

    def session(self, index, count=120):
        # One Codex JSONL session with scoped metadata and distinct visible
        # user/assistant message content; no real user history or credentials.
        rows = [{"type": "session_meta",
                 "payload": {"id": "synthetic-" + str(index),
                             "cwd": str(self.project)}}]
        for n in range(count):
            role = "user" if n % 2 == 0 else "assistant"
            value = "SYNTHETIC-%02d-%03d" % (index, n)
            if index == 0 and n == 0:
                value += " Authorization: Bearer " + ("z" * 28)
            item = {"type": "input_text" if role == "user" else "output_text",
                    "text": value}
            rows.append({"type": "response_item", "payload": {
                "type": "message", "role": role,
                "channel": "final" if role == "assistant" else None,
                "content": [item]}})
            if n == 0:
                rows.append({"type": "response_item", "payload": {
                    "type": "reasoning", "summary": "never migrate private reasoning"}})
                rows.append({"type": "response_item", "payload": {
                    "type": "function_call", "name": "shell_command",
                    "arguments": '{"command":"never execute"}'}})
        (self.sources / "codex" / ("session-%02d.jsonl" % index)).write_text(
            "\n".join(json.dumps(row) for row in rows) + "\n")

    def test_8_long_sessions_960_messages_verified_in_2_recipients(self):
        for idx in range(8):
            self.session(idx)
        result = export_transfer(
            self.project, self.output, "Read the synthetic handoff context",
            acknowledge_private_history=True)
        self.assertEqual(result["redacted_sessions"], 8)
        self.assertEqual(result["visible_messages"], 960)
        self.assertGreater(result["redaction_count"], 0)
        self.assertGreater(result["omitted_records_or_blocks"], 0)
        self.assertEqual(verify_transfer(self.output)["visible_messages"], 960)
        for agent in ("gemini", "opencode"):
            dest = self.root / agent
            imported = import_transfer(self.output, agent, dest)
            self.assertEqual(imported["session_contexts"], 8)
            self.assertEqual(_verify_import(self.output, dest), imported)
            combined = []
            for file in sorted((dest / "sessions").glob("*/OWL_VISIBLE_HISTORY.json")):
                content = json.loads(file.read_text())
                self.assertEqual(len(content["messages"]), 120)
                combined.extend(m["content"] for m in content["messages"])
            self.assertEqual(len(combined), 960)
            for idx in range(8):
                self.assertTrue(any("SYNTHETIC-%02d-119" % idx in m
                                    for m in combined))
            self.assertNotIn("never migrate private reasoning", "\n".join(combined))
            self.assertNotIn("never execute", "\n".join(combined))
            self.assertNotIn("z" * 28, "\n".join(combined))
        self.assertTrue((self.project / "TASKS.md").is_file())

    def test_over_1000_visible_messages_does_not_truncate(self):
        self.session(0, count=1001)
        with self.assertRaisesRegex(ValueError, "too many visible messages"):
            export_transfer(self.project, self.output,
                            "Do not silently omit older messages",
                            acknowledge_private_history=True)
        self.assertFalse(self.output.exists())

    def test_exceed_session_limit_rejects_before_archive(self):
        for idx in range(MAX_SESSIONS + 1):
            self.session(idx, count=2)
        with self.assertRaisesRegex(ValueError, "more matching sessions"):
            export_transfer(self.project, self.output, "Keep explicit limits",
                            acknowledge_private_history=True)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
