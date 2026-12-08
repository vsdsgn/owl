"""Pre-release safety gates: intentionally red until issues 20 and 21 close."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from workledger.chatgpt_import import audit_conversation, import_conversation


def fixture(**fields):
    msg = {"author": {"role": "assistant"}, "content": {"content_type": "text", "parts": ["synthetic text"]}}
    msg.update(fields)
    return [{"id": "synthetic-id", "current_node": "n", "mapping": {"n": {"parent": None, "message": msg}}}]


class HiddenTurnGate(unittest.TestCase):
    def assert_rejected(self, **fields):
        data = fixture(**fields)
        report = audit_conversation(data, "synthetic-id")
        self.assertFalse(report["selected_text_importable"])
        self.assertEqual(report["rejected_selected_messages"], 1)
        with self.assertRaises(ValueError):
            import_conversation(data, "synthetic-id", "Synthetic goal")

    def test_tool_recipient(self):
        self.assert_rejected(recipient="python")

    def test_non_final_channel(self):
        self.assert_rejected(channel="analysis")

    def test_hidden_flag(self):
        self.assert_rejected(metadata={"is_visually_hidden_from_conversation": True})

    def test_metadata_channel(self):
        self.assert_rejected(metadata={"channel": "analysis"})

    def test_public_final_turn_still_works(self):
        report = audit_conversation(fixture(recipient="all", metadata={"channel": "final"}), "synthetic-id")
        self.assertTrue(report["selected_text_importable"])


class ExistingOutputGate(unittest.TestCase):
    def test_dangling_link_must_not_be_replaced(self):
        with tempfile.TemporaryDirectory(prefix="owl-release-gate-") as directory:
            root = Path(directory)
            source = root / "fixture.json"
            source.write_text(json.dumps({"schema": "owl-context-envelope-1", "goal": "Synthetic", "source": "fixture", "messages": [{"role": "user", "content": "Hello"}], "tool_events": [], "attachments": []}), encoding="utf-8")
            output = root / "bundle.owlpack"
            missing = root / "missing"
            output.symlink_to(missing)
            result = subprocess.run([sys.executable, "-m", "workledger.handoff_cli", "pack", str(source), str(output)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(output.is_symlink())
            self.assertFalse(missing.exists())


if __name__ == "__main__":
    unittest.main()
