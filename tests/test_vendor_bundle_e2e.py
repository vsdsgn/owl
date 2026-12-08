"""Full offline OWL bundle -> independent reader -> vendor JSON -> OWL chain.

All model responses are synthetic caller-supplied fixtures. No network calls.
"""
import tempfile
import unittest
from pathlib import Path

from interop.independent_consumer import consume
from workledger.assets import ASSET_PREFIX, pack_bundle
from workledger.portable import digest
from workledger.vendor_requests import append_supplied_response, build_request


class VendorBundleEndToEndTests(unittest.TestCase):
    def base(self):
        return {
            "schema": "owl-context-envelope-1",
            "goal": "Finish the synthetic cross-provider handoff",
            "source": "independent-test",
            "messages": [{"role": "user", "content": "Start synthetic review"}],
            "tool_events": [], "attachments": [],
        }

    def test_three_provider_handoff_through_independent_zip_reader(self):
        fixtures = [
            ("openai", "gpt-4.1-mini",
             {"choices": [{"finish_reason": "stop", "message": {
                 "role": "assistant", "content": "Step one complete"}}]}),
            ("anthropic", "claude-sonnet-4-5",
             {"stop_reason": "end_turn", "content": [
                 {"type": "text", "text": "Step two complete"}]}),
            ("gemini", "gemini-2.5-flash",
             {"candidates": [{"finishReason": "STOP", "content": {
                 "role": "model", "parts": [{"text": "Step three complete"}]}}]}),
        ]
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "start.owlpack"
            pack_bundle(self.base(), {}, archive)
            receipts = []
            for i, (provider, model, response) in enumerate(fixtures):
                received = consume(archive)
                self.assertFalse(received["tool_replay_permitted"])
                self.assertEqual(received["assets"], {})
                request = build_request(received["envelope"], provider, model)
                self.assertFalse(request["network_permitted"])
                self.assertFalse(request["tool_replay_permitted"])
                updated = append_supplied_response(received["envelope"], provider, response)
                receipts.append(updated["receipt"])
                archive = root / ("step-" + str(i + 1) + ".owlpack")
                pack_bundle(updated["envelope"], {}, archive)
            final = consume(archive)["envelope"]
            self.assertEqual(final["goal"], self.base()["goal"])
            self.assertEqual(final["source"], "independent-test")
            answers = [m["content"] for m in final["messages"] if m["role"] == "assistant"]
            self.assertEqual(answers, ["Step one complete", "Step two complete",
                                       "Step three complete"])
            self.assertEqual([r["provider"] for r in receipts],
                             ["openai", "anthropic", "gemini"])
            self.assertTrue(all(r["provenance"] == "supplied-response-unverified"
                                for r in receipts))

    def test_embedded_asset_must_not_be_silently_discarded(self):
        data = b"synthetic binary"
        sha = digest(data)
        record = self.base()
        record["attachments"] = [{"uri": ASSET_PREFIX + sha, "sha256": sha,
                                  "media_type": "application/octet-stream"}]
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "with-asset.owlpack"
            pack_bundle(record, {sha: data}, archive)
            received = consume(archive)
            self.assertEqual(received["assets"][sha], data)
            with self.assertRaisesRegex(ValueError, "explicit non-text adapters"):
                build_request(received["envelope"], "openai", "gpt-4.1-mini")


if __name__ == "__main__":
    unittest.main()
