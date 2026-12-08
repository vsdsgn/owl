"""QA-kit regressions; these fixtures are not real-client acceptance."""
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from qa.rc_review import mac_owner_setup as qa


class MacOwnerKitTests(unittest.TestCase):
    def database(self, path, cwd='/tmp/qa-fixed/live-native/sources/OWL'):
        with sqlite3.connect(path) as db:
            db.executescript('''PRAGMA journal_mode=WAL;
                CREATE TABLE session(id TEXT, directory TEXT, title TEXT);
                CREATE TABLE message(id TEXT, data TEXT, timestamp INTEGER);
                CREATE TABLE part(id TEXT, data BLOB);''')
            db.execute('INSERT INTO session VALUES(?,?,?)', ('s1', cwd, 'preserved'))
            message = {'role':'assistant', 'path':{'cwd':cwd, 'root':'/'},
                       'text':'Keep literal /tmp/qa-fixed/live-native/sources/OWL in content'}
            db.execute('INSERT INTO message VALUES(?,?,?)', ('m1', json.dumps(message), 37))
            db.execute('INSERT INTO part VALUES(?,?)', ('p1', b'unchanged tool/text bytes'))
        db.close()
        return message

    def test_relocation_updates_both_scope_bindings_preserving_content_and_checkpoints_wal(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'opencode.db'; original = self.database(path)
            source = Path(name)/"owner's Mac project"
            self.assertEqual(qa.rebind_database(path, source), 1)
            self.assertFalse(Path(str(path)+'-wal').exists())
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT directory FROM session').fetchone(), (str(source),))
                identity, raw, timestamp = db.execute('SELECT * FROM message').fetchone()
                actual = json.loads(raw)
                self.assertEqual((identity, timestamp), ('m1', 37))
                self.assertEqual(actual['path']['cwd'], str(source))
                actual['path']['cwd'] = original['path']['cwd']
                self.assertEqual(actual, original)
                self.assertEqual(db.execute('SELECT * FROM part').fetchone(), ('p1', b'unchanged tool/text bytes'))
            db.close()

    def test_relocation_rejects_an_unexpected_source_without_changing_main_database(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'db'; self.database(path, '/another-project')
            before = path.read_bytes()
            with self.assertRaisesRegex(ValueError, 'Unexpected source'):
                qa.rebind_database(path, Path(name)/'new')
            self.assertEqual(path.read_bytes(), before)

    def test_existing_owner_directory_is_preserved_before_reading_bundle_or_installing(self):
        with tempfile.TemporaryDirectory() as name, patch.object(qa.sys, 'platform', 'darwin'), \
                patch.object(qa.subprocess, 'run') as install:
            root = Path(name); (root/'user.txt').write_text('preserve')
            with self.assertRaisesRegex(ValueError, 'existing practice is preserved'):
                qa.setup(root, root/'no-bundle', root/'no-practice')
            self.assertEqual((root/'user.txt').read_text(), 'preserve')
            install.assert_not_called()

    def test_launcher_handles_spaces_quotes_and_scrubs_inherited_credentials(self):
        # Parse the actual shell using a mock env executable; no sandbox/model.
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)/"owner's Mac"; (root/'work').mkdir(parents=True)
            mock_env = Path(name)/'capture-env'
            mock_env.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
            mock_env.chmod(0o700)
            text = qa.launcher(root).replace('/usr/bin/env', str(mock_env))
            result = subprocess.run(['/bin/sh', '-c', text, 'launcher', 'argument with spaces'],
                                    capture_output=True, text=True, check=True)
            args = result.stdout.splitlines()
            self.assertEqual(args[0], '-i')
            self.assertIn('HOME='+str(root/'work/home'), args)
            self.assertIn('PATH=/usr/bin:/bin', args)
            self.assertIn(str(root/'app/venv/bin/python'), args)
            self.assertEqual(args[-1], 'argument with spaces')
            self.assertIn('/usr/bin/sandbox-exec', args)


if __name__ == '__main__':
    unittest.main()
