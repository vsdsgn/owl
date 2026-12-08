"""Live QA must require consent and accept only its synthetic saved fixtures."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa_clean_migrate_continue import fixture
from qa_saved_claude_wizard import main, recovery_steps, saved_fixture


class SavedClaudeWizardTests(unittest.TestCase):
    def test_missing_live_consent_starts_neither_installation_nor_client(self):
        with patch('sys.argv',['qa_saved_claude_wizard.py']), \
             patch('qa_saved_claude_wizard.subprocess.run') as native, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                main()
        self.assertEqual(stopped.exception.code,2)
        native.assert_not_called()

    def test_saved_fixture_is_synthetic_scoped_and_unattempted(self):
        with tempfile.TemporaryDirectory(prefix='owl-saved-fixture-test-') as name:
            root=Path(name).resolve();_,_,marker=fixture(root)
            result={'status':'BLOCKED','reason':'NEEDS_NATIVE_CLI_LOGIN','target':'claude','provider_call_attempted':False}
            (root/'result.json').write_text(json.dumps(result))
            self.assertEqual(saved_fixture(root),(root,marker))
            result['provider_call_attempted']=True
            (root/'result.json').write_text(json.dumps(result))
            with self.assertRaisesRegex(ValueError,'unattempted synthetic'):
                saved_fixture(root)
            result['provider_call_attempted']=False
            (root/'result.json').write_text(json.dumps(result))
            history=root/'home/.codex/sessions/fixture.jsonl'
            history.write_text(history.read_text().replace(str(root/'sources/Tickets'),'/unselected/project'))
            with self.assertRaisesRegex(ValueError,'synthetic history-only'):
                saved_fixture(root)

    def test_recovery_reapproves_call_and_writes_without_reentering_password_or_goal(self):
        plan=recovery_steps(Path('/private/saved transfer'))
        self.assertEqual(plan[0],('Choose:','7'))
        self.assertEqual(plan[1][1],'/private/saved transfer')
        self.assertIn(('Run native claude model now?','YES'),plan)
        self.assertIn(('Allow LOCAL changes','YES'),plan)
        self.assertIn(('Type YES:','YES'),plan)
        self.assertFalse(any('passphrase' in question or 'What should' in question for question,_ in plan))
