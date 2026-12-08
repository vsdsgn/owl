"""Offline vendor wire-format conformance; all responses are synthetic."""
import copy
import unittest

from workledger.vendor_requests import (
    GOAL_PREFIX, append_supplied_response, build_request, parse_supplied_response,
)

def envelope(messages=None, *, events=None, attachments=None):
    return {
        "schema": "owl-context-envelope-1", "goal": "Complete a synthetic review",
        "source": "owl-test",
        "messages": messages if messages is not None else [
            {"role": "system", "content": "Be precise"},
            {"role": "user", "content": "Review synthetic input"},
            {"role": "assistant", "content": "Initial review complete"},
        ],
        "tool_events": events or [], "attachments": attachments or [],
    }


OPENAI_RESPONSE = {
    "choices": [{"finish_reason": "stop",
                 "message": {"role": "assistant", "content": "OpenAI synthetic result"}}],
    "usage": {"prompt_tokens": 9, "completion_tokens": 4},
}
ANTHROPIC_RESPONSE = {
    "content": [{"type": "text", "text": "Anthropic synthetic result"}],
    "stop_reason": "end_turn",
    "usage": {"input_tokens": 11, "output_tokens": 5},
}
GEMINI_RESPONSE = {
    "candidates": [{"finishReason": "STOP", "content": {
        "role": "model", "parts": [{"text": "Gemini synthetic result"}]}}],
    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 4},
}


class VendorRequestTests(unittest.TestCase):
    def test_openai_chat_completion_shape(self):
        request = build_request(envelope(), "openai", "gpt-4.1-mini", max_output_tokens=64)
        self.assertEqual(request["endpoint"], "/v1/chat/completions")
        self.assertEqual(request["body"]["max_completion_tokens"], 64)
        self.assertEqual(request["body"]["messages"][0]["role"], "system")
        self.assertEqual(request["body"]["messages"][-1]["content"],
                         GOAL_PREFIX + "Complete a synthetic review")
        self.assertFalse(request["network_permitted"])
        self.assertFalse(request["tool_replay_permitted"])

    def test_anthropic_messages_shape(self):
        request = build_request(envelope(), "anthropic", "claude-sonnet-4-5")
        self.assertEqual(request["endpoint"], "/v1/messages")
        self.assertEqual(request["body"]["system"], "Be precise")
        self.assertEqual([m["role"] for m in request["body"]["messages"]],
                         ["user", "assistant", "user"])
        self.assertEqual(request["body"]["max_tokens"], 256)

    def test_gemini_generate_content_shape(self):
        request = build_request(envelope(), "gemini", "gemini-2.5-flash")
        self.assertEqual(request["endpoint"], "/v1beta/models/gemini-2.5-flash:generateContent")
        self.assertEqual(request["body"]["systemInstruction"]["parts"][0]["text"], "Be precise")
        self.assertEqual([c["role"] for c in request["body"]["contents"]],
                         ["user", "model", "user"])

    def test_openrouter_uses_max_tokens(self):
        request = build_request(envelope(), "openrouter", "deepseek/deepseek-v3.2")
        self.assertEqual(request["body"]["max_tokens"], 256)
        self.assertNotIn("max_completion_tokens", request["body"])

    def test_developer_role_is_not_silently_demoted(self):
        source = envelope([{"role": "developer", "content": "Do not leak data"},
                           {"role": "user", "content": "Continue"}])
        self.assertEqual(build_request(source, "openai", "gpt-4.1-mini")["body"]["messages"][0]["role"],
                         "developer")
        for provider, model in [("anthropic", "claude-sonnet-4-5"),
                                ("gemini", "gemini-2.5-flash")]:
            with self.subTest(provider=provider), self.assertRaisesRegex(ValueError, "developer"):
                build_request(source, provider, model)

    def test_unsupported_evidence_fails_closed(self):
        original = envelope()
        cases = []
        with_event = copy.deepcopy(original)
        with_event["tool_events"] = [{"call_id": "1", "tool_name": "shell",
                                      "status": "completed", "payload": {"stdout": "secret"}}]
        cases.append(with_event)
        with_attachment = copy.deepcopy(original)
        with_attachment["attachments"] = [{
            "uri": "owl-asset:sha256:" + "a" * 64,
            "sha256": "a" * 64, "media_type": "text/plain"}]
        cases.append(with_attachment)
        with_extensions = copy.deepcopy(original)
        with_extensions["messages"][1]["extensions"] = {"opaque": {"data": 123}}
        cases.append(with_extensions)
        cases.append(envelope([{"role": "tool", "content": "opaque"}]))
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                build_request(case, "openai", "gpt-4.1-mini")

    def test_rejects_unsafe_turn_structure(self):
        cases = [
            envelope([{"role": "user", "content": "a"},
                      {"role": "system", "content": "late"}]),
            envelope([{"role": "system", "content": "a"},
                      {"role": "system", "content": "b"},
                      {"role": "user", "content": "hi"}]),
            envelope([{"role": "user", "content": "a"},
                      {"role": "user", "content": "b"}]),
            envelope([{"role": "assistant", "content": "a"}]),
            envelope([{"role": "user", "content": "  "}]),
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                build_request(case, "anthropic", "claude-sonnet-4-5")

    def test_model_and_budget_validation(self):
        for bad in ("", "https://example.com/model", "model?token=secret", "../escape"):
            with self.subTest(model=bad), self.assertRaises(ValueError):
                build_request(envelope(), "openai", bad)
        for bad in (True, 0, 2049, 1.5):
            with self.subTest(limit=bad), self.assertRaises(ValueError):
                build_request(envelope(), "gemini", "gemini-2.5-flash", max_output_tokens=bad)

    def test_parse_three_synthetic_responses(self):
        for provider, response in [
            ("openai", OPENAI_RESPONSE),
            ("openrouter", OPENAI_RESPONSE),
            ("anthropic", ANTHROPIC_RESPONSE),
            ("gemini", GEMINI_RESPONSE),
        ]:
            with self.subTest(provider=provider):
                parsed = parse_supplied_response(provider, response)
                self.assertEqual(parsed["provenance"], "supplied-response-unverified")
                self.assertTrue(parsed["text"].endswith("synthetic result"))
                self.assertIsInstance(parsed["usage_reported_unverified"], dict)

    def test_cross_provider_continuation_without_network(self):
        original = envelope()
        step1 = append_supplied_response(original, "openai", OPENAI_RESPONSE)
        self.assertEqual(original["messages"][-1]["content"], "Initial review complete")
        self.assertEqual(step1["envelope"]["messages"][-2]["role"], "user")
        self.assertEqual(step1["envelope"]["messages"][-1]["role"], "assistant")
        request2 = build_request(step1["envelope"], "anthropic", "claude-sonnet-4-5")
        self.assertEqual(request2["body"]["messages"][-2]["content"], "OpenAI synthetic result")
        step2 = append_supplied_response(step1["envelope"], "anthropic", ANTHROPIC_RESPONSE)
        request3 = build_request(step2["envelope"], "gemini", "gemini-2.5-flash")
        self.assertEqual(request3["body"]["contents"][-2]["parts"][0]["text"],
                         "Anthropic synthetic result")
        self.assertEqual(step2["receipt"]["provenance"], "supplied-response-unverified")

    def test_rejects_tool_use_and_partial_responses(self):
        invalid = [
            ("openai", {"choices": [{"finish_reason": "tool_calls",
                                    "message": {"role": "assistant", "content": "",
                                                "tool_calls": [{"id": "t1"}]}}]}),
            ("openai", {"choices": [{"finish_reason": "length",
                                    "message": {"role": "assistant", "content": "cut"}}]}),
            ("anthropic", {"stop_reason": "tool_use",
                           "content": [{"type": "tool_use", "id": "1", "name": "shell"}]}),
            ("gemini", {"candidates": [{"finishReason": "MAX_TOKENS",
                                      "content": {"role": "model", "parts": [{"text": "cut"}]}}]}),
            ("gemini", {"candidates": [{"finishReason": "STOP",
                                      "content": {"role": "model", "parts": [
                                          {"functionCall": {"name": "shell"}}]}}]}),
        ]
        for provider, response in invalid:
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                parse_supplied_response(provider, response)

    def test_receipt_hash_changes_on_response_change(self):
        first = parse_supplied_response("openai", OPENAI_RESPONSE)
        changed = copy.deepcopy(OPENAI_RESPONSE)
        changed["usage"]["completion_tokens"] = 7
        second = parse_supplied_response("openai", changed)
        self.assertNotEqual(first["response_sha256"], second["response_sha256"])
        self.assertEqual(first["text"], second["text"])


    def test_rejects_hidden_structured_response_fields(self):
        cases = [
            ("openai", {"choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": "plain", "reasoning_content": "hidden"
            }}]}),
            ("openai", {"choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": "plain", "annotations": [{"url": "https://example.invalid"}]
            }}]}),
            ("anthropic", {"stop_reason": "end_turn", "content": [{
                "type": "text", "text": "plain", "citations": [{"source": "opaque"}]
            }]}),
            ("gemini", {"candidates": [{"finishReason": "STOP", "content": {
                "role": "model", "parts": [{"text": "plain", "functionCall": {"name": "tool"}}]
            }}]}),
        ]
        for provider, response in cases:
            with self.subTest(provider=provider), self.assertRaises(ValueError):
                parse_supplied_response(provider, response)


class OpenRouterMetadataRegressionTests(unittest.TestCase):
    def test_empty_reasoning_metadata_is_accepted(self):
        response = copy.deepcopy(OPENAI_RESPONSE)
        response["choices"][0]["message"].update({
            "reasoning": None, "reasoning_details": [], "audio": None,
        })
        parsed = parse_supplied_response("openrouter", response)
        self.assertEqual(parsed["text"], "OpenAI synthetic result")

    def test_substantive_nontext_metadata_is_rejected(self):
        for key, value in (
            ("reasoning", "private reasoning"),
            ("reasoning_details", [{"type": "reasoning.text", "text": "hidden"}]),
            ("audio", {"id": "opaque-audio"}),
        ):
            with self.subTest(key=key):
                response = copy.deepcopy(OPENAI_RESPONSE)
                response["choices"][0]["message"][key] = value
                with self.assertRaises(ValueError):
                    parse_supplied_response("openrouter", response)


if __name__ == "__main__":
    unittest.main()
