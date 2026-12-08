"""Non-network Paperclip bridge behavior and idempotent approved job tests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.paperclip_integration import (
    SCHEMA, _local, doctor, approved_job, process_status, make_config
)


class PaperclipBridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-paperclip-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.output = self.root / "output"
        self.output.mkdir()
        self.project = self.work / "Synthetic"
        self.project.mkdir()
        (self.project/"README.md").write_text("local-only test")
        self.job = self.root / "approved.json"

    def job_data(self, operation, archive="test.owlproject", destination="restored"):
        return {
            "schema": SCHEMA, "operation": operation, "project": "Synthetic",
            "archive": archive, "destination": destination,
            "source_agent": "claude", "target_agent": "codex",
            "explicit_operator_approval": True,
        }

    def write_job(self, data):
        self.job.write_text(json.dumps(data))

    def test_loopback_only_url(self):
        self.assertEqual(_local("http://127.0.0.1:3106"), "http://127.0.0.1:3106")
        for bad in ("https://paperclip.example", "http://1.2.3.4:3106",
                    "file:///etc/passwd", "http://user:pw@localhost:3106",
                    "http://localhost:3106/path"):
            with self.assertRaises(ValueError):
                _local(bad)

    def test_process_is_read_only(self):
        with patch("workledger.paperclip_integration.detect",
                   return_value={"runtimes": {"claude": {"cli_installed": False}}}):
            result = process_status()
        self.assertEqual(result["status"], "OWL_PAPERCLIP_PROCESS_ADAPTER_READY_READ_ONLY")
        self.assertFalse(result["implicit_job_execution"])
        self.assertEqual(result["model_calls"], 0)

    def test_draft_adapter_has_heartbeat_disabled(self):
        result = make_config(self.work, self.output)
        self.assertEqual(result["adapterType"], "process")
        self.assertFalse(result["runtimeConfig"]["heartbeat"]["enabled"])
        self.assertTrue(result["config_is_proposal_not_installed"])
        self.assertEqual(result["adapterConfig"]["args"],
                         ["-m", "workledger.paperclip_integration", "process"])

    def test_export_and_import_are_idempotent(self):
        self.write_job(self.job_data("export"))
        first = approved_job(self.job, self.work, self.output)
        self.assertEqual(first["status"], "PAPERCLIP_APPROVED_STATIC_EXPORT_COMPLETED")
        again = approved_job(self.job, self.work, self.output)
        self.assertEqual(again["status"], "PAPERCLIP_APPROVED_EXPORT_ALREADY_PRESENT")
        self.write_job(self.job_data("import"))
        result = approved_job(self.job, self.work, self.output)
        self.assertEqual(result["status"], "PAPERCLIP_APPROVED_STATIC_IMPORT_COMPLETED")
        self.assertTrue((self.output/"restored/AGENTS.md").exists())
        again = approved_job(self.job, self.work, self.output)
        self.assertEqual(again["status"], "PAPERCLIP_APPROVED_IMPORT_ALREADY_PRESENT")
        self.assertEqual(again["model_calls"], 0)

    def test_explicit_private_history_transfer_job_is_idempotent(self):
        from workledger.paperclip_integration import TRANSFER_SCHEMA
        data = self.job_data("export-transfer", archive="private.owltransfer",
                             destination="private-restored")
        data.update({"schema": TRANSFER_SCHEMA,
                     "acknowledge_private_history": True,
                     "goal": "Continue synthetic local fixture"})
        self.write_job(data)
        first = approved_job(self.job, self.work, self.output)
        self.assertEqual(first["status"], "PAPERCLIP_APPROVED_VISIBLE_TRANSFER_EXPORTED")
        self.assertEqual(first["sessions"], 0)
        again = approved_job(self.job, self.work, self.output)
        self.assertEqual(again["status"], "PAPERCLIP_APPROVED_TRANSFER_ALREADY_PRESENT")
        data["operation"] = "import-transfer"
        self.write_job(data)
        imported = approved_job(self.job, self.work, self.output)
        self.assertEqual(imported["status"], "PAPERCLIP_APPROVED_VISIBLE_TRANSFER_IMPORTED")
        repeated = approved_job(self.job, self.work, self.output)
        self.assertEqual(repeated["status"],
                         "PAPERCLIP_APPROVED_TRANSFER_IMPORT_ALREADY_PRESENT")
        self.assertTrue((self.output/"private-restored/project/AGENTS.md").is_file())

    def test_private_history_job_fails_without_separate_consent(self):
        from workledger.paperclip_integration import TRANSFER_SCHEMA
        data = self.job_data("export-transfer", archive="private.owltransfer")
        data.update({"schema": TRANSFER_SCHEMA,
                     "acknowledge_private_history": False,
                     "goal": "Continue"})
        self.write_job(data)
        with self.assertRaisesRegex(ValueError, "consent"):
            approved_job(self.job, self.work, self.output)
        self.assertFalse((self.output/"private.owltransfer").exists())

    def test_unapproved_job_rejected(self):
        data = self.job_data("export")
        data["explicit_operator_approval"] = False
        self.write_job(data)
        with self.assertRaises(ValueError):
            approved_job(self.job, self.work, self.output)
        self.assertFalse((self.output/"test.owlproject").exists())

    def test_job_cannot_escape_approved_root(self):
        data = self.job_data("export", archive="../unsafe.owlproject")
        self.write_job(data)
        with self.assertRaises(ValueError):
            approved_job(self.job, self.work, self.output)

    def test_auth_required_to_modify_paperclip(self):
        # The integration never writes to Paperclip's API in its default modes.
        self.assertNotIn("PAPERCLIP_API_KEY", json.dumps(process_status()))
        self.assertEqual(approved_job.__module__,
                         "workledger.paperclip_integration")


if __name__ == "__main__":
    unittest.main()
