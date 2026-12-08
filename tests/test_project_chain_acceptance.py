"""Synthetic verifier-regression cases; private live pilot remains VPS-only."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.assets import pack_bundle
from workledger.openrouter_two_model_chain import MODELS
from workledger.portable import digest
from workledger.project_chain_acceptance import verify_pilot, SOURCE_FILES, NEW_FILE
from workledger.workspace_patch_receipt import snapshot_before, finish_after


class ProjectChainAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-pilot-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for folder in ("source-project/artifacts", "claude-recipient/artifacts",
                       "evidence/gemini-gpt/first", "evidence/gemini-gpt/second"):
            (self.root / folder).mkdir(parents=True)
        self.seed = {"project": "Pocket Tasks", "acceptance": [
            "persistent task id", "idempotent complete", "no network",
        ]}
        self.result = {
            "project": "Pocket Tasks",
            "preserved_requirements": self.seed["acceptance"],
            "resolved_design": "ID once; completion idempotent; offline store.",
            "review_of_gpt": "Duplicate IDs are an insert validation failure.",
            "regression_tests": [
                {"case": "duplicate ID", "expected": "error"},
                {"case": "XSS", "expected": "literal text"},
            ],
        }
        env = {
            "schema": "owl-context-envelope-1", "source": "fixture",
            "goal": "Pocket Tasks", "messages": [
                {"role": "user", "content": "synthetic task"},
                {"role": "assistant", "content": "seed"}],
            "tool_events": [], "attachments": [],
        }
        files = {"CLAUDE.md": "# no secrets\n", "README.md": "offline app\n",
                 "artifacts/claude_seed.json": json.dumps(self.seed),
                 "artifacts/gemini_spec.md": "Gemini says: offline\n",
                 "artifacts/gpt_review.md": "GPT says: check IDs\n"}
        archive_hashes = {}
        for stage, content in (("first", "Gemini says: offline"),
                               ("second", "GPT says: check IDs")):
            env = dict(env, messages=env["messages"] + [
                {"role": "user", "content": stage},
                {"role": "assistant", "content": content},
            ])
            archive = self.root / "evidence/gemini-gpt" / stage / "returned.owlpack"
            pack_bundle(env, {}, archive)
            archive_hashes[stage] = digest(archive.read_bytes())
        archive = self.root / "evidence/gemini-gpt/source.owlpack"
        pack_bundle(dict(env, messages=env["messages"][:2]), {}, archive)
        prov = {
            "schema": "owl-cross-model-fixture-1", "synthetic_only": True,
            "source_claude_seed_sent_to_gemini": False,
            "source_claude_artifact_sha256": digest(files["artifacts/claude_seed.json"].encode()),
            "gemini_model": MODELS[0], "gpt_model": MODELS[1],
            "reported_chain_cost_usd": 0.0005, "visible_message_count": 6,
            "model_chain_evidence_sha256": {
                "source_owlpack": digest(archive.read_bytes()),
                "gemini_returned_owlpack": archive_hashes["first"],
                "gpt_returned_owlpack": archive_hashes["second"],
            },
        }
        files["artifacts/provenance.json"] = json.dumps(prov)
        for name, content in files.items():
            for directory in ("source-project", "claude-recipient"):
                destination = self.root / directory / name
                destination.write_text(content)
        allow = sorted(set(SOURCE_FILES) - {"CLAUDE.md", "README.md"} | {NEW_FILE})
        snapshot_before(self.root / "claude-recipient", allow,
                        self.root / "evidence/before")
        self.newfile = self.root / "claude-recipient" / NEW_FILE
        self.newfile.write_text(json.dumps(self.result))
        finish_after(self.root / "claude-recipient",
                     self.root / "evidence/before",
                     self.root / "evidence/after-claude-review-verified")
        (self.root / "evidence/claude-continuation-response.json").write_text(
            json.dumps({"type": "result", "is_error": False,
                        "stop_reason": "end_turn", "total_cost_usd": 0.002,
                        "num_turns": 2, "result": "Wrote artifacts/claude_resolution.json"}))

    def _verify(self):
        with patch("workledger.project_chain_acceptance.verify_saved",
                   return_value={"status": "VERIFIED_TWO_REAL_MODEL_TEXT_HANDOFF_EVIDENCE",
                                 "models": list(MODELS),
                                 "paid_provider_calls_reported": 2,
                                 "provider_cost_reported_usd": 0.0005,
                                 "continued_messages": 6}):
            return verify_pilot(self.root)

    def test_valid_static_evidence_passes(self):
        result = self._verify()
        self.assertEqual(result["status"], "VERIFIED_REAL_MODEL_PROJECT_ARTIFACT_HANDOFF")
        self.assertEqual(result["reported_model_cost_usd"], 0.0025)
        self.assertFalse(result["native_agent_or_account_migrated"])

    def test_changed_original_file_rejected(self):
        (self.root / "claude-recipient" / "artifacts/gemini_spec.md").write_text(
            "unaccounted modification")
        with self.assertRaisesRegex(ValueError, "original project file was modified"):
            self._verify()

    def test_changed_new_artifact_rejected(self):
        self.newfile.write_text(json.dumps(dict(self.result, project="other")))
        with self.assertRaises(ValueError):
            self._verify()

    def test_changed_archive_rejected(self):
        path = self.root / "evidence/gemini-gpt/first/returned.owlpack"
        path.write_bytes(path.read_bytes() + b"extra")
        with self.assertRaisesRegex(ValueError, "upstream archive hash mismatch"):
            self._verify()

    def test_missing_provenance_rejected(self):
        path = self.root / "source-project/artifacts/provenance.json"
        data = json.loads(path.read_text())
        data["source_claude_seed_sent_to_gemini"] = True
        path.write_text(json.dumps(data))
        (self.root / "claude-recipient/artifacts/provenance.json").write_text(
            path.read_text())
        with self.assertRaisesRegex(ValueError, "project provenance"):
            self._verify()

    def test_unexpected_extra_file_rejected(self):
        (self.root / "claude-recipient/artifacts/secret.txt").write_text("extra")
        with self.assertRaisesRegex(ValueError, "unexpected project file inventory"):
            self._verify()


if __name__ == "__main__":
    unittest.main()
