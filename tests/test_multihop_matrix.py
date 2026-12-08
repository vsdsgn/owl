"""Synthetic 3-hop OWL provider-adapter fidelity and tamper tests."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.multihop_matrix import (
    INITIAL, INVARIANTS, _artifact, _request_assistant_text,
    _response, _run_route, run_matrix, verify_report,
)
from workledger.portable import canonical, digest


class MultihopMatrixTests(unittest.TestCase):
    def test_all_64_three_hop_routes_preserve_json_artifacts(self):
        report = run_matrix()
        self.assertEqual(report["route_count"], 64)
        self.assertEqual(report["verified_hops"], 192)
        self.assertEqual(report["provider_interfaces"],
                         ["openai", "openrouter", "anthropic", "gemini"])
        self.assertEqual(report["source_artifact_sha256"], digest(canonical(INITIAL)))
        self.assertFalse(report["model_inference_performed"])
        self.assertFalse(report["provider_identity_authenticated"])
        self.assertFalse(report["native_agent_session_resumed"])
        self.assertEqual(report["provider_cost_usd"], 0)
        self.assertEqual(report["network_calls"], 0)
        self.assertEqual(report["tool_executions"], 0)

    def test_nontrivial_cross_provider_route(self):
        result = _run_route(("anthropic", "gemini", "openai"))
        self.assertEqual(result["route"],
                         ["anthropic", "gemini", "openai"])
        self.assertEqual(result["final_revision"], 3)
        self.assertEqual(result["messages"], 8)
        self.assertEqual(len(result["final_sha256"]), 64)

    def test_artifact_structure_invariants_are_fail_closed(self):
        valid = canonical(INITIAL).decode()
        self.assertEqual(_artifact(valid), INITIAL)
        variants = [
            dict(INITIAL, invariants=["persistent-task-id"]),
            dict(INITIAL, invariants=list(reversed(INVARIANTS))),
            dict(INITIAL, project="not Pocket Tasks"),
            dict(INITIAL, revision=True),
            dict(INITIAL, revision=1),
            dict(INITIAL, steps=[{}]),
            dict(INITIAL, unknown="injected"),
        ]
        for value in variants:
            with self.subTest(value=value), self.assertRaises(ValueError):
                _artifact(canonical(value).decode())
        for raw in ('not JSON', '', '[]', 'null', '{"project":"Pocket Tasks"}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                _artifact(raw)

    def test_incomplete_previous_context_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "missing prior"):
            _request_assistant_text({
                "provider": "openai",
                "body": {"messages": [{"role": "user", "content": "text"}]},
            })

    def test_provider_reply_shapes_do_not_claim_execution(self):
        text = canonical(INITIAL).decode()
        for provider in ("openai", "openrouter", "anthropic", "gemini"):
            with self.subTest(provider=provider):
                response = _response(provider, text)
                self.assertNotIn("tool_calls", json.dumps(response))
                self.assertNotIn("reasoning_details", json.dumps(response))
        with self.assertRaises(ValueError):
            _response("unknown", text)

    def test_report_is_independently_regenerated_and_tamper_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "matrix.json"
            expected = run_matrix()
            path.write_bytes(canonical(expected))
            self.assertEqual(verify_report(path), expected)
            payload = json.loads(path.read_text())
            payload["verified_hops"] = 999
            path.write_bytes(canonical(payload))
            with self.assertRaisesRegex(ValueError, "differs"):
                verify_report(path)

    def test_cli_writes_private_report_with_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "matrix.json"
            cmd = [sys.executable, "-m", "workledger.multihop_matrix",
                   "--new-report", str(path)]
            run = subprocess.run(cmd, capture_output=True, text=True, check=True)
            parsed = json.loads(run.stdout)
            self.assertEqual(parsed["verified_hops"], 192)
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertEqual(json.loads(path.read_bytes()), parsed)
            rerun = subprocess.run(cmd, capture_output=True, text=True)
            self.assertNotEqual(rerun.returncode, 0)
            self.assertEqual(path.read_bytes(), canonical(parsed))


if __name__ == "__main__":
    unittest.main()
