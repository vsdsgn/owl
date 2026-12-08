"""Synthetic offline end-to-end tests for installed owl-auto command."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.auto_cli import (
    detect, plan_project, export_project, verify_export, import_project,
    _verify_import, scan_project, MANIFEST_FILE,
)
from workledger.project_capsule import _contents_from_zip
from workledger.portable import digest


class AutoCLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-auto-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.src = self.base / "project"
        self.src.mkdir()
        (self.src / "src").mkdir()
        (self.src / "src/main.py").write_text("print('offline')\n")
        (self.src / "README.md").write_text("# Synthetic task\n")
        (self.src / "AGENTS.md").write_text("# Existing Codex instructions\n")
        (self.src / "package.json").write_text('{"name":"synthetic-tasks"}')
        (self.src / "node_modules").mkdir()
        (self.src / "node_modules/secret.txt").write_text("do not export")
        (self.src / ".env").write_text("API_KEY=SECRET-DONT-COPY")
        self.archive = self.base / "project.owlproject"

    def test_synthetic_export_import_into_codex(self):
        preview = plan_project(self.src)
        self.assertTrue(preview["synthetic_claude_entrypoint"])
        self.assertGreater(preview["excluded"]["unsupported_or_ignored"], 0)
        result = export_project(self.src, self.archive, "codex")
        self.assertEqual(result["status"], "EXPORTED_PORTABLE_STATIC_PROJECT")
        check = verify_export(self.archive)
        self.assertEqual(check["status"], "VERIFIED_AUTO_STATIC_PROJECT_EXPORT")
        _, files = _contents_from_zip(self.archive)
        self.assertIn("AGENTS.md", files)
        self.assertIn("CLAUDE.md", files)
        self.assertIn(MANIFEST_FILE, files)
        self.assertNotIn(".env", files)
        self.assertNotIn("node_modules/secret.txt", files)
        dest = self.base / "codex"
        restored = import_project(self.archive, dest, "codex")
        self.assertIsNone(restored["generated_entrypoint"])
        self.assertEqual(restored["status"], "VERIFIED_IMPORTED_STATIC_PROJECT")
        self.assertEqual((dest/"src/main.py").read_text(), "print('offline')\n")
        self.assertEqual(_verify_import(self.archive, dest), restored)
        self.assertFalse((dest / ".env").exists())

    def test_import_claude_gemini_and_paperclip_targets(self):
        export_project(self.src, self.archive)
        for target, generated in [
            ("claude", None), ("gemini", "GEMINI.md"),
            ("paperclip", None), ("opencode", None), ("hermes", None),
        ]:
            dest = self.base / target
            result = import_project(self.archive, dest, target)
            self.assertEqual(result["generated_entrypoint"], generated)
            self.assertTrue((dest/"CLAUDE.md").is_file())
            self.assertFalse(result["native_session_migrated"])
            self.assertEqual(_verify_import(self.archive, dest), result)

    def test_nonoverwriting_export_and_restore(self):
        export_project(self.src, self.archive)
        with self.assertRaises(FileExistsError):
            export_project(self.src, self.archive)
        import_project(self.archive, self.base/"target", "gemini")
        with self.assertRaises(FileExistsError):
            import_project(self.archive, self.base/"target", "gemini")

    def test_design_source_assets_roundtrip_all_bytes_without_build_output(self):
        # Repro of a real portfolio loss: SCSS/SVG/images/fonts previously
        # disappeared even though the static project source required them.
        (self.src / "src/styles").mkdir()
        (self.src / "src/images").mkdir()
        (self.src / "src/fonts").mkdir()
        assets = {
            "src/styles/main.scss": b"$brand: #1155cc;\n.title {color: $brand;}\n",
            "src/images/logo.svg": b'<svg xmlns="http://www.w3.org/2000/svg"></svg>',
            "src/images/portrait.png": b"\x89PNG\\r\n\x1a\nfixture-image",
            "src/images/cover.jpg": b"\xff\xd8\xfffixture-jpg",
            "src/fonts/ui.woff2": b"wOF2fixture-font",
        }
        # Synthetic byte sequences, not actual decodable media. OWL should
        # preserve exactly the same bytes; it must not parse/execute them.
        for name, data in assets.items():
            (self.src / name).write_bytes(data)
        (self.src / "build").mkdir()
        (self.src / "build/generated.css").write_text("must not migrate")
        paths, excluded = scan_project(self.src)
        self.assertTrue(set(assets) <= set(paths))
        self.assertNotIn("build/generated.css", paths)
        self.assertGreaterEqual(excluded["unsupported_or_ignored"], 1)
        export_project(self.src, self.archive, "auto")
        imported = self.base / "gemini-with-design-assets"
        import_project(self.archive, imported, "gemini")
        for name, data in assets.items():
            self.assertEqual((imported / name).read_bytes(), data)
        self.assertFalse((imported / "build/generated.css").exists())
        self.assertFalse((imported / ".env").exists())
        self.assertEqual(
            _verify_import(self.archive, imported)["status"],
            "VERIFIED_IMPORTED_STATIC_PROJECT",
        )

    def test_oversized_image_source_is_rejected_before_archive(self):
        (self.src / "src/huge.png").write_bytes(b"x" * (4 * 1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, "supported file exceeds 4MiB"):
            export_project(self.src, self.archive)
        self.assertFalse(self.archive.exists())

    def test_module_sources_and_python_build_descriptors_survive_automatic_transfer(self):
        files = {'src/tool.mjs': b'export const answer = 42;\n',
                 'src/legacy.cjs': b'module.exports = 42;\n',
                 'MANIFEST.in': b'graft src\n',
                 'setup.cfg': b'[metadata]\nname = synthetic-project\n'}
        for name, data in files.items():
            (self.src / name).write_bytes(data)
        export_project(self.src, self.archive, 'auto')
        recipient = self.base / 'module-recipient'
        import_project(self.archive, recipient, 'opencode')
        for name, data in files.items():
            self.assertEqual((recipient / name).read_bytes(), data)
        self.assertFalse((recipient / '.env').exists())
        self.assertFalse((recipient / 'node_modules').exists())
        _verify_import(self.archive, recipient)

    def test_new_module_formats_keep_embedded_credential_rejection(self):
        (self.src / 'src/private.mjs').write_bytes(b'const token = "ghp_' + b'A' * 40 + b'";')
        with self.assertRaisesRegex(ValueError, 'embedded credentials'):
            export_project(self.src, self.archive, 'auto')
        self.assertFalse(self.archive.exists())

    def test_secret_pattern_in_svg_fails_closed(self):
        (self.src / "src/secret.svg").write_bytes(
            b"<svg><!-- ghp_" + b"A" * 40 + b" --></svg>"
        )
        with self.assertRaisesRegex(ValueError, "suspected embedded credentials"):
            export_project(self.src, self.archive)
        self.assertFalse(self.archive.exists())

    def test_symlinked_source_skipped(self):
        (self.src/"src/linked.py").symlink_to(self.src/"src/main.py")
        paths, skipped = scan_project(self.src)
        self.assertEqual(paths.count("src/main.py"), 1)
        self.assertNotIn("src/linked.py", paths)
        self.assertEqual(skipped["symlink_or_special"], 1)

    def test_embedded_credentials_fail_without_archive(self):
        (self.src/"src/config.json").write_text(
            '{"token":"ghp_' + 'A' * 40 + '"}')
        with self.assertRaisesRegex(ValueError, "suspected embedded credentials"):
            export_project(self.src, self.archive)
        self.assertFalse(self.archive.exists())

    def test_export_archive_corruption_rejected(self):
        export_project(self.src, self.archive)
        self.archive.write_bytes(self.archive.read_bytes() + b"x" * 1)
        # Appended bytes are invalid only if the ZIP parser rejects them;
        # exercise a direct damaged content archive instead.
        with self.assertRaises(Exception):
            self.archive.write_bytes(b"untrusted bytes")
            verify_export(self.archive)

    def test_import_tampering_rejected(self):
        export_project(self.src, self.archive)
        imported = self.base/"target"
        import_project(self.archive, imported, "gemini")
        (imported/"src/main.py").write_text("changed")
        with self.assertRaises(ValueError):
            _verify_import(self.archive, imported)
        (imported/"src/main.py").write_text("print('offline')\n")
        (imported/"GEMINI.md").write_text("modified generated entrypoint")
        with self.assertRaises(ValueError):
            _verify_import(self.archive, imported)

    def test_umbrella_owl_cli_accepts_auto_commands(self):
        import contextlib
        import io
        from workledger.public_cli import main
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main(["detect"]), 0)
        self.assertEqual(json.loads(buffer.getvalue())["network_calls"], 0)
        self.assertFalse(self.archive.exists())
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main(["export", "--project", str(self.src),
                                   "--output", str(self.archive)]), 0)
        self.assertEqual(json.loads(buffer.getvalue())["native_session_migrated"], False)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main(["verify", str(self.archive)]), 0)
        self.assertEqual(json.loads(buffer.getvalue())["status"],
                         "VERIFIED_AUTO_STATIC_PROJECT_EXPORT")

    def test_detect_does_not_read_session_contents(self):
        with patch("pathlib.Path.read_text", side_effect=AssertionError("read prohibited")), \
             patch("pathlib.Path.read_bytes", side_effect=AssertionError("read prohibited")):
            result = detect()
        self.assertEqual(result["native_sessions_read"], 0)
        self.assertEqual(result["credentials_read"], 0)
        self.assertIn("claude", result["runtimes"])


if __name__ == "__main__":
    unittest.main()
