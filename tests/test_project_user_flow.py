"""Review-first and fail-closed offline project handoff."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.portable import canonical
from workledger.project_user_flow import (
    plan_project, prepare_project, inspect_package, next_project, read_paths
)


class ProjectUserFlowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="owl-reviewed-flow-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "CLAUDE.md").write_text("# Source project\nDo not execute tools.")
        (self.source / "seed.json").write_text('{"requirements":["stable IDs","offline"]}')
        (self.source / "other.md").write_text("second selected file")
        (self.source / "unselected.md").write_text("do not transmit")
        self.files = ["CLAUDE.md", "seed.json", "other.md"]
        self.paths = self.root / "paths.txt"
        self.paths.write_text("\n".join(self.files) + "\n")
        self.goal = "Preserve source requirements."
        self.provider = "gemini"
        self.model = "gemini-2.5-flash"
        self.preview = plan_project(self.source, self.files, "seed.json", self.goal,
                                    self.provider, self.model)

    def _prepare(self, **kwargs):
        opts = dict(reviewed_preview=self.preview,
                    acknowledge_plaintext=True,
                    acknowledge_provider_disclosure=True)
        opts.update(kwargs)
        return prepare_project(self.source, self.files, "seed.json", self.goal,
                               self.provider, self.model, self.root / "ready", **opts)

    def test_preview_has_hashes_and_risk_but_no_file_contents(self):
        p = self.preview
        self.assertEqual(p["file_count"], 3)
        self.assertEqual(len(p["selected_file_sha256"]), 3)
        self.assertEqual(p["risk_preview"]["native_session_and_account"], "not migrated")
        self.assertNotIn("stable IDs", json.dumps(p))
        self.assertNotIn("do not transmit", json.dumps(p))
        self.assertFalse(p["network_permitted"])

    def test_consent_required_and_published_archive_verifies(self):
        with self.assertRaisesRegex(ValueError, "acknowledgements"):
            self._prepare(acknowledge_plaintext=False)
        self.assertFalse((self.root/"ready").exists())
        result = self._prepare()
        self.assertTrue(result["reviewed_all_selected_files_unchanged"])
        self.assertEqual(inspect_package(self.root/"ready")["kind"], "source-request")
        with self.assertRaises(FileExistsError):
            self._prepare()
        from workledger.project_source_bridge import _text_files
        _, files = _text_files(self.root/"ready/project.zip")
        self.assertNotIn("unselected.md", [f["path"] for f in files])

    def test_other_selected_file_changed_fails_and_does_not_publish(self):
        (self.source/"other.md").write_text("changed after preview")
        with self.assertRaisesRegex(ValueError, "re-preview"):
            self._prepare()
        self.assertFalse((self.root/"ready").exists())

    def test_source_file_changed_fails_and_does_not_publish(self):
        (self.source/"seed.json").write_text('{"requirements":["changed"]}')
        with self.assertRaisesRegex(ValueError, "re-preview"):
            self._prepare()
        self.assertFalse((self.root/"ready").exists())

    def test_model_goal_and_forged_risk_preview_rejected(self):
        with self.assertRaisesRegex(ValueError, "changed since preview"):
            prepare_project(self.source, self.files, "seed.json", self.goal,
                            self.provider, "other-model", self.root/"ready",
                            reviewed_preview=self.preview,
                            acknowledge_plaintext=True,
                            acknowledge_provider_disclosure=True)
        forged = dict(self.preview,
                      risk_preview=dict(self.preview["risk_preview"],
                                        native_session_and_account="fully migrated"))
        with self.assertRaisesRegex(ValueError, "disclosure"):
            self._prepare(reviewed_preview=forged)
        self.assertFalse((self.root/"ready").exists())

    def test_unreviewed_new_selected_file_rejected(self):
        (self.source/"additional.md").write_text("surprise")
        self.files.append("additional.md")
        with self.assertRaisesRegex(ValueError, "re-preview"):
            self._prepare()

    def test_next_response_requires_explicit_acknowledgement(self):
        self._prepare()
        reply = self.root/"reply.json"
        reply.write_bytes(canonical({"candidates": [{
            "finishReason": "STOP",
            "content": {"role": "model", "parts": [{"text": "Fixture model reply"}]},
        }]}))
        with self.assertRaisesRegex(ValueError, "acknowledgement"):
            next_project(self.root/"ready", reply, self.root/"next", "openai", "gpt-test")
        self.assertFalse((self.root/"next").exists())
        result = next_project(self.root/"ready", reply, self.root/"next",
                              "openai", "gpt-test",
                              acknowledge_unverified_response=True)
        self.assertEqual(result["completed_hops"], 1)
        self.assertFalse(result["model_response_origin_authenticated"])
        self.assertEqual(inspect_package(self.root/"next")["kind"], "continued-project")

    def test_cli_preview_prepare_verify(self):
        base = [sys.executable, "-m", "workledger.project_user_flow"]
        common = [str(self.source), "--paths-file", str(self.paths),
                  "--source-file", "seed.json", "--goal", self.goal,
                  "--provider", self.provider, "--model", self.model]
        preview = subprocess.run(base + ["preview"] + common, check=True,
                                 capture_output=True, text=True)
        self.assertEqual(json.loads(preview.stdout), self.preview)
        saved = self.root/"preview.json"
        saved.write_bytes(canonical(self.preview))
        ready = self.root/"ready"
        prep = subprocess.run(
            base + ["prepare", str(self.source), str(ready),
                    "--reviewed-preview", str(saved),
                    "--acknowledge-plaintext", "--acknowledge-provider-disclosure"]
            + common[1:], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(prep.stdout)["status"], "PROJECT_REQUEST_READY_OFFLINE")
        checked = subprocess.run(base + ["verify", str(ready)], check=True,
                                 capture_output=True, text=True)
        self.assertEqual(json.loads(checked.stdout)["status"], "PROJECT_PACKAGE_VERIFIED")

    def test_paths_file_rejects_symlinks(self):
        other = self.root/"paths-link"
        other.symlink_to(self.paths)
        with self.assertRaises(ValueError):
            read_paths(other)


if __name__ == "__main__":
    unittest.main()
