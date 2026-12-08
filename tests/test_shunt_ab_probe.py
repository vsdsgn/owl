"""Offline regression tests for the Shunt benchmark (never call providers)."""
import importlib.util
import os
from pathlib import Path
from unittest import TestCase, mock

PATH = Path(__file__).resolve().parents[1] / "experiments" / "shunt" / "ab_probe.py"
SPEC = importlib.util.spec_from_file_location("shunt_ab", PATH)
shunt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(shunt)


class ShuntBenchmarkTests(TestCase):
    def test_fixture_ground_truth(self):
        source = shunt.fixture()
        self.assertGreater(len(source.splitlines()), 350)
        for statement in ("now - saved_at >= 300", "self.entries.pop(key, None)", "self.entries.pop(self.cache_key(user, region), None)", "str(user) + ':' + str(region)"):
            self.assertIn(statement, source)

    def test_model_budget_estimate(self):
        prompt = shunt.QUESTION + "\n" + shunt.fixture()
        expensive = shunt.worst_cost(shunt.BASELINE, shunt.request_body(shunt.BASELINE, prompt))
        cheap = shunt.worst_cost(shunt.CHEAP, shunt.request_body(shunt.CHEAP, prompt))
        self.assertGreater(expensive, cheap)
        self.assertLess(expensive + cheap + 0.1, shunt.MAX_RUN_ESTIMATE)

    def test_missing_key_disables_network(self):
        with mock.patch.dict(os.environ, {"OWL_OPENROUTER_TEST_KEY": ""}):
            with mock.patch.object(shunt, "api") as client:
                with self.assertRaises(SystemExit):
                    shunt.main()
                client.assert_not_called()

    def test_small_balance_fails_before_paid_post(self):
        with mock.patch.dict(os.environ, {"OWL_OPENROUTER_TEST_KEY": "sk-or-valid-looking-synthetic-test"}):
            with mock.patch.object(shunt, "api", return_value={"data": {"limit": 50, "limit_remaining": 0.1}}) as client:
                with self.assertRaises(SystemExit):
                    shunt.main()
                self.assertEqual(client.call_count, 1)
                self.assertEqual(client.call_args.args[0], "GET")

    def test_no_automatic_retry(self):
        with mock.patch.object(shunt, "api", side_effect=RuntimeError("network issue")) as client:
            with self.assertRaises(RuntimeError):
                shunt.one_call(shunt.CHEAP, "sample", "fake", "cheap")
            self.assertEqual(client.call_count, 1)

    def test_provider_content_shapes(self):
        self.assertEqual(shunt.as_text({"content": "ok"}), "ok")
        self.assertEqual(shunt.as_text({"content": [{"type": "text", "text": "good"}, {"type": "tool", "id": "x"}]}), "good")
        self.assertEqual(shunt.as_text({"content": None}), "")

    def test_quality_proxy_checks_source_citations(self):
        response = {
            "model": shunt.BASELINE,
            "choices": [{"message": {"content": (
                "Cache expires at 300 seconds (L17-L18); invalidation "
                "pops entries (L23); the key joins user and region (L5-L6)."
            )}}],
            "usage": {"cost": 0.001, "prompt_tokens": 200, "completion_tokens": 40},
        }
        with mock.patch.object(shunt, "api", return_value=response):
            run = shunt.one_call(shunt.BASELINE, "synthetic question", "fake", "baseline")
        self.assertTrue(run["quality_proxy_pass"])
        self.assertTrue(run["checks"]["cites_source_lines"])

    def test_quality_proxy_flags_missing_line_citations(self):
        response = {
            "model": shunt.BASELINE,
            "choices": [{"message": {"content": (
                "The TTL expires after 300 seconds; invalidate removes "
                "entries and the key joins user with region."
            )}}],
            "usage": {"cost": 0.001, "prompt_tokens": 200, "completion_tokens": 40},
        }
        with mock.patch.object(shunt, "api", return_value=response):
            run = shunt.one_call(shunt.BASELINE, "synthetic question", "fake", "baseline")
        self.assertFalse(run["quality_proxy_pass"])
        self.assertFalse(run["checks"]["cites_source_lines"])

    def test_reject_other_provider_paths(self):
        with self.assertRaises(RuntimeError):
            shunt.api("POST", "/api/v1/keys", "fake")
