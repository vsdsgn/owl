import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "shunt"))

import shunt

HERE = Path(__file__).resolve().parent
FIX = Path(shunt.__file__).resolve().parent / "fixtures"

class ShuntTests(unittest.TestCase):
    def setUp(self):
        FIX.mkdir(parents=True, exist_ok=True)
        (FIX / "small.py").write_text("def f():\n    return 1\n")
        (FIX / "large.py").write_text("def cache_key(v):\n    return v\n" + "".join("# cache invalidation " + str(i) + "\n" for i in range(420)))
        (FIX / ".env").write_text("SECRET=TEST\n")
        (FIX / "longlink.py").unlink(missing_ok=True)
        (FIX / "longlink.py").symlink_to(FIX / "large.py")
        self.large = str(FIX / "large.py")
        self.base = {"tool_name":"Read", "cwd":str(HERE), "tool_input":{"file_path":self.large}}
        self.env = {"SHUNT_PILOT_ENABLED":"1", "SHUNT_PILOT_MODE":"enforce"}
    def tearDown(self):
        (FIX / "longlink.py").unlink(missing_ok=True)

    def invoke(self, event, env=None):
        out = io.StringIO()
        with patch.dict(os.environ, env or self.env), patch("sys.stdin", io.StringIO(json.dumps(event))), contextlib.redirect_stdout(out):
            code = shunt.hook()
        self.assertEqual(0, code)
        return out.getvalue()

    def test_large_read_denied_in_enforce(self):
        result = json.loads(self.invoke(self.base))
        self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
    def test_small_file_passes(self):
        evt = json.loads(json.dumps(self.base))
        evt["tool_input"]["file_path"] = str(FIX / "small.py")
        self.assertEqual("", self.invoke(evt))
    def test_targeted_read_passes(self):
        evt = json.loads(json.dumps(self.base))
        evt["tool_input"]["limit"] = 20
        self.assertEqual("", self.invoke(evt))
    def test_observe_does_not_block(self):
        env = {**self.env,"SHUNT_PILOT_MODE":"observe"}
        self.assertEqual("", self.invoke(self.base, env))
    def test_disabled(self):
        env = {**self.env, "SHUNT_PILOT_ENABLED":"0"}
        self.assertEqual("", self.invoke(self.base, env))
    def test_parent_allowlist(self):
        evt = json.loads(json.dumps(self.base))
        evt["tool_input"]["file_path"] = "/etc/passwd"
        self.assertEqual("", self.invoke(evt))
    def test_secret_is_rejected(self):
        self.assertIsNone(shunt.safe_path(str(FIX / ".env")))
    def test_symlink_is_rejected(self):
        self.assertIsNone(shunt.safe_path(str(FIX / "longlink.py")))
    def test_offline_index_has_no_api(self):
        files = shunt.load([self.large])
        self.assertEqual(len(files), 1)
        out=io.StringIO()
        with patch.dict(os.environ, {"SHUNT_PILOT_NETWORK":"0"}), contextlib.redirect_stdout(out):
            shunt.online(files, "cache invalidation")
        self.assertIn("OFFLINE INDEX", out.getvalue())
        self.assertIn("large.py", out.getvalue())
    def test_no_paid_call_without_key(self):
        files=shunt.load([self.large])
        with patch.dict(os.environ, {"SHUNT_PILOT_NETWORK":"1"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "Missing dedicated"):
                shunt.online(files, "cache")
    def test_provider_cap_rejects_oversized_key_before_post(self):
        env = {
            "SHUNT_PILOT_NETWORK": "1",
            "SHUNT_OPENROUTER_TEST_KEY": "sk-or-synthetic-test",
            "SHUNT_INPUT_USD_PER_MTOK": "0.25",
            "SHUNT_OUTPUT_USD_PER_MTOK": "1.5",
            "SHUNT_MODEL": "google/gemini-3.1-flash-lite",
        }
        with patch.dict(os.environ, env):
            with patch.object(shunt, "_provider_json", return_value={
                "data": {"limit": 100, "limit_remaining": 100}
            }) as transport:
                with self.assertRaisesRegex(RuntimeError, "failed verification"):
                    shunt.online(shunt.load([self.large]), "explain")
                self.assertEqual(transport.call_count, 1)
                self.assertEqual(transport.call_args.args[0], "GET")

    def test_capped_synthetic_summary_has_cost_receipt(self):
        env = {
            "SHUNT_PILOT_NETWORK": "1",
            "SHUNT_OPENROUTER_TEST_KEY": "sk-or-synthetic-test",
            "SHUNT_INPUT_USD_PER_MTOK": "0.25",
            "SHUNT_OUTPUT_USD_PER_MTOK": "1.5",
            "SHUNT_MODEL": "google/gemini-3.1-flash-lite",
        }
        replies = [
            {"data": {"limit": 50, "limit_remaining": 5}},
            {"choices": [{"message": {"content": "Cache key at L1"}}],
             "usage": {"cost": 0.002, "prompt_tokens": 800, "completion_tokens": 20}},
        ]
        output = io.StringIO()
        with patch.dict(os.environ, env), patch.object(shunt, "_provider_json", side_effect=replies) as transport, contextlib.redirect_stdout(output):
            shunt.online(shunt.load([self.large]), "explain")
        self.assertEqual(transport.call_count, 2)
        self.assertIn("Cache key at L1", output.getvalue())
        self.assertIn("SHUNT RECEIPT", output.getvalue())

    def test_disallow_escape(self):
        with self.assertRaises(ValueError):
            shunt.load(["/etc/passwd"])
    def test_oversized(self):
        huge=FIX / "huge.py"
        try:
            huge.write_text("x" * 120100)
            with self.assertRaisesRegex(ValueError, "120 KB"):
                shunt.load([str(huge)])
        finally:
            huge.unlink(missing_ok=True)

if __name__ == "__main__":
    unittest.main()
