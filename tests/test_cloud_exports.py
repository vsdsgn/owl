"""Synthetic, provider-shaped exports: one normalized encrypted OWL cloud archive."""
import contextlib
import io
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from workledger.cloud_exports import preview, collect, verify, normalize_sources, _load_source
from workledger.secure_backup import open_bytes

SECRET = "long entirely synthetic passphrase 2026 for cloud"
OTHER = "wrong yet sufficiently long passphrase 2026"
HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None


class CloudExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owl-cloud-test-")
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.chatgpt = self.base / "chatgpt.zip"
        self.claude = self.base / "claude.zip"
        self.gemini = self.base / "gemini.zip"
        self.out = self.base / "unified.owlcloudsealed"
        self.chatgpt_rows = [
            {"conversation_id": "gpt-conv-1", "title": "OWL Project",
             "current_node": "assistant-new", "project_id": "gpt-project-a",
             "mapping": {
                 "root": {"message": None, "parent": None, "children": ["user"]},
                 "user": {"parent": "root", "children": ["assistant-old","assistant-new"],
                          "message": {"author": {"role": "user"}, "content": {"parts": [
                              "Build the importer\n- [ ] Add cloud parser\n- [x] Confirm format\nsk-proj-ABCDEFGHIJK1234567890"
                          ]}}},
                 "assistant-old": {"parent": "user", "children": [],
                                   "message": {"author": {"role": "assistant"}, "content": {"parts":["abandoned branch"]}}},
                 "assistant-new": {"parent": "user", "children": [],
                                   "message": {"author": {"role": "assistant"}, "content": {"parts":[
                                       "Implement metadata only", {"content_type": "image_asset_pointer", "asset_pointer": "fake"}
                                   ]}}},
             }},
        ]
        self.claude_rows = [
            {"uuid":"claude-conv-1", "name":"OWL Project", "project_uuid":"proj-1",
             "chat_messages":[
                 {"sender":"human","text":"Please make a review stage."},
                 {"sender":"assistant","text":"placeholder is wrong",
                  "content":[{"type":"text","text":"Use a privacy preview."},
                             {"type":"tool_use","name":"Bash","input":{"command":"never run"}},
                             {"type":"thinking","thinking":"private thoughts"}]},
             ]}
        ]
        self.gemini_rows = [
            {"header":"Gemini", "title":"Used Gemini Apps",
             "titleUrl":"https://gemini.google.com/app/c/gemini-demo-1",
             "time":"2026-10-01T12:00:00Z","products":["Gemini Apps"],
             "details":[{"name":"Request","value":"Can you review OWL?"},
                        {"name":"Response","value":"Yes, review parsing."}]},
            {"header":"Gemini","title":"Used Gemini Apps",
             "titleUrl":"https://gemini.google.com/app/c/gemini-demo-1",
             "time":"2026-10-02T12:00:00Z","products":["Gemini Apps"],
             "details":[{"name":"Request","value":"Check errors."}]},
            {"header":"Gemini","title":"Used Gemini Apps",
             "time":"2026-10-03T12:00:00Z","products":["Gemini Apps"],
             "details":[{"name":"Request","value":"Unlinked task"}]},
        ]
        self.write_zip(self.chatgpt, {"conversations.json": self.chatgpt_rows})
        self.write_zip(self.claude, {"conversations.json": self.claude_rows,
                                    "projects.json":[{"uuid":"proj-1","name":"OWL",
                                                      "description":"Project prototype"}]})
        self.write_zip(self.gemini, {"Takeout/My Activity/Gemini Apps/MyActivity.json": self.gemini_rows})

    @staticmethod
    def write_zip(path, entries):
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
            for name, obj in entries.items():
                z.writestr(name, json.dumps(obj, ensure_ascii=False))

    def sources(self):
        return [("chatgpt",self.chatgpt),("claude",self.claude),("gemini",self.gemini)]

    def test_three_sources_scanned_without_printing_chat_text(self):
        out = preview(self.sources())
        self.assertEqual(out["sources"], 3)
        self.assertEqual(out["projects"], 1)
        self.assertEqual(out["conversations"], 3)
        self.assertEqual(out["gemini_unlinked_activity"], 1)
        self.assertEqual(out["task_candidates_requires_review"], 2)
        self.assertEqual(out["losses"]["unselected_branches"], 1)
        self.assertNotIn("Build the importer", json.dumps(out))
        self.assertEqual(out["native_task_objects_created"], 0)

    def test_chatgpt_branch_selection_and_redaction(self):
        data = normalize_sources(self.sources())
        chat = next(c for c in data["conversations"] if c["provider"]=="chatgpt")
        self.assertEqual([m["role"] for m in chat["messages"]],["user","assistant"])
        self.assertNotIn("abandoned branch",json.dumps(data))
        self.assertNotIn("ABCDEFGHIJK1234567890",json.dumps(data))
        self.assertIn("[REDACTED]",chat["messages"][0]["text"])
        self.assertGreater(data["losses"]["non_text_blocks"],0)

    def test_claude_project_and_structured_blocks(self):
        data = normalize_sources(self.sources())
        self.assertEqual(data["projects"][0]["key"],"claude:proj-1")
        c=next(x for x in data["conversations"] if x["provider"]=="claude")
        self.assertEqual(c["project_key"],"claude:proj-1")
        self.assertEqual(c["messages"][-1]["text"],"Use a privacy preview.")
        self.assertNotIn("never run",json.dumps(data))
        self.assertNotIn("private thoughts",json.dumps(data))

    def test_gemini_only_partial_activity_never_full_cloud_restore_claim(self):
        data = normalize_sources(self.sources())
        c=next(x for x in data["conversations"] if x["provider"]=="gemini")
        self.assertFalse(c["complete_conversation_guaranteed"])
        self.assertEqual([m["role"] for m in c["messages"]],["user","assistant","user"])
        self.assertEqual(len(data["activities"]),1)
        self.assertGreater(data["losses"]["gemini_partial_activity"],0)
        self.assertFalse(data["native_cloud_project_created"])

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_sealed_collect_verify_and_wrong_password(self):
        with self.assertRaisesRegex(ValueError,"approval"):
            collect(self.sources(), self.out, SECRET)
        collected=collect(self.sources(),self.out,SECRET,acknowledge_private_history=True)
        self.assertTrue(collected["encrypted_at_rest"])
        self.assertEqual(collected["conversations"],3)
        self.assertNotIn(b"Build the importer",self.out.read_bytes())
        checked=verify(self.out,SECRET)
        self.assertEqual(checked["status"],"VERIFIED_ENCRYPTED_CLOUD_COLLECTION")
        self.assertEqual(checked["task_candidates_requires_review"],2)
        with self.assertRaisesRegex(ValueError,"wrong passphrase|tampered"):
            verify(self.out,OTHER)
        self.assertFalse(list(self.base.glob(".owl-cloud-write-*")))

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_tampered_ciphertext_never_verifies(self):
        collect(self.sources(),self.out,SECRET,acknowledge_private_history=True)
        blob=bytearray(self.out.read_bytes())
        blob[-6]^=4
        self.out.write_bytes(blob)
        with self.assertRaisesRegex(ValueError,"tampered"):
            verify(self.out,SECRET)

    def test_conflicting_same_id_export_must_fail(self):
        second=self.base/"duplicate-chatgpt.zip"
        copy=json.loads(json.dumps(self.chatgpt_rows))
        copy[0]["mapping"]["user"]["message"]["content"]["parts"][0]="Conflicting edited text"
        self.write_zip(second,{"conversations.json":copy})
        with self.assertRaisesRegex(ValueError,"conflicting cloud exports"):
            preview([("chatgpt",self.chatgpt),("chatgpt",second)])

    def test_same_export_twice_deduped_without_changes(self):
        result=preview([("claude",self.claude),("claude",self.claude)])
        self.assertEqual(result["conversations"],1)
        self.assertEqual(result["projects"],1)
        self.assertGreater(result["losses"]["deduplicated_objects"],0)

    def test_chatgpt_missing_current_branch_is_explicit_loss(self):
        altered=self.base/"missing-branch.zip"
        rows=json.loads(json.dumps(self.chatgpt_rows))
        rows[0]["current_node"]="missing"
        self.write_zip(altered,{"conversations.json":rows})
        result=preview([("chatgpt",altered)])
        self.assertEqual(result["conversations"],0)
        self.assertEqual(result["losses"]["missing_active_branch"],1)

    def test_zip_traversal_and_duplicate_members_rejected(self):
        evil=self.base/"unsafe.zip"
        with zipfile.ZipFile(evil,"w") as z:
            z.writestr("../conversations.json","[]")
        with self.assertRaisesRegex(ValueError,"unsafe ZIP"):
            preview([("chatgpt",evil)])
        duplicate=self.base/"duplicated.zip"
        with zipfile.ZipFile(duplicate,"w") as z:
            z.writestr("conversations.json","[]")
            z.writestr("conversations.json","[]")
        with self.assertRaisesRegex(ValueError,"duplicate ZIP"):
            preview([("chatgpt",duplicate)])

    def test_cloud_cli_integration_preview_no_plaintext_output(self):
        from workledger.public_cli import main
        buff=io.StringIO()
        with contextlib.redirect_stdout(buff):
            self.assertEqual(main(["cloud","preview",
                "--source","chatgpt="+str(self.chatgpt),
                "--source","claude="+str(self.claude),
                "--source","gemini="+str(self.gemini)]),0)
        self.assertEqual(json.loads(buff.getvalue())["conversations"],3)
        self.assertNotIn("privacy preview",buff.getvalue())
        self.assertNotIn("sk-proj-",buff.getvalue())

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_encrypted_cloud_archive_to_three_local_agents(self):
        from workledger.cloud_exports import prepare_local, verify_prepared
        collected = collect(self.sources(),self.out,SECRET,
                            acknowledge_private_history=True)
        self.assertEqual(collected["conversations"],3)
        dest=self.base/"local-agent-workspaces"
        with self.assertRaisesRegex(ValueError,"approval"):
            prepare_local(self.out,["claude","codex","gemini"],dest,SECRET)
        self.assertFalse(dest.exists())
        result=prepare_local(self.out,["gemini","claude","codex"],dest,SECRET,
                             acknowledge_multi_recipient_disclosure=True)
        self.assertEqual(result["local_workspaces"],3)
        self.assertEqual(result["task_candidates_unconfirmed"],2)
        self.assertFalse(result["native_cloud_accounts_modified"])
        for name, entry in (("claude","CLAUDE.md"),
                            ("codex","AGENTS.md"),
                            ("gemini","GEMINI.md")):
            self.assertTrue((dest/name/entry).is_file())
            data=json.loads((dest/name/"OWL_CLOUD_CONTEXT.json").read_text())
            self.assertEqual(data["schema"],"owl-cloud-export-1")
            self.assertEqual(len(data["task_candidates"]),2)
            self.assertFalse(data["native_cloud_task_objects_created"])
        verified=verify_prepared(self.out,dest,SECRET)
        self.assertEqual(verified["status"],
                         "VERIFIED_CLOUD_TO_LOCAL_MULTI_AGENT_HANDOFF")
        with self.assertRaises(FileExistsError):
            prepare_local(self.out,["codex"],dest,SECRET,
                          acknowledge_multi_recipient_disclosure=True)

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_local_handoff_tamper_and_wrong_password_fail(self):
        from workledger.cloud_exports import prepare_local, verify_prepared
        collect(self.sources(),self.out,SECRET,acknowledge_private_history=True)
        dest=self.base/"locals"
        with self.assertRaisesRegex(ValueError,"wrong passphrase|tampered"):
            prepare_local(self.out,["codex"],dest,OTHER,
                          acknowledge_multi_recipient_disclosure=True)
        self.assertFalse(dest.exists())
        prepare_local(self.out,["codex"],dest,SECRET,
                      acknowledge_multi_recipient_disclosure=True)
        (dest/"codex"/"AGENTS.md").write_text("malicious modified instructions")
        with self.assertRaisesRegex(ValueError,"content changed"):
            verify_prepared(self.out,dest,SECRET)

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_fanout_rejects_cloud_account_target(self):
        from workledger.cloud_exports import prepare_local
        collect(self.sources(),self.out,SECRET,acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError,"invalid, duplicate or cloud-account"):
            prepare_local(self.out,["chatgpt-web"],self.base/"wrong",SECRET,
                          acknowledge_multi_recipient_disclosure=True)
        self.assertFalse((self.base/"wrong").exists())

    @unittest.skipUnless(HAS_CRYPTO, "Install OWL secure extra for encrypted cloud tests")
    def test_local_handoff_rolls_back_on_partial_failure(self):
        from workledger.cloud_exports import prepare_local, _private_write as real_write
        collect(self.sources(),self.out,SECRET,acknowledge_private_history=True)
        dest=self.base/"partial"
        counter={"value":0}
        def injected(*a,**kw):
            counter["value"]+=1
            if counter["value"]==3:
                raise ValueError("injected second-recipient failure")
            return real_write(*a,**kw)
        with patch("workledger.cloud_exports._private_write",side_effect=injected):
            with self.assertRaisesRegex(ValueError,"second-recipient"):
                prepare_local(self.out,["claude","codex"],dest,SECRET,
                              acknowledge_multi_recipient_disclosure=True)
        self.assertFalse(dest.exists())

    def test_no_unsupported_cloud_native_writes(self):
        from workledger.cloud_exports import main
        with self.assertRaises(SystemExit):
            main(["upload","--to","chatgpt-web"])
        self.assertFalse(self.out.exists())


if __name__=="__main__":
    unittest.main()
