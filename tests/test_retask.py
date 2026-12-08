"""Safe goal-change handoff between supported text models, no provider calls."""
import copy
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.mvp_cli import SYNTHETIC, prepare_mvp
from workledger.retask import retask
from workledger.public_cli import main


class RetaskTests(unittest.TestCase):
    def test_completed_text_retained_and_new_goal_is_independent(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            initial = root / "first.owlpack"
            pack_bundle(SYNTHETIC, {}, initial)
            original_hash = initial.read_bytes()
            second = root / "next.owlpack"
            result = retask(initial, "Find a concurrency bug.", second)
            self.assertEqual(result["status"], "OFFLINE_NEXT_GOAL_PREPARED")
            self.assertEqual(result["network_calls"], 0)
            self.assertEqual(initial.read_bytes(), original_hash)
            old, _, _ = unpack_bundle(initial)
            changed, assets, _ = unpack_bundle(second)
            self.assertEqual(changed["messages"], old["messages"])
            self.assertEqual(changed["goal"], "Find a concurrency bug.")
            self.assertEqual(assets, {})
            self.assertEqual(second.stat().st_mode & 0o077, 0)
            first_output_bytes = second.read_bytes()
            with self.assertRaisesRegex(ValueError, "new local file"):
                retask(initial, "Different goal.", second)
            self.assertEqual(second.read_bytes(), first_output_bytes)

    def test_next_model_request_receives_new_goal_after_old_dialogue(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            initial = root / "first.owlpack"
            pack_bundle(SYNTHETIC, {}, initial)
            second = root / "next.owlpack"
            retask(initial, "Test database transactions.", second)
            output = root / "next-route"
            report = prepare_mvp(
                "owlpack", second, "Test database transactions.",
                "openrouter", "google/gemini-3.1-flash-lite", output)
            self.assertEqual(report["messages"], 2)
            raw = (output / "route/target.json").read_text()
            self.assertIn("Test database transactions.", raw)
            self.assertIn("Synthetic example:", raw)

    def test_refuse_unfinished_tool_or_opaque_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for kind in ("unfinished", "tool", "extensions"):
                with self.subTest(kind=kind):
                    env = copy.deepcopy(SYNTHETIC)
                    if kind == "unfinished":
                        env["messages"].append(
                            {"role": "user", "content": "Pending text"})
                    elif kind == "tool":
                        env["tool_events"] = [{
                            "call_id": "t1", "tool_name": "shell",
                            "status": "completed", "payload": {},
                        }]
                    else:
                        env["messages"][-1]["extensions"] = {"opaque": True}
                    source = root / (kind + ".owlpack")
                    pack_bundle(env, {}, source)
                    out = root / (kind + "-out.owlpack")
                    with self.assertRaisesRegex(ValueError, "text-only|completed"):
                        retask(source, "New objective", out)
                    self.assertFalse(out.exists())

    def test_cli_dispatch_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            original = root / "original.owlpack"
            pack_bundle(SYNTHETIC, {}, original)
            code = main([
                "retask", str(original), "--goal", "Find bugs",
                "--output", str(root / "next.owlpack")])
            self.assertEqual(code, 0)
            self.assertTrue((root / "next.owlpack").is_file())


if __name__ == "__main__":
    unittest.main()
