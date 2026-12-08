import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "shunt"))

import hook_router

HERE = Path(__file__).resolve().parent
FIX = Path(hook_router.shunt.__file__).resolve().parent / "fixtures"


class AutoRoutingTests(unittest.TestCase):
    def setUp(self):
        FIX.mkdir(parents=True, exist_ok=True)
        (FIX / "large.py").write_text("def get_user(key):\n    return key\n" + "# synthetic line\n" * 420)
        (FIX / "small.py").write_text("def small():\n    return 1\n")
        self.event = {
            "tool_name": "Read",
            "cwd": str(HERE),
            "tool_input": {"file_path": str(FIX / "large.py")},
        }
        self.env = {
            "SHUNT_PILOT_ENABLED": "1",
            "SHUNT_PILOT_MODE": "route",
            "SHUNT_PILOT_AUTOROUTE": "1",
            "SHUNT_PILOT_NETWORK": "1",
            "SHUNT_MIN_AUTOROUTE_BYTES": "1",
            "SHUNT_MIN_AUTOROUTE_LINES": "350",
        }

    def good_reader(self, files, question):
        print("Function get_user defined at L1. It returns key at L2.")
        print("[SHUNT RECEIPT] " + json.dumps({
            "provider_cost": 0.001,
            "prompt_tokens": 900,
            "completion_tokens": 40
        }))

    def test_routes_good_summary_and_receipt(self):
        got = hook_router.decision(self.event, self.env, self.good_reader)
        data = got["hookSpecificOutput"]
        self.assertEqual(data["hookEventName"], "PreToolUse")
        self.assertEqual(data["permissionDecision"], "deny")
        self.assertIn("L1", data["permissionDecisionReason"])
        self.assertIn("targeted Read", data["permissionDecisionReason"])

    def test_observe_is_always_pass_through(self):
        env = {**self.env, "SHUNT_PILOT_MODE": "observe"}
        self.assertIsNone(hook_router.decision(self.event, env, self.good_reader))

    def test_economic_gate_skips_small_file(self):
        cfg = dict(self.env)
        cfg.pop("SHUNT_MIN_AUTOROUTE_BYTES")
        cfg.pop("SHUNT_MIN_AUTOROUTE_LINES")
        with patch.object(hook_router.shunt, "online") as reader:
            self.assertIsNone(hook_router.decision(self.event, cfg, reader))
            reader.assert_not_called()

    def test_no_autoroute_falls_back_to_original_read(self):
        env = {**self.env, "SHUNT_PILOT_AUTOROUTE": "0"}
        self.assertIsNone(hook_router.decision(self.event, env, self.good_reader))

    def test_default_guard_skips_420_line_file(self):
        env = {k: v for k, v in self.env.items()
               if k not in ("SHUNT_MIN_AUTOROUTE_BYTES", "SHUNT_MIN_AUTOROUTE_LINES")}
        def must_not_call(*args):
            raise AssertionError("420-line reads should not delegate")
        self.assertIsNone(hook_router.decision(self.event, env, must_not_call))

    def test_large_source_crosses_default_guard(self):
        fixture = FIX / "eligible_big.py"
        try:
            lines = ["def cache_key(user, region):", "    return str(user) + ':' + str(region)"]
            lines += ["# synthetic cache filler line %04d" % i for i in range(1300)]
            fixture.write_text("\n".join(lines) + "\n")
            event = json.loads(json.dumps(self.event))
            event["tool_input"]["file_path"] = str(fixture)
            env = {k: v for k, v in self.env.items()
                   if k not in ("SHUNT_MIN_AUTOROUTE_BYTES", "SHUNT_MIN_AUTOROUTE_LINES")}
            verdict = hook_router.decision(event, env, self.good_reader)
            self.assertEqual(verdict["hookSpecificOutput"]["permissionDecision"], "deny")
        finally:
            fixture.unlink(missing_ok=True)

    def test_no_network_falls_back(self):
        env = {**self.env, "SHUNT_PILOT_NETWORK": "0"}
        self.assertIsNone(hook_router.decision(self.event, env, self.good_reader))

    def test_targeted_read_not_intercepted(self):
        evt = json.loads(json.dumps(self.event))
        evt["tool_input"]["limit"] = 30
        self.assertIsNone(hook_router.decision(evt, self.env, self.good_reader))

    def test_small_file_not_intercepted(self):
        evt = json.loads(json.dumps(self.event))
        evt["tool_input"]["file_path"] = str(FIX / "small.py")
        self.assertIsNone(hook_router.decision(evt, self.env, self.good_reader))

    def test_outside_file_not_sent(self):
        evt = json.loads(json.dumps(self.event))
        evt["tool_input"]["file_path"] = "/etc/passwd"
        self.assertIsNone(hook_router.decision(evt, self.env, self.good_reader))

    def test_missing_receipt_falls_back(self):
        self.assertIsNone(hook_router.decision(
            self.event, self.env, lambda files, question: print("summary only")))

    def test_summary_without_line_citations_falls_back(self):
        def uncited(files, question):
            print("This source has an API and returns values.")
            print("[SHUNT RECEIPT] " + json.dumps({"provider_cost": 0.001}))
        self.assertIsNone(hook_router.decision(self.event, self.env, uncited))

    def test_model_error_falls_back(self):
        def bad(*args):
            raise RuntimeError("provider failed")
        self.assertIsNone(hook_router.decision(self.event, self.env, bad))

    def test_offline_index_not_accepted(self):
        def offline(*args):
            print("[OFFLINE INDEX; no AI inference]")
            print("[SHUNT RECEIPT] {}")
        self.assertIsNone(hook_router.decision(self.event, self.env, offline))

    def test_receipt_requires_provider_cost(self):
        def incomplete(*args):
            print("summary")
            print("[SHUNT RECEIPT] " + json.dumps({"model": "fake"}))
        self.assertIsNone(hook_router.decision(self.event, self.env, incomplete))


if __name__ == "__main__":
    unittest.main()
