"""Hermes staging CLI offline preview tests; no Hermes installation needed."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from workledger.hermes_cli import main, stage_root
from workledger.portable import pack


def synthetic():
    return {
        "schema": "owl-context-envelope-1",
        "goal": "Continue dummy layout work", "source": "local-test",
        "messages": [{"role": "user", "content": "Synthetic hello"}],
        "tool_events": [], "attachments": [],
    }


class HermesCliTests(unittest.TestCase):
    def test_preview_validates_archive_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "test.owlpack"
            pack(synthetic(), archive)
            isolated = Path(td) / "owl-hermes-staging"
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                main(["preview", str(archive), "--staging-root", str(isolated)])
            status = json.loads(buffer.getvalue())
            self.assertEqual(status["status"], "validated-preview")
            self.assertEqual(status["messages"], 1)
            self.assertFalse(status["writes_performed"])
            self.assertFalse(isolated.exists())

    def test_import_requires_explicit_confirmation(self):
        with tempfile.TemporaryDirectory() as td:
            archive = Path(td) / "test.owlpack"
            pack(synthetic(), archive)
            isolated = Path(td) / "owl-hermes-staging"
            with self.assertRaises(SystemExit):
                main(["import-staging", str(archive), "--staging-root", str(isolated)])
            self.assertFalse(isolated.exists())

    def test_forbid_non_staging_and_symlink_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with self.assertRaises(PermissionError):
                stage_root(str(root / "production"))
            target = root / "safe-target"
            target.mkdir()
            alias = root / "owl-hermes-staging"
            alias.symlink_to(target, target_is_directory=True)
            with self.assertRaises(PermissionError):
                stage_root(str(alias))


if __name__ == "__main__":
    unittest.main()
