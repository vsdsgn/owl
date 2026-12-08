"""Offline project source -> model response -> next provider with evidence."""
import json
import tempfile
import unittest
from pathlib import Path

from workledger.portable import canonical
from workledger.project_flow import advance_flow, verify_flow
from workledger.project_source_bridge import prepare_route


def response(provider, content):
    if provider in ("openai", "openrouter"):
        return {"choices": [{"finish_reason": "stop", "message": {
            "role": "assistant", "content": content}}]}
    if provider == "anthropic":
        return {"content": [{"type": "text", "text": content}],
                "stop_reason": "end_turn"}
    return {"candidates": [{"finishReason": "STOP", "content": {
        "role": "model", "parts": [{"text": content}]}}]}


class ProjectFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-flow-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        source = self.root / "source"
        source.mkdir()
        (source / "CLAUDE.md").write_text("# Harmless offline fixture\n")
        (source / "seed.json").write_text(
            '{"project":"Pocket Tasks","requirements":["stable ids","offline"]}')
        self.initial = self.root / "initial"
        prepare_route(source, ["CLAUDE.md", "seed.json"], "seed.json",
                      "Continue this exact synthetic project", "gemini",
                      "gemini-test", self.initial)

    def _response(self, provider, text, idx):
        p = self.root / ("response-%s-%s.json" % (provider, idx))
        p.write_bytes(canonical(response(provider, text)))
        return p

    def test_three_successive_hops_preserve_original_selected_source(self):
        previous = self.initial
        providers = ("gemini", "openai", "anthropic")
        next_providers = ("openai", "anthropic", "openrouter")
        for i, (provider, next_provider) in enumerate(zip(providers, next_providers), 1):
            output = self.root / ("hop-%d" % i)
            result = advance_flow(previous,
                                  self._response(provider, "Fixture turn %d" % i, i),
                                  output, next_provider,
                                  "fixture/model" if next_provider == "openrouter"
                                  else "fixture-model")
            self.assertEqual(result["status"], "VERIFIED_OFFLINE_PROJECT_FLOW")
            self.assertEqual(result["completed_hops"], i)
            self.assertEqual(result["next_provider"], next_provider)
            self.assertEqual(result["model_calls_by_owl"], 0)
            self.assertFalse(result["native_agent_resumed"])
            self.assertEqual(verify_flow(output), result)
            previous = output

        with self.assertRaisesRegex(ValueError, "max project flow hops"):
            advance_flow(previous,
                         self._response("openrouter", "Fourth fixture", 4),
                         self.root / "fourth", "gemini", "gemini-test")
        self.assertFalse((self.root / "fourth").exists())

    def test_corrupt_previous_capsule_fails_closed(self):
        corrupted = self.initial / "project.zip"
        corrupted.write_bytes(corrupted.read_bytes() + b"tamper")
        with self.assertRaises(ValueError):
            advance_flow(self.initial,
                         self._response("gemini", "Fixture reply", 1),
                         self.root / "blocked", "openai", "gpt-test")
        self.assertFalse((self.root / "blocked").exists())

    def test_corrupt_chain_receipt_rejected(self):
        dest = self.root / "first"
        advance_flow(self.initial, self._response("gemini", "Fixture", 1),
                     dest, "openai", "gpt-test")
        with (dest / "receipt.json").open("r+") as f:
            entry = json.load(f)
            entry["completed_hops"] = 3
            f.seek(0)
            json.dump(entry, f)
            f.truncate()
        with self.assertRaises(ValueError):
            verify_flow(dest)

    def test_no_overwrite(self):
        reply = self._response("gemini", "Fixture", 1)
        first = self.root / "first"
        advance_flow(self.initial, reply, first, "openai", "gpt-test")
        with self.assertRaises(FileExistsError):
            advance_flow(self.initial, reply, first, "openai", "gpt-test")
        self.assertEqual(verify_flow(first)["completed_hops"], 1)


if __name__ == "__main__":
    unittest.main()
