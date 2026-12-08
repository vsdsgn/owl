import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import ASSET_PREFIX
from workledger.portable import digest

class AssetsCliTests(unittest.TestCase):
    def test_cross_process_pack_inspect_restore(self):
        content = b"synthetic binary fixture; no network or personal content"
        sha = digest(content)
        envelope = {"schema": "owl-context-envelope-1", "goal": "portable assets",
                    "source": "tests", "messages": [], "tool_events": [],
                    "attachments": [{"uri": ASSET_PREFIX + sha, "sha256": sha, "media_type": "application/octet-stream"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "in"
            source.mkdir()
            (source / sha).write_bytes(content)
            envelope_file = root / "context.json"
            envelope_file.write_text(json.dumps(envelope))
            packed = root / "binary.owlpack"
            restored = root / "restored"
            commands = [
                [sys.executable, "-m", "workledger.assets_cli", "pack", str(envelope_file), str(source), str(packed)],
                [sys.executable, "-m", "workledger.assets_cli", "inspect", str(packed)],
                [sys.executable, "-m", "workledger.assets_cli", "restore", str(packed), str(restored)],
            ]
            for command in commands:
                result = subprocess.run(command, capture_output=True, text=True, check=True)
                self.assertIn("assets", json.loads(result.stdout))
            self.assertEqual((restored / sha).read_bytes(), content)
            self.assertEqual(json.loads((restored / "envelope.json").read_text()), envelope)
            self.assertEqual(os.stat(restored / sha).st_mode & 0o077, 0)
            result = subprocess.run(commands[2], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)  # no overwrite

    def test_missing_asset_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sha = digest(b"absent")
            envelope = {"schema": "owl-context-envelope-1", "goal": "validate", "source": "tests",
                        "messages": [], "tool_events": [], "attachments": [
                            {"uri": ASSET_PREFIX + sha, "sha256": sha, "media_type": "application/octet-stream"}
                        ]}
            context_file = root / "context.json"
            context_file.write_text(json.dumps(envelope))
            result = subprocess.run(
                [sys.executable, "-m", "workledger.assets_cli", "pack",
                 str(context_file), str(root), str(root / "bad.owlpack")],
                capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / "bad.owlpack").exists())

if __name__ == "__main__":
    unittest.main()
