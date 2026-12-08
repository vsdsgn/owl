"""CLI opt-in contract tests; no external HTTP."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class OpenRouterCliTests(unittest.TestCase):
    def public_delivery_manifest(self):
        path = Path(__file__).resolve().parents[1] / 'PUBLIC_SOURCE_MANIFEST.json'
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        self.assertEqual(data['schema'], 'owl-public-source-preview-1')
        self.assertIs(data['workflows_included'], False)
        return data

    def cli(self, *args, env=None):
        clean = os.environ.copy()
        clean.pop("OWL_OPENROUTER_TEST_KEY", None)
        if env:
            clean.update(env)
        return subprocess.run(
            [sys.executable, "-m", "workledger.openrouter_cli", *args],
            text=True, capture_output=True, check=False, env=clean,
        )

    def test_dry_run_returns_only_synthetic_metadata(self):
        result = self.cli("dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["state"], "DRY_RUN_NO_NETWORK")
        self.assertEqual(data["external_calls"], 0)
        self.assertNotIn("sk-or-", result.stdout.lower())

    def test_paid_workflow_has_only_explicit_dispatch_trigger(self):
        if self.public_delivery_manifest() is not None:
            root = Path(__file__).resolve().parents[1]
            self.assertEqual(list(root.glob('.github/workflows/*')), [])
            return
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/openrouter-one-shot.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("ONE_CAPPED_PAID_CALL", workflow)
        self.assertIn("NO_PAID_CALL", workflow)
        self.assertNotIn("\n  push:", workflow)
        self.assertNotIn("\n  pull_request:", workflow)
        self.assertNotIn("\n  schedule:", workflow)

    def test_verify_key_without_configured_secret_is_fail_closed(self):
        result = self.cli("verify-key")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("sk-or-", result.stderr)

    def test_manual_workflow_requires_key_readiness_even_for_paid(self):
        manifest = self.public_delivery_manifest()
        if manifest is not None:
            self.assertTrue(manifest['files'])
            self.assertTrue(all(not item['path'].startswith(('.github/workflows/', 'public/.github/workflows/'))
                                for item in manifest['files']))
            return
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/openrouter-one-shot.yml").read_text()
        self.assertIn("key-readiness:", workflow)
        self.assertIn("needs: key-readiness", workflow)
        self.assertIn("openrouter_cli verify-key", workflow)

    def test_execute_requires_explicit_flag_before_key_access(self):
        with tempfile.TemporaryDirectory() as td:
            root = str(Path(td) / "would-be-paid")
            result = self.cli("execute", "--output-dir", root)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(Path(root).exists())

    def test_execute_with_missing_key_cannot_start_paid_call(self):
        with tempfile.TemporaryDirectory() as td:
            root = str(Path(td) / "would-be-paid")
            result = self.cli(
                "execute", "--output-dir", root, "--confirm-paid-one-shot"
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(Path(root).exists())
            self.assertNotIn("sk-or-", result.stderr)


if __name__ == "__main__":
    unittest.main()
