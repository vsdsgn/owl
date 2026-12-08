"""One real-provider-shaped, synthetic, safe file-patch acceptance tests."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.openrouter_live_workspace_patch import (
    MODEL, FIXTURE, _safe_code, run, verify_saved,
)
from workledger.openrouter_probe import KEY_ENDPOINT, INFERENCE_ENDPOINT

GOOD_CODE = (
    "def normalize_task_title(title):\n"
    "    title = title.strip()\n"
    "    if not title:\n"
    "        raise ValueError('title required')\n"
    "    return title\n"
)


def response(code=GOOD_CODE, model=MODEL, cost=0.0004):
    return {
        "model": model,
        "choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": json.dumps({"code": code}),
            "reasoning_details": None,
        }}],
        "usage": {"cost": cost, "prompt_tokens": 80,
                  "completion_tokens": 45},
    }


def transport(calls, *, code=GOOD_CODE, model=MODEL, cost=0.0004):
    def send(method, url, key, body=None):
        assert key == "sk-or-synthetic-test"
        calls.append((method, url))
        if method == "GET":
            assert url == KEY_ENDPOINT
            return {"data": {"limit": 50, "limit_remaining": 49.8,
                "limit_reset": "monthly", "is_management_key": False,
                "is_provisioning_key": False, "include_byok_in_limit": True}}
        assert method == "POST" and url == INFERENCE_ENDPOINT
        assert body["model"] == MODEL and body["tool_choice"] == "none"
        assert body["max_tokens"] == 220
        assert body["stream"] is False
        return response(code=code, model=model, cost=cost)
    return send


class LivePatchTests(unittest.TestCase):
    def test_mock_transport_one_real_model_shaped_patch_and_offline_verify(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            output = Path(d) / "output"
            result = run("sk-or-synthetic-test", output, transport(calls))
            self.assertEqual(result["status"],
                             "VERIFIED_SYNTHETIC_REAL_MODEL_FILE_PATCH")
            self.assertEqual(result["modified_files"], 1)
            self.assertFalse(result["native_session_resumed"])
            self.assertFalse(result["provider_authenticity_verified"])
            self.assertEqual(result, verify_saved(output))
            self.assertEqual(calls,
                             [("GET", KEY_ENDPOINT), ("POST", INFERENCE_ENDPOINT)])
            self.assertEqual((output/"workspace"/"task_title.py").read_text(),
                             GOOD_CODE)
            self.assertEqual((output/"snapshot"/"files"/"0000.txt").read_text(),
                             FIXTURE)
            cmd = [sys.executable, "-m",
                   "workledger.openrouter_live_workspace_patch",
                   str(output), "--verify-only"]
            completed = subprocess.run(cmd, text=True, capture_output=True,
                                       check=True)
            self.assertEqual(json.loads(completed.stdout), result)

    def test_model_patch_ast_rejects_unapproved_programs(self):
        examples = [
            "import os\n" + GOOD_CODE,
            "def normalize_task_title(title):\n    return open('/etc/passwd').read()",
            GOOD_CODE.replace("title.strip()", "eval(title)"),
            GOOD_CODE.replace("ValueError('title required')",
                              "SystemExit('abort')"),
            GOOD_CODE.replace("return title", "return 42"),
            "def normalize_task_title(title):\n    title = title.strip()\n"
            "    if not title:\n        raise ValueError('required')\n"
            "    print('injected')\n    return title",
        ]
        for program in examples:
            with self.subTest(program=program[:25]):
                with self.assertRaises(ValueError):
                    _safe_code(program)

    def test_provider_fallback_or_cost_rejected_after_single_attempt(self):
        for name, opts in (
            ("wrong-model", {"model": "attacker/fallback"}),
            ("excessive-cost", {"cost": 1.5}),
            ("unsafe-code", {"code":
                "def normalize_task_title(title):\n"
                "    import os\n    return title"}),
        ):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as d:
                calls = []
                path = Path(d)/"output"
                with self.assertRaises(ValueError):
                    run("sk-or-synthetic-test", path, transport(calls, **opts))
                self.assertEqual(len(calls), 2)
                self.assertTrue((path/"attempt.json").exists())
                self.assertFalse((path/"receipt.json").exists())
                with self.assertRaises(ValueError):
                    verify_saved(path)

    def test_key_guard_fails_before_paid_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            calls = []
            def unsafe_key(method, endpoint, key, body=None):
                calls.append(method)
                return {"data": {"limit": 100000, "limit_remaining": 100000,
                    "limit_reset": None, "is_management_key": False,
                    "is_provisioning_key": False, "include_byok_in_limit": True}}
            out = Path(d)/"blocked"
            with self.assertRaisesRegex(ValueError, "cap policy"):
                run("sk-or-synthetic-test", out, unsafe_key)
            self.assertEqual(calls, ["GET"])
            self.assertFalse(out.exists())

    def test_response_and_workspace_tampering_refused(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/"result"
            run("sk-or-synthetic-test", out, transport([]))
            (out/"workspace"/"task_title.py").write_text(FIXTURE)
            with self.assertRaisesRegex(ValueError, "unsafe|function|unapproved|signature"):
                verify_saved(out)
            (out/"workspace"/"task_title.py").write_text(GOOD_CODE)
            receipt = out/"receipt.json"
            meta = json.loads(receipt.read_text())
            meta["reported_cost_usd"] = 500
            receipt.write_text(json.dumps(meta))
            with self.assertRaises(ValueError):
                verify_saved(out)

    def test_no_overwrite_and_no_unneeded_post(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)/"existing"
            out.mkdir()
            calls = []
            with self.assertRaises(ValueError):
                run("sk-or-synthetic-test", out, transport(calls))
            self.assertFalse(calls)


if __name__ == "__main__":
    unittest.main()
