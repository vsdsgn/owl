import tempfile
import unittest
from pathlib import Path
from workledger.envelope import export_envelope, restore_envelope

class EnvelopeTests(unittest.TestCase):
    def test_opaque_tools_and_attachments_survive(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "portable.owlpack"
            messages = [{"role": "user", "content": "synthetic prompt", "extensions": {"vendor_field": {"sample": [1, 2, 3]}}}]
            events = [{"call_id": "call_1", "tool_name": "calculator", "status": "completed", "payload": {"input": {"expression": "2+2"}, "output": 4}}]
            attachments = [{"uri": "owl://assets/chart.png", "sha256": "a" * 64, "media_type": "image/png"}]
            export_envelope("Continue synthetic job", "chatgpt", path, messages=messages, tool_events=events, attachments=attachments)
            result = restore_envelope(path)
            self.assertEqual(result["envelope"]["tool_events"], events)
            self.assertEqual(result["envelope"]["messages"], messages)
            self.assertEqual(result["envelope"]["attachments"], attachments)
            self.assertFalse(result["tool_replay_permitted"])

    def test_invalid_digest_fails(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                export_envelope("goal", "source", Path(td)/"bad.owlpack", attachments=[{"uri":"owl://file", "sha256":"oops", "media_type":"text/plain"}])

    def test_invalid_tool_state_fails(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                export_envelope("goal", "source", Path(td)/"bad.owlpack", tool_events=[{"call_id":"id","tool_name":"calc","status":"running arbitrary code","payload":{}}])

    def test_invalid_message_role_fails(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                export_envelope("goal", "source", Path(td)/"bad.owlpack", messages=[{"role": [], "content": "text"}])

if __name__ == "__main__":
    unittest.main()
