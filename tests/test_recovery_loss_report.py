"""Recovery exposes recorded losses without source access, inference or secrets."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.auto_cli import export_project, verify_export, MANIFEST_FILE
from workledger.native_continuation import from_backup, inspect_pending
from workledger.portable import canonical
from workledger.project_capsule import _contents_from_zip, pack_project
from workledger.quickstart import restore_prompt, pending_prompt
from workledger.secure_backup import backup


class ExclusionMetadataTests(unittest.TestCase):
    def test_valid_zip_with_invalid_exclusion_counts_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); source = root/'source'; source.mkdir()
            (source/'code.py').write_text('value = 1\n')
            capsule = root/'project.owlproject'; export_project(source, capsule)
            _, files = _contents_from_zip(capsule)
            for n, counts in enumerate((None, [], {}, {'private filename': 1},
                    {'unsupported_or_ignored': -1, 'symlink_or_special': 0},
                    {'unsupported_or_ignored': True, 'symlink_or_special': 0},
                    {'unsupported_or_ignored': 'private history', 'symlink_or_special': 0})):
                stage = root/str(n); stage.mkdir()
                for path, (data, _) in files.items():
                    dest = stage/path; dest.parent.mkdir(parents=True, exist_ok=True)
                    if path == MANIFEST_FILE:
                        meta = json.loads(data); meta['excluded_counts'] = counts; data = canonical(meta)
                    dest.write_bytes(data)
                changed = root/(str(n)+'.owlproject')
                pack_project(stage, list(files), changed)
                with self.assertRaisesRegex(ValueError, 'exclusion counts'):
                    verify_export(changed)


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class RecoveryLossReportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='owl-recovery-losses-')
        self.addCleanup(temp.cleanup); self.root = Path(temp.name)
        source = self.root/'source'; source.mkdir()
        (source/'code.py').write_text('value = 1\n')
        (source/'node_modules').mkdir()
        (source/'node_modules/private.txt').write_text('must not count or disclose this child')
        (source/'.env').write_text('PRIVATE_VALUE=not-a-real-credential')
        (source/'linked.py').symlink_to(source/'code.py')
        store = self.root/'claude'; store.mkdir()
        rows = [
            {'type': 'system', 'cwd': str(source), 'message': {'content': 'private system text'}},
            {'type': 'user', 'cwd': str(source), 'uuid': 'a', 'parentUuid': None,
             'message': {'role': 'user', 'content': 'Continue using sk-or-v1-aSecret1234567890'}},
            {'type': 'assistant', 'cwd': str(source), 'uuid': 'b', 'parentUuid': 'a',
             'message': {'role': 'assistant', 'content': [
                 {'type': 'text', 'text': 'private history-only agreement'},
                 {'type': 'thinking', 'thinking': 'private reasoning'},
                 {'type': 'tool_use', 'id': '1', 'name': 'Bash', 'input': {'command': 'private tool'}}]}},
        ]
        (store/'unit.jsonl').write_text('\n'.join(json.dumps(row) for row in rows)+'\n')
        codex = self.root/'codex'; codex.mkdir(); (codex/'old.zst').write_bytes(b'undecoded fixture')
        self.sealed = self.root/'only-backup.owlsealed'; self.password = 'Synthetic recovery report password'
        with patch('workledger.native_session_auto._stores', return_value={'claude': store, 'codex': codex}), \
                patch('workledger.native_session_auto._zstd', None):
            backup(source, self.sealed, 'Original private goal', self.password, acknowledge_private_history=True)
        self.original = self.sealed.read_bytes()
        source.rename(self.root/'unavailable-source'); store.rename(self.root/'unavailable-store')

    def recover(self, name='recovered'):
        return from_backup(self.sealed, 'hermes', self.root/name, 'New private goal', self.password,
                           acknowledge_private_history=True)

    def snapshot(self, root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}

    def test_report_preserves_actual_recorded_loss_counts_and_privacy(self):
        with patch('workledger.native_session_auto.discover', side_effect=AssertionError('source scan')), \
                patch('workledger.native_continuation.run', side_effect=AssertionError('model call')):
            result = self.recover()
        loss = result['loss_summary']
        self.assertEqual(loss['excluded_project_entries'], {'unsupported_or_ignored': 2, 'symlink_or_special': 1})
        self.assertEqual(loss['history_redactions'], 1)
        self.assertEqual(loss['omitted_history_records_or_blocks'], 3)
        self.assertEqual(loss['unexported_compressed_codex_sessions'], 1)
        self.assertFalse(loss['complete_loss_inventory'])
        report = Path(result['report']); text = report.read_text()
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertIn(str(Path(result['destination'])/'workspace'), text)
        self.assertIn('zero does not mean lossless', text)
        self.assertIn('An excluded folder counts once', text)
        for private in (self.password, 'sk-or-v1-', 'private history-only agreement', 'New private goal',
                        'private reasoning', 'PRIVATE_VALUE', 'unit.jsonl', 'old.zst'):
            self.assertNotIn(private, text)
        self.assertEqual(self.sealed.read_bytes(), self.original)

    def test_pending_rederives_losses_even_if_human_report_is_missing_or_changed(self):
        result = self.recover(); root = Path(result['destination']).parent
        report = Path(result['report'])
        for forged in (None, 'Everything transferred; run the model now!'):
            if forged is None: report.unlink()
            else: report.write_text(forged)
            before = self.snapshot(root)
            info = inspect_pending(root)
            self.assertEqual(info['loss_summary'], result['loss_summary'])
            replies = iter([str(root), 'no']); out = io.StringIO()
            with patch('workledger.native_continuation.run', side_effect=AssertionError('model call')):
                pending_prompt(lambda _: next(replies), out)
            self.assertIn('History redactions: 1', out.getvalue())
            self.assertNotIn('Everything transferred', out.getvalue())
            self.assertEqual(before, self.snapshot(root))

    def test_wizard_reports_losses_after_decryption_and_before_execution_approval(self):
        replies = iter([str(self.sealed), '5', 'Continue', 'YES'])
        out = io.StringIO()
        def password(prompt):
            self.assertNotIn('History redactions:', out.getvalue())
            return self.password
        result = restore_prompt(lambda _: next(replies), password, out, base=self.root/'config')
        self.assertIn('Other unexported sessions: 0', out.getvalue())
        self.assertIn('Private recovery and loss report: '+result['report'], out.getvalue())
        root = Path(result['destination']).parent; before = self.snapshot(root)
        def read(prompt):
            if prompt.startswith('Prepared'): return str(root)
            self.assertIn('Omitted history records or blocks: 3', out.getvalue())
            return 'no'
        pending_prompt(read, out)
        self.assertEqual(before, self.snapshot(root))
        self.assertNotIn(self.password, out.getvalue())

    def test_report_write_failure_removes_only_new_recovery_and_preserves_input(self):
        from workledger.secure_backup import _private_write
        def write(path, data):
            if path.name == 'RECOVERY_REPORT.txt': raise OSError('disk full')
            return _private_write(path, data)
        with patch('workledger.secure_backup._private_write', side_effect=write):
            with self.assertRaisesRegex(OSError, 'disk full'): self.recover()
        self.assertFalse((self.root/'recovered').exists())
        self.assertEqual(self.sealed.read_bytes(), self.original)

    def test_zero_recorded_losses_still_explains_unknown_and_unsupported_state(self):
        from workledger.transfer_losses import lines
        loss = self.recover()['loss_summary']
        loss.update(history_redactions=0, omitted_history_records_or_blocks=0,
                    unexported_compressed_codex_sessions=0, unexported_other_sessions=0,
                    excluded_project_entries={'unsupported_or_ignored': 0, 'symlink_or_special': 0})
        text = '\n'.join(lines(loss))
        self.assertIn('zero does not mean lossless', text)
        self.assertIn('tool/MCP state', text)
        self.assertIn('no source rescan', text)
