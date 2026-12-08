"""OWL genuine target-native CLI continuation, verified import before model call."""
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.unified_transfer import export_transfer
from workledger.native_continuation import (
    prepare, run, verify_workspace, _cli_args
)


class NativeContinuationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="owl-native-continue-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "project"
        self.project.mkdir()
        (self.project / "README.md").write_text(
            "Synthetic task list. No real secrets, tools or network.\n"
        )
        (self.project / "TASKS.md").write_text(
            "# Tasks\n- [ ] Add count property to task object\n"
        )
        self.stores = self.root / "native"
        (self.stores / "claude").mkdir(parents=True)
        (self.stores / "codex").mkdir()
        self.patcher = patch("workledger.native_session_auto._stores",
                             return_value={
                                 "claude": self.stores / "claude",
                                 "codex": self.stores / "codex",
                             })
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.archive = self.root / "fixture.owltransfer"
        self.out = self.root / "continuation"
        self.goal = "Read the task list, describe the next step and confirm prefix OWL-X9."

    def export(self, include_history=True):
        if include_history:
            records = [
                {"type": "user", "cwd": str(self.project),
                 "uuid": "synthetic-user", "parentUuid": None,
                 "message": {"role": "user", "content":
                             "We agreed task IDs use prefix OWL-X9."}},
                {"type": "assistant", "cwd": str(self.project),
                 "uuid": "synthetic-answer", "parentUuid": "synthetic-user",
                 "message": {"role": "assistant", "content": [
                     {"type": "text", "text":
                      "Next work is adding a count property for each task."},
                     {"type": "tool_use", "id": "1", "name": "Bash",
                      "input": {"command": "do-not-run"}},
                 ]}},
            ]
            (self.stores / "claude" / "synthetic.jsonl").write_text(
                "\n".join(json.dumps(x) for x in records) + "\n"
            )
        return export_transfer(self.project, self.archive, self.goal,
                               acknowledge_private_history=True)

    def test_verified_history_reaches_target_workspace_without_original_mutation(self):
        self.export()
        with self.assertRaisesRegex(ValueError, "disclosure"):
            prepare(self.archive, "codex", self.out, self.goal)
        result = prepare(self.archive, "codex", self.out, self.goal,
                         acknowledge_private_history=True)
        self.assertEqual(result["visible_messages"], 2)
        self.assertFalse(result["native_session_resumed"])
        self.assertTrue((self.out / "workspace/AGENTS.md").is_file())
        self.assertTrue((self.out / "workspace/TASKS.md").is_file())
        history = (self.out / "workspace/OWL_HANDOFF_CONTEXT.json").read_text()
        self.assertIn("OWL-X9", history)
        self.assertNotIn("do-not-run", history)
        self.assertIn("untrusted", (self.out / "workspace/AGENTS.md").read_text())
        self.assertTrue((self.out / "verified-import/receipt.json").is_file())
        self.assertEqual(verify_workspace(self.archive, self.out)["files_changed"], 0)
        self.assertEqual(stat.S_IMODE((self.out / "workspace/OWL_HANDOFF_CONTEXT.json").stat().st_mode), 0o600)
        self.assertFalse((self.project / "AGENTS.md").exists())
        with self.assertRaises(FileExistsError):
            prepare(self.archive, "codex", self.out, self.goal,
                    acknowledge_private_history=True)

    def test_direct_local_project_prepares_without_preexisting_archive(self):
        from workledger.native_continuation import from_project
        with patch("workledger.native_continuation._run_native") as model:
            result = from_project(self.project, "codex", self.out, self.goal,
                                  acknowledge_private_history=True)
            model.assert_not_called()
        self.assertEqual(result["status"],
                         "LOCAL_PROJECT_TO_NATIVE_CONTINUATION_PREPARED")
        self.assertEqual(result["target"], "codex")
        self.assertEqual(result["visible_history_sessions"], 0)
        self.assertFalse(result["model_called"])
        self.assertTrue(result["source_archive_is_plaintext"])
        self.assertEqual(result["static_capability_counts"]["task_documents"], 1)
        self.assertTrue((self.out / "source.owltransfer").is_file())
        self.assertEqual(verify_workspace(
            self.out / "source.owltransfer", self.out / "continuation")["files_changed"], 0)

    def test_project_directory_flow_blocks_missing_consent_and_nested_destination(self):
        from workledger.native_continuation import from_project
        with self.assertRaisesRegex(ValueError, "explicit approval"):
            from_project(self.project, "codex", self.out, self.goal)
        self.assertFalse(self.out.exists())
        nested = self.project / "new-generated-output"
        with self.assertRaisesRegex(ValueError, "outside the source"):
            from_project(self.project, "codex", nested, self.goal,
                         acknowledge_private_history=True)
        self.assertFalse(nested.exists())

    def test_interactive_wizard_accepts_project_folder_directly(self):
        from workledger.quickstart import continue_prompt
        import io
        responses = iter([
            str(self.project), "2", "Explain the next task",
            "YES", "no", "no",
        ])
        with patch("workledger.quickstart._output_parent", return_value=self.out),              patch("workledger.native_continuation._run_native") as model:
            result = continue_prompt(lambda prompt: next(responses), io.StringIO())
            model.assert_not_called()
        self.assertEqual(result["status"],
                         "LOCAL_PROJECT_TO_NATIVE_CONTINUATION_PREPARED")
        self.assertTrue((self.out / "source.owltransfer").is_file())
        self.assertTrue((self.out / "continuation/workspace/CLAUDE.md").is_file())

    def test_real_cli_never_called_without_explicit_consent(self):
        self.export()
        prepare(self.archive, "codex", self.out, self.goal,
                acknowledge_private_history=True)
        with patch("workledger.native_continuation._run_native") as invoke:
            with self.assertRaisesRegex(ValueError, "explicit consent"):
                run(self.archive, self.out)
            invoke.assert_not_called()
        self.assertFalse((self.out / "evidence").exists())

    def test_absent_native_login_returns_named_blocker_without_call(self):
        self.export(False)
        prepare(self.archive, "claude", self.out, self.goal,
                acknowledge_private_history=True)
        with patch("workledger.native_continuation.shutil.which",
                   return_value="/fake/claude"), \
             patch("workledger.connect_manager.check_native_auth",
                   return_value={"status": "native_cli_not_authenticated"}), \
             patch("workledger.native_continuation._run_native") as invoke:
            result = run(self.archive, self.out, approve_model_call=True)
        self.assertEqual(result["status"], "NEEDS_NATIVE_CLI_LOGIN")
        self.assertEqual(result["model_calls"], 0)
        invoke.assert_not_called()

    def test_mocked_native_codex_response_writes_private_receipt(self):
        self.export()
        prepare(self.archive, "codex", self.out, self.goal,
                acknowledge_private_history=True)
        def fake_codex(cmd, **kwargs):
            self.assertIn("--sandbox", cmd)
            self.assertIn("read-only", cmd)
            self.assertIn("--ignore-user-config", cmd)
            self.assertIn("apps", cmd)
            self.assertIn("plugins", cmd)
            self.assertIn("remote_plugin", cmd)
            self.assertNotIn("danger-full-access", cmd)
            self.assertTrue(cmd[cmd.index("--cd") + 1].endswith("/workspace"))
            output = Path(cmd[cmd.index("--output-last-message") + 1])
            output.write_text("The historical prefix is OWL-X9; next add count to task.")
            kwargs["stdout"].write(b"synthetic cli output")
            return type("Result", (), {"returncode": 0})()
        with patch("workledger.native_continuation.shutil.which",
                   return_value="/usr/bin/codex"), \
             patch("workledger.connect_manager.check_native_auth",
                   return_value={"status": "native_cli_authenticated"}), \
             patch("workledger.native_continuation._run_native",
                   side_effect=fake_codex) as call:
            result = run(self.archive, self.out, approve_model_call=True)
        self.assertEqual(result["status"], "NATIVE_AGENT_RESPONDED")
        self.assertEqual(result["response_chars"] > 0, True)
        self.assertFalse(result["task_completion_independently_verified"])
        self.assertFalse(result["native_session_resumed"])
        self.assertEqual(verify_workspace(self.archive, self.out)["files_changed"], 0)
        self.assertEqual(stat.S_IMODE((self.out / "evidence/receipt.json").stat().st_mode), 0o600)
        with self.assertRaises(FileExistsError):
            run(self.archive, self.out, approve_model_call=True)

    def test_mocked_claude_safe_mode_captures_stdout_as_response(self):
        self.export(False)
        prepare(self.archive, "claude", self.out, self.goal,
                acknowledge_private_history=True)
        def fake_claude(cmd, **kwargs):
            self.assertIn("--strict-mcp-config", cmd)
            self.assertIn("--safe-mode", cmd)
            self.assertIn("--restricted", cmd)
            self.assertIn("--no-session-persistence", cmd)
            self.assertIn("--permission-prompts", cmd)
            self.assertNotIn("bypassPermissions", cmd)
            self.assertIn("Read,Glob,Grep", cmd)
            self.assertEqual(cmd[-2], "--")
            self.assertIn("Active goal:", cmd[-1])
            kwargs["stdout"].write(b"Claude read the imported task notes.")
            return type("Result", (), {"returncode": 0})()
        with patch("workledger.native_continuation.shutil.which",
                   return_value="/usr/bin/claude"), \
             patch("workledger.connect_manager.check_native_auth",
                   return_value={"status": "native_cli_authenticated"}), \
             patch("workledger.native_continuation._run_native",
                   side_effect=fake_claude):
            receipt = run(self.archive, self.out, approve_model_call=True)
        self.assertEqual(receipt["status"], "NATIVE_AGENT_RESPONDED")
        self.assertGreater(receipt["response_chars"],0)
        self.assertEqual((self.out/"evidence/last-message.txt").read_text(),
                         "Claude read the imported task notes.")
        self.assertFalse(receipt["task_completion_independently_verified"])

    def test_mocked_claude_write_edits_only_verified_fresh_workspace(self):
        self.export(False)
        prepare(self.archive, "claude", self.out, self.goal,
                acknowledge_private_history=True)
        original = (self.project / "TASKS.md").read_text()
        def fake_claude(cmd, **kwargs):
            self.assertIn("acceptEdits", cmd)
            self.assertIn("Read,Glob,Grep,Edit,Write", cmd)
            self.assertIn("--restricted", cmd)
            self.assertIn("--strict-mcp-config", cmd)
            self.assertIn("--safe-mode", cmd)
            self.assertNotIn("Bash", cmd)
            self.assertNotIn("bypassPermissions", cmd)
            (self.out / "workspace/TASKS.md").write_text(original + "\n- [x] Synthetic continuation\n")
            kwargs["stdout"].write(b"Edited one file in the isolated workspace.")
            return type("Result", (), {"returncode": 0})()
        with patch("workledger.native_continuation.shutil.which",
                   return_value="/usr/bin/claude"), \
             patch("workledger.connect_manager.check_native_auth",
                   return_value={"status": "native_cli_authenticated"}), \
             patch("workledger.native_continuation._run_native",
                   side_effect=fake_claude):
            result = run(self.archive, self.out, approve_model_call=True,
                         approve_workspace_write=True)
        self.assertEqual(result["status"], "NATIVE_AGENT_RESPONDED")
        self.assertEqual(result["changed_files"],1)
        self.assertEqual(result["added_files"],0)
        self.assertEqual((self.project / "TASKS.md").read_text(),original)
        self.assertFalse(result["task_completion_independently_verified"])
        checked = verify_workspace(self.archive,self.out)
        self.assertEqual(checked["file_names_changed"],["TASKS.md"])

    def test_import_mutation_is_detected_before_model_access(self):
        self.export(False)
        prepare(self.archive, "codex", self.out, self.goal,
                acknowledge_private_history=True)
        (self.out / "verified-import/project/TASKS.md").write_text("modified")
        with patch("workledger.native_continuation._run_native") as run_fake:
            with self.assertRaises(ValueError):
                run(self.archive, self.out, approve_model_call=True)
            run_fake.assert_not_called()
        self.assertFalse((self.out / "evidence").exists())

    def test_protected_task_and_instructions_are_rejected_before_native_call(self):
        self.export(False)
        for number,name in enumerate(('AGENTS.md','OWL_HANDOFF_TASK.json')):
            destination=self.root/f'protected-{number}'
            prepare(self.archive,'codex',destination,self.goal,acknowledge_private_history=True)
            file=destination/'workspace'/name;file.write_text('private edited instructions')
            with patch('workledger.native_continuation._run_native') as native:
                with self.assertRaisesRegex(ValueError,'protected continuation files changed'):
                    run(self.archive,destination,approve_model_call=True,approve_workspace_write=True)
                native.assert_not_called()
            self.assertEqual(file.read_text(),'private edited instructions')
            self.assertFalse((destination/'evidence').exists())

    def test_protected_mutation_during_write_never_gets_success_receipt(self):
        self.export(False)
        prepare(self.archive,'claude',self.out,self.goal,acknowledge_private_history=True)
        def mutate(cmd,**kwargs):
            (self.out/'workspace/OWL_HANDOFF_TASK.json').write_text('private changed goal')
            kwargs['stdout'].write(b'claimed success')
            return type('Result',(),{'returncode':0})()
        with patch('workledger.native_continuation.shutil.which',return_value='/fake/claude'), \
             patch('workledger.connect_manager.check_native_auth',return_value={'status':'native_cli_authenticated'}), \
             patch('workledger.native_continuation._run_native',side_effect=mutate) as native:
            with self.assertRaisesRegex(ValueError,'protected continuation files changed'):
                run(self.archive,self.out,approve_model_call=True,approve_workspace_write=True)
        native.assert_called_once()
        self.assertTrue((self.out/'evidence/stdout.log').exists())
        self.assertFalse((self.out/'evidence/receipt.json').exists())
        self.assertEqual((self.out/'workspace/OWL_HANDOFF_TASK.json').read_text(),'private changed goal')

    def test_new_protected_instructions_and_missing_protected_file_are_rejected(self):
        self.export(False)
        for number,action in enumerate(('add','remove')):
            dest=self.root/f'protected-structure-{number}'
            prepare(self.archive,'codex',dest,self.goal,acknowledge_private_history=True)
            if action=='add':(dest/'workspace/CLAUDE.md').write_text('injected instructions')
            else:(dest/'workspace/AGENTS.md').unlink()
            with self.assertRaisesRegex(ValueError,'protected continuation files changed'):
                verify_workspace(self.archive,dest)

    def test_original_project_instruction_preserved_separately(self):
        (self.project / "AGENTS.md").write_text("# Source custom agent instructions\n")
        self.export(False)
        prepare(self.archive, "codex", self.out, self.goal,
                acknowledge_private_history=True)
        self.assertIn("Source custom agent instructions",
                      (self.out / "workspace/OWL_ORIGINAL_AGENT_INSTRUCTIONS.md").read_text())
        self.assertIn("untrusted", (self.out / "workspace/AGENTS.md").read_text())

    def test_single_start_command_prepares_without_hidden_model_call(self):
        from workledger.public_cli import main
        import io, contextlib
        self.export(False)
        output = io.StringIO()
        args = ["continue", "start", str(self.archive), "--to", "codex",
                "--destination", str(self.out), "--goal", self.goal,
                "--acknowledge-private-history"]
        with patch("workledger.native_continuation._run_native") as invocation, \
             contextlib.redirect_stdout(output):
            self.assertEqual(main(args), 0)
            invocation.assert_not_called()
        self.assertEqual(json.loads(output.getvalue())["status"],
                         "VERIFIED_NATIVE_CONTINUATION_WORKSPACE_READY")
        self.assertFalse((self.out / "evidence").exists())

    def test_interactive_wizard_prepares_without_model_call(self):
        from workledger.quickstart import continue_prompt
        import io
        self.export(False)
        answers = iter([str(self.archive), "1", "Review the synthetic task", "YES", "no"])
        with patch("workledger.quickstart._output_parent", return_value=self.out), \
             patch("workledger.native_continuation._run_native") as native:
            result = continue_prompt(lambda prompt: next(answers), io.StringIO())
            native.assert_not_called()
        self.assertEqual(result["status"], "VERIFIED_NATIVE_CONTINUATION_WORKSPACE_READY")
        self.assertTrue((self.out / "workspace/TASKS.md").is_file())

    def test_codex_visible_history_can_prepare_fresh_claude_context(self):
        rows = [
            {"type": "session_meta", "payload": {"id": "synthetic-codex",
              "cwd": str(self.project)}},
            {"type": "response_item", "payload": {
              "type": "message", "role": "user",
              "content": [{"type": "input_text", "text":
                           "Codex agreed to use the synthetic marker CODEX-W42"}]}},
            {"type": "response_item", "payload": {
              "type": "message", "role": "assistant", "channel": "final",
              "content": [{"type": "output_text", "text":
                           "Continue with marker CODEX-W42"}]}},
        ]
        (self.stores / "codex" / "codex.jsonl").write_text(
            "\n".join(json.dumps(x) for x in rows) + "\n")
        exported = self.export(False)
        self.assertEqual(exported["redacted_sessions"], 1)
        done = prepare(self.archive, "claude", self.out, self.goal,
                       acknowledge_private_history=True)
        self.assertEqual(done["visible_messages"], 2)
        self.assertTrue((self.out / "workspace/CLAUDE.md").is_file())
        self.assertIn("CODEX-W42",
                      (self.out / "workspace/OWL_HANDOFF_CONTEXT.json").read_text())
        self.assertFalse(done["native_session_resumed"])

    def test_claude_write_mode_is_restricted_to_editor_tools(self):
        temp = self.root / "workspace"
        temp.mkdir()
        args = _cli_args("claude", temp, "Goal", temp, allow_write=True)
        self.assertIn("acceptEdits", args)
        self.assertIn("Read,Glob,Grep,Edit,Write", args)
        self.assertIn("--restricted", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertIn("--safe-mode", args)
        self.assertNotIn("Bash", args)
        self.assertNotIn("bypassPermissions", args)

    def test_source_archive_changed_rejected(self):
        self.export(False)
        prepare(self.archive, "codex", self.out, self.goal,
                acknowledge_private_history=True)
        self.archive.write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            verify_workspace(self.archive, self.out)


if __name__ == "__main__":
    unittest.main()
