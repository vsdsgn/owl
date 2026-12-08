"""Local setup diagnostics: no native calls, secret reads or profile writes."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.auto_cli import detect
from workledger.connect_manager import LOCAL
from workledger.continuation_clients import hermes_runtime
from workledger.public_cli import main
from workledger.quickstart import run_unified_migration, wizard
from workledger.setup_diagnostics import check_setup, print_setup


class SetupDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-setup-check-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.config = self.root/'config'
        self.env = patch.dict(os.environ, {'HOME': str(self.root), 'OWL_CONFIG_HOME': str(self.config),
                                          'OWL_HERMES_RUNTIME': str(self.root/'missing-runtime')}, clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.crypto = patch('workledger.setup_diagnostics._cryptography', return_value=(None, None, None))
        self.crypto.start(); self.addCleanup(self.crypto.stop)

    def found(self, installed=True):
        return {'runtimes': {name: {'cli_installed': installed, 'local_store_detected': False} for name in LOCAL}}

    def runtime(self, executable=True):
        root = self.root/'runtime'; (root/'venv/bin').mkdir(parents=True)
        (root/'hermes').write_text('test runtime entry; never execute')
        python = root/'venv/bin/python'; python.write_text('never execute')
        python.chmod(0o700 if executable else 0o600)
        os.environ['OWL_HERMES_RUNTIME'] = str(root)
        return root

    def test_effective_store_paths_match_native_discovery_without_reading_contents(self):
        for env, name in [('GEMINI_CLI_HOME', 'gemini'), ('XDG_DATA_HOME', 'opencode'), ('HERMES_HOME', 'hermes')]:
            os.environ[env] = str(self.root/name)
        (self.root/'gemini/.gemini/tmp').mkdir(parents=True)
        (self.root/'opencode/opencode').mkdir(parents=True)
        (self.root/'opencode/opencode/opencode.db').write_text('private database; do not read')
        (self.root/'hermes').mkdir(); (self.root/'hermes/state.db').write_text('private database')
        with patch('pathlib.Path.read_text', side_effect=AssertionError('private read')), \
             patch('pathlib.Path.read_bytes', side_effect=AssertionError('private read')):
            result = detect()['runtimes']
        for name in ('gemini', 'opencode', 'hermes'):
            self.assertTrue(result[name]['local_store_detected'], name)
        (self.root/'hermes/state.db').unlink()
        self.assertFalse(detect()['runtimes']['hermes']['local_store_detected'])
        (self.root/'opencode/opencode/opencode.db').unlink()
        self.assertFalse(detect()['runtimes']['opencode']['local_store_detected'])

    def test_store_symlinks_are_not_reported_as_native_data(self):
        os.environ['HERMES_HOME'] = str(self.root/'hermes')
        (self.root/'hermes').mkdir(); (self.root/'private.db').touch()
        (self.root/'hermes/state.db').symlink_to(self.root/'private.db')
        self.assertFalse(detect()['runtimes']['hermes']['local_store_detected'])

    def test_report_never_runs_clients_or_reads_private_contents_or_writes_profiles(self):
        os.environ['GEMINI_API_KEY'] = 'secret-test-value-do-not-read'
        with patch('workledger.setup_diagnostics.detect', return_value=self.found()), \
             patch('pathlib.Path.read_text', side_effect=AssertionError('read')), \
             patch('pathlib.Path.read_bytes', side_effect=AssertionError('read')), \
             patch('subprocess.run', side_effect=AssertionError('native call')), \
             patch('subprocess.Popen', side_effect=AssertionError('native call')):
            report = check_setup(['opencode'])
        self.assertFalse(self.config.exists())
        self.assertEqual(report['status'], 'SETUP_CHECKED')
        for name in ('credentials_read', 'history_contents_read', 'native_commands_executed', 'network_calls', 'model_calls'):
            self.assertEqual(report[name], 0)
        self.assertFalse(report['native_auth_checked'])
        self.assertEqual(report['clients'][0]['status'], 'AUTH_AND_PROVIDER_UNVERIFIED')
        self.assertNotIn(os.environ['GEMINI_API_KEY'], json.dumps(report))

    def test_unfiltered_inventory_does_not_require_installing_all_clients(self):
        with patch('workledger.setup_diagnostics.detect', return_value=self.found(False)):
            self.assertEqual(check_setup()['status'], 'SETUP_CHECKED')
            report = check_setup(['codex'])
        self.assertEqual(report['status'], 'SETUP_REQUIRED')
        self.assertEqual(report['clients'][0]['issues'][0]['code'], 'NATIVE_CLI_MISSING')

    def test_hermes_uses_actual_launcher_runtime_validation(self):
        with patch('workledger.setup_diagnostics.detect', return_value=self.found()):
            report = check_setup(['hermes'])
            with self.assertRaisesRegex(ValueError, 'OWL_HERMES_RUNTIME'):
                hermes_runtime()
        self.assertEqual(report['clients'][0]['issues'][0]['code'], 'HERMES_RUNTIME_UNAVAILABLE')
        runtime = self.runtime()
        with patch('workledger.setup_diagnostics.detect', return_value=self.found()):
            self.assertEqual(check_setup(['hermes'])['status'], 'SETUP_CHECKED')
        # An explicit runtime must not evaluate a default account home.
        with patch('pathlib.Path.home', side_effect=RuntimeError('no account home')):
            self.assertEqual(hermes_runtime(), runtime)

    def test_non_executable_hermes_python_is_actionable_before_launch(self):
        self.runtime(executable=False)
        with patch('workledger.setup_diagnostics.detect', return_value=self.found()):
            report = check_setup(['hermes'])
        self.assertEqual(report['status'], 'SETUP_REQUIRED')
        self.assertEqual(report['clients'][0]['issues'][0]['code'], 'HERMES_PYTHON_NOT_EXECUTABLE')

    def test_stored_key_bridge_note_does_not_guess_environment_key_auth(self):
        with patch('workledger.setup_diagnostics.detect', return_value=self.found()), \
             patch('workledger.setup_diagnostics.shutil.which', return_value=None):
            report = check_setup(['gemini'])
        self.assertEqual(report['status'], 'SETUP_CHECKED')
        output = io.StringIO(); print_setup(report, output)
        self.assertIn('environment-key route is not inspected', output.getvalue())
        self.assertIn('Google sign-in alone is not verified', output.getvalue())

    def test_json_cli_returns_target_blocker_without_running_old_synthetic_doctor(self):
        output = io.StringIO()
        with patch('workledger.setup_diagnostics.detect', return_value=self.found(False)), \
             patch('workledger.public_cli.doctor', side_effect=AssertionError('legacy self-test')), \
             contextlib.redirect_stdout(output):
            code = main(['doctor', '--setup', '--to', 'codex', '--json'])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output.getvalue())['status'], 'SETUP_REQUIRED')

    def test_legacy_doctor_behavior_is_preserved(self):
        output = io.StringIO()
        with patch('workledger.public_cli.doctor', return_value={'status': 'legacy self-test'}) as old, \
             contextlib.redirect_stdout(output):
            self.assertEqual(main(['doctor']), 0)
        old.assert_called_once_with()
        self.assertEqual(json.loads(output.getvalue())['status'], 'legacy self-test')

    def test_menu_setup_can_be_inspected_and_exited_without_config_creation(self):
        answers = iter(['8', '0']); output = io.StringIO()
        with patch('workledger.setup_diagnostics.detect', return_value=self.found(False)):
            result = wizard(lambda p: next(answers), out=output, base=self.config)
        self.assertEqual(result['status'], 'OWL_EXITED')
        self.assertIn('NATIVE_CLI_MISSING', output.getvalue())
        self.assertFalse(self.config.exists())

    def test_missing_crypto_fails_before_consent_secret_or_transfer_writes(self):
        projects = self.root/'projects'; (projects/'Sample').mkdir(parents=True)
        (projects/'Sample/README.md').write_text('# Sample')
        answers = iter(['', str(projects), '4'])
        output = io.StringIO()
        with patch('workledger.setup_diagnostics._cryptography', side_effect=RuntimeError('missing backend')), \
             patch('workledger.quickstart._password', side_effect=AssertionError('passphrase requested')), \
             patch('workledger.quickstart.migrate_library', side_effect=AssertionError('transfer started')):
            with self.assertRaisesRegex(ValueError, 'Encrypted backup setup required'):
                run_unified_migration(lambda p: next(answers), out=output, base=self.config)
        self.assertFalse(self.config.exists())
        self.assertNotIn('Type YES:', output.getvalue())
        self.assertIn('SECURE_BACKUP_UNAVAILABLE', output.getvalue())

    def test_bad_client_selection_cannot_silently_look_healthy(self):
        for selected in ([], ['codex', 'codex'], ['not-a-client']):
            with self.assertRaises(ValueError): check_setup(selected)
