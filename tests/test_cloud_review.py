"""Review-first cloud routing: zero external account writes, explicit task approval."""
import importlib.util
import io
import contextlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from workledger.cloud_exports import collect, _cloud_bounded_read
from workledger.cloud_review import (
    TARGETS, create_review, apply_review, verify_review,
)
from workledger.secure_backup import open_bytes

PASSWORD = "synthetic long-only review password 2026"


@unittest.skipUnless(importlib.util.find_spec("cryptography"),
                     "Install OWL secure extra for cloud review tests")
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="owl-review-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.export_a = self.root / "chatgpt.zip"
        self.export_b = self.root / "claude.zip"
        with zipfile.ZipFile(self.export_a, "w") as z:
            z.writestr("conversations.json", json.dumps([
                {"conversation_id": "aaa", "title": "Sensitive Project Alpha",
                 "current_node": "assistant", "mapping": {
                     "root": {"parent": None, "message": None},
                     "user": {"parent": "root", "message": {
                         "author": {"role": "user"}, "content": {
                             "parts": ["- [ ] Fix login\nAnother private text"]}}},
                     "assistant": {"parent": "user", "message": {
                         "author": {"role": "assistant"}, "content": {
                             "parts": ["I can help with the login."]}}}}},
                {"conversation_id": "bbb", "title": "Separate Sensitive Conversation",
                 "current_node": "user", "mapping": {
                     "user": {"parent": None, "message": {
                         "author": {"role": "user"}, "content": {
                             "parts": ["Unrelated sensitive travel plans"]}}}}},
            ]))
        with zipfile.ZipFile(self.export_b, "w") as z:
            z.writestr("conversations.json", json.dumps([
                {"uuid": "ccc", "name": "Claude Release",
                 "project_uuid": "project-one",
                 "chat_messages": [
                     {"sender":"human", "text":"- [x] Deploy safely"},
                     {"sender":"assistant", "text":"Check deployment logs"},
                 ]},
            ]))
            z.writestr("projects.json", json.dumps([
                {"uuid": "project-one", "name": "Claude Internal",
                 "description": "Private project description"}]))
        self.archive = self.root / "combined.owlcloudsealed"
        self.review = self.root / "review.json"
        self.output = self.root / "out"
        collect([("chatgpt",self.export_a),("claude",self.export_b)],
                self.archive, PASSWORD, acknowledge_private_history=True)

    def create(self, targets=("chatgpt-web", "claude-web", "gemini-web", "codex")):
        return create_review(
            self.archive, PASSWORD, list(targets), self.review,
            approve_plaintext_review=True
        )

    def read(self):
        return json.loads(self.review.read_text())

    def save(self, data):
        self.review.write_text(json.dumps(data, ensure_ascii=False))

    def select(self, plan, *, target, convo_title="Sensitive Project Alpha",
               approve_task=False):
        entry = next(x for x in plan["objects"] if x["kind"] == "conversation"
                     and x["title"] == convo_title)
        entry["send_to"].append(target)
        if approve_task:
            task = next(x for x in plan["tasks"]
                        if x["conversation_id"] == entry["id"])
            task["approved_for"].append(target)

    def test_validated_per_recipient_dry_run_has_no_private_message_text(self):
        from workledger.cloud_review import preview_review
        self.create(["chatgpt-web", "claude-web", "codex"])
        plan = self.read()
        self.select(plan, target="chatgpt-web")
        self.select(plan, target="codex", approve_task=True)
        self.save(plan)
        result = preview_review(self.archive, PASSWORD, self.review)
        self.assertFalse(result["ready_to_apply"])
        self.assertEqual(result["plans"]["chatgpt-web"]["selected_conversations"],1)
        self.assertTrue(result["plans"]["chatgpt-web"]["manual_action_required"])
        self.assertEqual(result["plans"]["codex"]["approved_task_candidates"],1)
        self.assertFalse(result["plans"]["codex"]["manual_action_required"])
        self.assertFalse(result["plans"]["claude-web"]["has_any_selection"])
        self.assertFalse(result["message_text_disclosed_in_output"])
        self.assertNotIn("Fix login",json.dumps(result))
        self.assertNotIn("Sensitive Project Alpha",json.dumps(result))

    def test_review_default_no_disclosure_and_plaintext_is_private(self):
        with self.assertRaisesRegex(ValueError, "consent"):
            create_review(self.archive, PASSWORD, ["claude"], self.review)
        output = self.create()
        self.assertEqual(output["selected_objects"], 0)
        self.assertEqual(output["unconfirmed_tasks"], 2)
        self.assertEqual(self.review.stat().st_mode & 0o777, 0o600)
        self.assertIn("Sensitive Project Alpha", self.review.read_text())
        plan = self.read()
        self.assertTrue(all(not x["send_to"] for x in plan["objects"]))
        self.assertTrue(all(not x["approved_for"] for x in plan["tasks"]))
        with self.assertRaisesRegex(ValueError, "no selected objects"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)
        self.assertFalse(self.output.exists())

    def test_selective_four_recipient_encrypted_packets(self):
        self.create()
        plan = self.read()
        self.select(plan, target="chatgpt-web")
        self.select(plan, target="claude-web", convo_title="Claude Release",
                    approve_task=True)
        self.select(plan, target="gemini-web",
                    convo_title="Separate Sensitive Conversation")
        self.select(plan, target="codex", approve_task=True)
        self.save(plan)
        with self.assertRaisesRegex(ValueError, "confirmation"):
            apply_review(self.archive, PASSWORD, self.review, self.output)
        result = apply_review(self.archive, PASSWORD, self.review, self.output,
                              confirm_reviewed_disclosure=True)
        self.assertEqual(result["encrypted_packets"], 4)
        self.assertEqual(result["approved_task_candidates"], 2)
        self.assertEqual(result["native_cloud_accounts_modified"], False)
        self.assertTrue((self.output / "READY.json").is_file())
        actual = verify_review(self.archive, PASSWORD, self.review, self.output)
        self.assertEqual(actual["status"], "VERIFIED_REVIEWED_CLOUD_PACKETS")
        for target in result["recipients"]:
            sealed = (self.output / (target + ".owlcloudsealed")).read_bytes()
            self.assertNotIn(b"Sensitive Project Alpha", sealed)
            subset = json.loads(open_bytes(sealed, PASSWORD))
            self.assertEqual(len(subset["conversations"]), 1 if target != "claude-web" else 1)
            self.assertTrue(subset["review_scope"]["native_cloud_account_imported"] is False)
            self.assertFalse(subset["native_cloud_task_objects_created"])
            self.assertEqual(subset["review_scope"]["recipient"], target)
            if target == "claude-web":
                self.assertEqual(len(subset["task_candidates"]),1)
                self.assertEqual(subset["task_candidates"][0]["type"],
                                 "user_reviewed_task_candidate")
                self.assertTrue(subset["task_candidates"][0]["approved_for_export"])
                self.assertEqual(subset["conversations"][0]["provider"],"claude")
            if target == "codex":
                self.assertEqual(len(subset["task_candidates"]),1)
                self.assertEqual(subset["conversations"][0]["provider"],"chatgpt")
            self.assertFalse((self.output / (target + ".route.json")).is_symlink())
        self.assertFalse((self.output / "review.json").exists())
        with self.assertRaises(FileExistsError):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)

    def test_task_requires_source_conversation_selected(self):
        self.create(["claude"])
        plan = self.read()
        plan["tasks"][0]["approved_for"] = ["claude"]
        self.save(plan)
        with self.assertRaisesRegex(ValueError,"source conversation"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)
        self.assertFalse(self.output.exists())

    def test_tampered_review_text_rejected(self):
        self.create(["codex"])
        plan = self.read()
        self.select(plan, target="codex")
        plan["objects"][0]["title"] = "stolen new title"
        self.save(plan)
        with self.assertRaisesRegex(ValueError,"provenance changed"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)

    def test_wrong_source_digest_rejected(self):
        self.create(["codex"])
        plan = self.read()
        self.select(plan, target="codex")
        plan["source_ciphertext_sha256"] = "0" * 64
        self.save(plan)
        with self.assertRaisesRegex(ValueError,"metadata changed"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)

    def test_explicit_bulk_select_without_automatic_task_approval(self):
        with self.assertRaisesRegex(ValueError, "full-conversation"):
            create_review(self.archive, PASSWORD, ["codex", "gemini-web"],
                          self.review, approve_plaintext_review=True,
                          select_all_for=["codex", "gemini-web"])
        self.assertFalse(self.review.exists())
        made = create_review(self.archive, PASSWORD, ["codex", "gemini-web"],
                             self.review, approve_plaintext_review=True,
                             select_all_for=["codex", "gemini-web"],
                             acknowledge_full_disclosure=True)
        self.assertGreater(made["selected_objects"], 0)
        self.assertEqual(made["approved_task_candidates"], 0)
        plan = self.read()
        self.assertTrue(all(sorted(x["send_to"]) == ["codex", "gemini-web"]
                            for x in plan["objects"]))
        self.assertTrue(all(not x["approved_for"] for x in plan["tasks"]))
        outcome = apply_review(self.archive, PASSWORD, self.review, self.output,
                               confirm_reviewed_disclosure=True)
        self.assertEqual(outcome["encrypted_packets"], 2)
        self.assertEqual(outcome["approved_task_candidates"], 0)
        self.assertEqual(verify_review(self.archive, PASSWORD, self.review,
                                       self.output)["packets"], 2)

    def test_bulk_select_outside_destination_rejected(self):
        with self.assertRaisesRegex(ValueError, "bulk recipients"):
            create_review(self.archive, PASSWORD, ["codex"], self.review,
                          approve_plaintext_review=True,
                          select_all_for=["gemini-web"],
                          acknowledge_full_disclosure=True)
        self.assertFalse(self.review.exists())

    def test_project_reference_matches_review_project_identifier(self):
        self.create(["codex"])
        plan = self.read()
        conversation = next(x for x in plan["objects"]
                            if x["kind"] == "conversation" and
                            x["title"] == "Claude Release")
        project = next(x for x in plan["objects"]
                       if x["kind"] == "project")
        self.assertEqual(conversation["project_ref"], project["id"])

    def test_nested_invalid_review_targets_fail_closed(self):
        self.create(["codex"])
        plan = self.read()
        plan["objects"][0]["send_to"] = [["codex"]]
        self.save(plan)
        with self.assertRaisesRegex(ValueError, "invalid destinations"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)

    def test_incorrect_task_target_rejected(self):
        self.create(["codex"])
        plan = self.read()
        self.select(plan, target="codex", approve_task=True)
        plan["tasks"][0]["approved_for"] = ["invalid-web-service"]
        self.save(plan)
        with self.assertRaisesRegex(ValueError,"invalid"):
            apply_review(self.archive, PASSWORD, self.review, self.output,
                         confirm_reviewed_disclosure=True)

    def test_tampered_recipient_ciphertext_fails(self):
        self.create(["codex"])
        plan = self.read()
        self.select(plan, target="codex")
        self.save(plan)
        apply_review(self.archive, PASSWORD, self.review, self.output,
                     confirm_reviewed_disclosure=True)
        target = self.output / "codex.owlcloudsealed"
        blob = bytearray(target.read_bytes())
        blob[-4] ^= 1
        target.write_bytes(blob)
        with self.assertRaisesRegex(ValueError,"tampered"):
            verify_review(self.archive, PASSWORD, self.review, self.output)

    def test_installed_umbrella_cli_review_cycle(self):
        from workledger.public_cli import main
        output = io.StringIO()
        with patch("workledger.cloud_review._read_secret", return_value=PASSWORD), contextlib.redirect_stdout(output):
            result = main(["cloud-review", "create", str(self.archive),
                           "--to", "codex", "--output", str(self.review),
                           "--acknowledge-plaintext-review"])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue())["selected_objects"],0)
        self.assertNotIn("Sensitive Project Alpha", output.getvalue())
        plan = self.read()
        self.select(plan, target="codex", approve_task=True)
        self.save(plan)
        output = io.StringIO()
        with patch("workledger.cloud_review._read_secret", return_value=PASSWORD), contextlib.redirect_stdout(output):
            self.assertEqual(main(["cloud-review", "apply", str(self.archive),
                                   "--review", str(self.review),
                                   "--destination", str(self.output),
                                   "--confirm-reviewed-disclosure"]),0)
        self.assertNotIn("Fix login", output.getvalue())
        output = io.StringIO()
        with patch("workledger.cloud_review._read_secret", return_value=PASSWORD), contextlib.redirect_stdout(output):
            self.assertEqual(main(["cloud-review", "verify", str(self.archive),
                                   "--review", str(self.review),
                                   "--destination", str(self.output)]),0)
        self.assertEqual(json.loads(output.getvalue())["packets"],1)

    def test_no_vendor_api_or_paperclip_import(self):
        self.create(["gemini-web"])
        plan = self.read()
        self.select(plan, target="gemini-web")
        self.save(plan)
        apply_review(self.archive, PASSWORD, self.review, self.output,
                     confirm_reviewed_disclosure=True)
        result = verify_review(self.archive, PASSWORD, self.review, self.output)
        self.assertEqual(result["native_cloud_accounts_imported"],0)
        self.assertFalse(result["paperclip_required"])
        receipt = json.loads((self.output/"gemini-web.route.json").read_text())
        self.assertEqual(receipt["route"]["mode"],"official-manual-zip")
        self.assertFalse(receipt["route"]["native_cloud_import"])

    def test_review_file_symlink_rejected(self):
        self.create(["codex"])
        link = self.root / "linked.json"
        link.symlink_to(self.review)
        with self.assertRaisesRegex(ValueError, "ordinary JSON"):
            apply_review(self.archive, PASSWORD, link, self.output,
                         confirm_reviewed_disclosure=True)

    def test_partial_failure_cleanup(self):
        self.create(["codex", "gemini"])
        plan = self.read()
        self.select(plan,target="codex")
        self.select(plan,target="gemini",convo_title="Claude Release")
        self.save(plan)
        from workledger.cloud_review import seal_bytes as original
        counter = {"n":0}
        def broken(*args, **kwargs):
            counter["n"] += 1
            if counter["n"] == 2:
                raise RuntimeError("synthetic second packet failure")
            return original(*args, **kwargs)
        with patch("workledger.cloud_review.seal_bytes", side_effect=broken):
            with self.assertRaisesRegex(RuntimeError, "second packet failure"):
                apply_review(self.archive, PASSWORD, self.review, self.output,
                             confirm_reviewed_disclosure=True)
        self.assertFalse(self.output.exists())


if __name__=="__main__":
    unittest.main()
