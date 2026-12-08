"""Tests for the guarded Hermes third REAL model call (transport is mocked)."""
import json
import unittest
import urllib.request
import tempfile
from pathlib import Path

from interop.hermes_live_real_provider_e2e import (
    ForwardOnce, GuardedServer, MODEL, NEXT_GOAL, guarded_body,
    write_private, verify_native_result, RESULT_SCHEMA,
)
from workledger.openrouter_probe import INFERENCE_ENDPOINT
from workledger.openrouter_two_model_chain import run as first_two_turns
from workledger.assets import pack_bundle, unpack_bundle
from workledger.portable import digest


def fixture(first="SYNTHETIC_FIRST_RESULT", second="SYNTHETIC_SECOND_RESULT"):
    messages = [
        {"role": "user", "content": "Synthetic task list"},
        {"role": "assistant", "content": "Initial synthetic idea"},
        {"role": "user", "content": "Synthetic review request"},
        {"role": "assistant", "content": first},
        {"role": "user", "content": "Synthetic security review"},
        {"role": "assistant", "content": second},
        {"role": "user", "content": NEXT_GOAL},
    ]
    return {"model": MODEL, "messages": messages,
            "tools": [], "stream": False}


def model_response():
    return {
        "id": "synthetic-provider-reply",
        "model": MODEL,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant",
                                 "content": "Test invalid task title input."}}],
        "usage": {"cost": 0.0009, "prompt_tokens": 120,
                  "completion_tokens": 10},
    }


class HermesThirdLiveGuardTests(unittest.TestCase):
    def test_constructs_bounded_tool_free_request_from_real_hermes_shape(self):
        body = guarded_body(fixture(), "SYNTHETIC_FIRST_RESULT",
                            "SYNTHETIC_SECOND_RESULT")
        self.assertEqual(body["model"], MODEL)
        self.assertEqual(body["max_tokens"], 200)
        self.assertEqual(body["tool_choice"], "none")
        self.assertFalse(body["stream"])
        self.assertNotIn("tools", body)
        self.assertIn("SYNTHETIC_FIRST_RESULT",
                      json.dumps(body["messages"]))
        self.assertIn("SYNTHETIC_SECOND_RESULT",
                      json.dumps(body["messages"]))
        self.assertIn(NEXT_GOAL, json.dumps(body["messages"]))

    def test_rejects_tool_grants_and_missing_prior_models(self):
        for altered in (
            dict(fixture(), tools=[{"type": "function", "function": {}}]),
            dict(fixture(), tool_choice="auto"),
            dict(fixture(), messages=fixture()["messages"][:-2] +
                 [fixture()["messages"][-1]]),
            dict(fixture(), messages=fixture()["messages"][:-1]),
            dict(fixture(), messages=fixture()["messages"] + [
                {"role": "tool", "content": "Tool output"},
            ]),
        ):
            with self.subTest(altered=altered):
                with self.assertRaises(ValueError):
                    guarded_body(altered, "SYNTHETIC_FIRST_RESULT",
                                 "SYNTHETIC_SECOND_RESULT")

    def test_one_post_even_if_hermes_retries(self):
        calls = []
        def transport(method, url, key, body):
            calls.append((method, url))
            self.assertEqual(url, INFERENCE_ENDPOINT)
            self.assertEqual(key, "sk-or-synthetic-token")
            return model_response()
        forward = ForwardOnce("sk-or-synthetic-token",
                              "SYNTHETIC_FIRST_RESULT",
                              "SYNTHETIC_SECOND_RESULT",
                              transport)
        first = forward.invoke(json.dumps(fixture()).encode())
        self.assertEqual(first["choices"][0]["message"]["content"],
                         "Test invalid task title input.")
        with self.assertRaisesRegex(ValueError, "second provider POST"):
            forward.invoke(json.dumps(fixture()).encode())
        self.assertEqual(calls, [("POST", INFERENCE_ENDPOINT)])
        self.assertEqual(forward.calls, 1)
        self.assertLess(forward.reported_cost, .25)
        self.assertEqual(len(forward.response_sha256), 64)

    def test_failed_or_uncertain_post_never_retries(self):
        calls = []
        def transport(*_args):
            calls.append(1)
            raise TimeoutError("ambiguous provider failure")
        forward = ForwardOnce("sk-or-synthetic-token",
                              "SYNTHETIC_FIRST_RESULT",
                              "SYNTHETIC_SECOND_RESULT", transport)
        with self.assertRaises(TimeoutError):
            forward.invoke(json.dumps(fixture()).encode())
        with self.assertRaisesRegex(ValueError, "second provider POST"):
            forward.invoke(json.dumps(fixture()).encode())
        self.assertEqual(calls, [1])

    def test_staged_evidence_independent_verifier(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            from tests.test_openrouter_two_model_chain import TwoModelLiveChainTests
            calls, transport = TwoModelLiveChainTests().transport()
            prior = root / "two-models"
            first_two_turns("sk-or-test", prior, transport)
            previous_file = prior / "second" / "returned.owlpack"
            source, _, _ = unpack_bundle(previous_file)
            first, second = (source["messages"][3]["content"],
                             source["messages"][5]["content"])
            output = root / "third"
            output.mkdir(mode=0o700)
            def fake_provider(method, url, key, body):
                return model_response()
            guard = ForwardOnce(
                "sk-or-synthetic", first, second, fake_provider,
                evidence_root=output, provider_is_mock=True)
            simulated = guard.invoke(json.dumps(fixture(first, second)).encode())
            answer = simulated["choices"][0]["message"]["content"]
            returned = dict(source, messages=source["messages"] + [
                {"role": "user", "content": NEXT_GOAL},
                {"role": "assistant", "content": answer},
            ])
            write_private(output / "source.owlpack", previous_file.read_bytes())
            new_archive = output / "returned.owlpack"
            pack_bundle(returned, {}, new_archive)
            receipt = {
                "schema": RESULT_SCHEMA,
                "status": "MOCK_ONLY_NATIVE_HERMES_MODEL_TURN",
                "source_messages": 6,
                "result_messages": 8,
                "source_real_model_calls": 2,
                "new_real_model_calls": 0,
                "new_mock_model_calls": 1,
                "provider_is_mock": True,
                "model": MODEL,
                "provider_request_sha256": guard.request_sha256,
                "provider_response_sha256": guard.response_sha256,
                "answer_sha256": guard.answer_sha256,
                "provider_reported_cost_usd": guard.reported_cost,
                "key_period_cap_usd": 50.0,
                "key_period_remaining_usd": 49.0,
                "key_period_resets": True,
                "prompt_tokens": guard.tokens_in,
                "completion_tokens": guard.tokens_out,
                "native_hermes_agent_run": True,
                "independent_owl_verification": True,
                "same_context_preserved": True,
                "native_tools_executed": 0,
                "production_asya_touched": False,
                "private_session_transferred": False,
                "provider_authenticity_verified": False,
            }
            write_private(output / "receipt.json", receipt)
            files = {
                name: digest((output/name).read_bytes())
                for name in ("source.owlpack", "returned.owlpack",
                             "attempt.json", "receipt.json")
            }
            write_private(output / "READY.json", {
                "schema": RESULT_SCHEMA,
                "files": files,
                "provider_receipt_unsigned": True,
                "native_tools_executed": 0,
            })
            with self.assertRaises(ValueError):
                verify_native_result(output, prior)
            result = verify_native_result(output, prior, allow_mock=True)
            self.assertEqual(
                result["status"],
                "VERIFIED_HERMES_MOCK_ONLY_EVIDENCE_OFFLINE")
            self.assertEqual(result["messages"], 8)
            self.assertFalse(result["provider_authenticity_verified"])
            receipt_path = output / "receipt.json"
            changed = json.loads(receipt_path.read_text())
            changed["new_real_model_calls"] = 2
            receipt_path.write_text(json.dumps(changed))
            with self.assertRaises(ValueError):
                verify_native_result(output, prior, allow_mock=True)

    def test_streaming_hermes_request_receives_finite_sse(self):
        calls = []
        def transport(method, url, key, body):
            calls.append(method)
            return model_response()
        forward = ForwardOnce("sk-or-synthetic-token",
                              "SYNTHETIC_FIRST_RESULT",
                              "SYNTHETIC_SECOND_RESULT", transport)
        payload = dict(fixture(), stream=True)
        with GuardedServer(forward) as guard:
            req = urllib.request.Request(
                guard.base_url + "/chat/completions",
                data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer sk-local-guarded-proxy"},
                method="POST")
            with urllib.request.urlopen(req, timeout=5) as response:
                raw = response.read()
                self.assertEqual(response.headers.get("Content-Type"),
                                 "text/event-stream")
        lines = [part for part in raw.decode().splitlines()
                 if part.startswith("data: ")]
        self.assertGreaterEqual(len(lines), 4)
        self.assertEqual(lines[-1], "data: [DONE]")
        chunks = [json.loads(part[6:]) for part in lines[:-1]]
        self.assertEqual(chunks[0]["choices"][0]["delta"]["role"], "assistant")
        self.assertEqual(chunks[-1]["choices"][0]["finish_reason"], "stop")
        self.assertEqual(chunks[-1]["usage"]["prompt_tokens"], 120)
        self.assertEqual(calls, ["POST"])
        self.assertEqual(forward.calls, 1)

    def test_loopback_gateway_calls_injected_provider_once(self):
        calls = []
        def transport(method, url, key, body):
            calls.append(method)
            return model_response()
        forward = ForwardOnce("sk-or-synthetic-token",
                              "SYNTHETIC_FIRST_RESULT",
                              "SYNTHETIC_SECOND_RESULT", transport)
        with GuardedServer(forward) as guard:
            req = urllib.request.Request(
                guard.base_url + "/chat/completions",
                data=json.dumps(fixture()).encode(),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer sk-local-guarded-proxy"},
                method="POST")
            with urllib.request.urlopen(req, timeout=5) as response:
                reply = json.load(response)
        self.assertEqual(reply["model"], MODEL)
        self.assertEqual(calls, ["POST"])
        self.assertEqual(forward.calls, 1)


if __name__ == "__main__":
    unittest.main()
