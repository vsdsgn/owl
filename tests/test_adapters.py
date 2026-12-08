import tempfile
import unittest
from pathlib import Path
from workledger.adapters import export_handoff, import_handoff
from workledger.portable import pack, unpack

class HandoffTests(unittest.TestCase):
    def test_openai_anthropic_roundtrip(self):
        messages = [{"role": "system", "content": "Be concise"}, {"role": "user", "content": "Continue project"}]
        handoff = export_handoff(messages, "Continue project", "openai", "anthropic")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "handoff.owlpack"
            pack(handoff, path)
            restored, _ = unpack(path)
            payload = import_handoff(restored, "anthropic")
            self.assertEqual(payload["system"], "Be concise")
            self.assertEqual(payload["messages"][0]["content"], "Continue project")

    def test_google_mapping(self):
        context = export_handoff([{"role": "assistant", "content": "Done"}], "Next", "qwen", "google")
        self.assertEqual(import_handoff(context, "google")["contents"][0]["role"], "model")

    def test_reject_lossy_tool_mapping(self):
        messages = [{"role": "tool", "content": "tool result"}]
        for target in ("anthropic", "google"):
            context = export_handoff(messages, "task", "openai", target)
            with self.assertRaisesRegex(ValueError, "lossy conversion"):
                import_handoff(context, target)

    def test_target_mismatch(self):
        context = export_handoff([], "Task", "deepseek", "anthropic")
        with self.assertRaises(ValueError):
            import_handoff(context, "openai")

if __name__ == "__main__":
    unittest.main()
