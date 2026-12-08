"""Reverse native metadata catalog, explicit selection and verified bulk migration."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from workledger.project_discovery import discover_projects
from workledger.library_migration import inventory_selected, migrate, verify_library
from workledger.public_cli import main
from workledger.quickstart import run_unified_migration
from workledger import native_session_auto

HAS_CRYPTO = importlib.util.find_spec('cryptography') is not None
SECRET = 'Local synthetic project discovery acceptance passphrase'


class ProjectDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-project-index-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.stores = self.root/'stores'; self.stores.mkdir()
        for name in ('codex', 'claude', 'gemini'): (self.stores/name).mkdir()
        self.alpha = self.project('one/Alpha')
        self.beta = self.project('two/Beta')
        self.config = self.root/'owl-config'
        env = patch.dict(os.environ, {'HOME': str(self.root/'home'),
                                    'OWL_CONFIG_HOME': str(self.config)}, clear=True)
        env.start(); self.addCleanup(env.stop)
        (self.root/'home').mkdir()
        stores = {name: self.stores/name for name in ('codex', 'claude', 'gemini')}
        stores.update(opencode=self.stores/'opencode/opencode.db', hermes=self.stores/'hermes/state.db')
        self.store_resolver = native_session_auto._stores
        native = patch('workledger.native_session_auto._stores', return_value=stores)
        native.start(); self.addCleanup(native.stop)

    def project(self, name):
        path = self.root/name; path.mkdir(parents=True)
        (path/'README.md').write_text('# Project')
        return path

    def jsonl(self, agent, path, name='session'):
        meta = ({'type': 'session_meta', 'payload': {'cwd': str(path)}} if agent == 'codex'
                else {'type': 'user', 'cwd': str(path), 'uuid': 'a', 'parentUuid': None,
                      'message': {'role': 'user', 'content': 'PRIVATE_DIALOGUE'}})
        file = self.stores/agent/(name+'.jsonl')
        rows = [meta]
        if agent == 'codex':
            rows.append({'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                         'content': [{'type': 'input_text', 'text': 'PRIVATE_DIALOGUE'}]}})
        file.write_text('\n'.join(json.dumps(row) for row in rows)+'\n')
        return file

    def sql(self, agent, paths):
        directory = self.stores/agent; directory.mkdir(exist_ok=True)
        file = directory/('opencode.db' if agent == 'opencode' else 'state.db')
        c = sqlite3.connect(file)
        if agent == 'opencode':
            c.execute('CREATE TABLE session(id TEXT, directory TEXT, parent_id TEXT, api_key TEXT)')
            c.executemany('INSERT INTO session VALUES(?,?,?,?)',
                          [(str(n), str(p), None, 'PRIVATE_AUTH_COLUMN') for n, p in enumerate(paths)])
        else:
            c.execute('CREATE TABLE sessions(id TEXT, cwd TEXT, archived INTEGER, system_prompt TEXT)')
            c.executemany('INSERT INTO sessions VALUES(?,?,?,?)',
                          [(str(n), str(p), 0, 'PRIVATE_SYSTEM_COLUMN') for n, p in enumerate(paths)])
        c.execute('CREATE TABLE messages(secret TEXT)')
        c.execute("INSERT INTO messages VALUES('PRIVATE_DIALOGUE_COLUMN')")
        c.commit(); c.close()
        return file

    def test_all_five_clients_deduplicate_existing_projects_without_exporting_text(self):
        files = [self.jsonl('codex', self.alpha), self.jsonl('claude', self.alpha),
                 self.sql('opencode', [self.alpha]), self.sql('hermes', [self.beta])]
        folder = self.stores/'gemini/project'; folder.mkdir()
        marker = folder/'.project_root'; marker.write_text(str(self.beta)); files.append(marker)
        (folder/'chats').mkdir(); (folder/'chats/private.json').write_text('do not read chat contents')
        before = {p: p.read_bytes() for p in files}
        original_open = Path.open
        def guarded(path, *args, **kwargs):
            if path.name == 'README.md' or 'chats' in path.parts:
                raise AssertionError('project or Gemini chat contents read')
            return original_open(path, *args, **kwargs)
        with patch.object(Path, 'open', guarded), \
             patch('subprocess.run', side_effect=AssertionError('native execution')):
            report = discover_projects()
        self.assertEqual(report['project_count'], 2)
        self.assertEqual(report['projects'][0]['clients'], ['claude', 'codex', 'opencode'])
        self.assertEqual(report['projects'][1]['clients'], ['gemini', 'hermes'])
        self.assertFalse(report['portability_verified'])
        self.assertFalse(report['history_exported'])
        for private in ('PRIVATE_DIALOGUE', 'PRIVATE_AUTH_COLUMN', 'PRIVATE_SYSTEM_COLUMN', 'PRIVATE_DIALOGUE_COLUMN'):
            self.assertNotIn(private, json.dumps(report))
        self.assertEqual({p: p.read_bytes() for p in files}, before)
        self.assertFalse(self.config.exists())

    def test_corrupt_provider_does_not_hide_other_client_projects(self):
        self.jsonl('codex', self.alpha)
        (self.stores/'opencode').mkdir()
        (self.stores/'opencode/opencode.db').write_text('PRIVATE_CORRUPT_STORE')
        report = discover_projects()
        self.assertEqual(report['project_count'], 1)
        self.assertTrue(any(i['client'] == 'opencode' for i in report['issues']))
        self.assertFalse(report['scan_complete'])
        self.assertNotIn('PRIVATE_CORRUPT_STORE', json.dumps(report))

    def test_database_views_cannot_read_credentials_as_project_bindings(self):
        path = self.stores/'hermes'; path.mkdir()
        c = sqlite3.connect(path/'state.db')
        c.execute('CREATE TABLE auth(id TEXT, cwd TEXT)')
        c.execute('INSERT INTO auth VALUES(?,?)', ('private', str(self.alpha)))
        c.execute('CREATE VIEW sessions AS SELECT id,cwd FROM auth'); c.commit(); c.close()
        report = discover_projects()
        self.assertEqual(report['project_count'], 0)
        self.assertTrue(any(i['code'] == 'UNREADABLE_OR_UNSUPPORTED_STORE' for i in report['issues']))

    def test_links_special_files_and_unsafe_bindings_are_not_catalog_sources(self):
        outside = self.root/'outside.jsonl'
        outside.write_text(json.dumps({'cwd': str(self.alpha)})+'\n')
        (self.stores/'claude/linked.jsonl').symlink_to(outside)
        os.link(outside, self.stores/'claude/hardlinked.jsonl')
        os.mkfifo(self.stores/'claude/special.jsonl')
        self.jsonl('codex', 'bad\nPRIVATE_PATH')
        self.assertEqual(discover_projects()['project_count'], 0)
        self.assertNotIn('PRIVATE_PATH', json.dumps(discover_projects()))

    def test_missing_relative_and_unrecognized_directories_are_not_project_candidates(self):
        self.jsonl('codex', self.root/'missing', 'missing')
        self.jsonl('codex', 'relative/project', 'relative')
        empty = self.root/'empty'; empty.mkdir()
        self.jsonl('codex', empty, 'empty')
        self.assertEqual(discover_projects()['projects'], [])

    def test_ambiguous_jsonl_and_archived_sql_rows_are_not_guessed(self):
        file = self.jsonl('claude', self.alpha)
        with file.open('a') as stream: stream.write(json.dumps({'cwd': str(self.beta)})+'\n')
        file = self.sql('hermes', [self.beta])
        c = sqlite3.connect(file); c.execute('UPDATE sessions SET archived=1'); c.commit(); c.close()
        report = discover_projects()
        self.assertEqual(report['project_count'], 0)
        self.assertEqual({i['code'] for i in report['issues']},
                         {'AMBIGUOUS_SESSION_BINDING', 'ARCHIVED_OR_BRANCHED_SESSION'})

    def test_gemini_hashes_are_not_reversed_or_guessed(self):
        (self.stores/'gemini'/('a'*64)).mkdir()
        report = discover_projects()
        self.assertEqual(report['project_count'], 0)
        self.assertIn('HASH_WITHOUT_PROJECT_BINDING', {i['code'] for i in report['issues']})

    def test_compressed_codex_is_reported_when_decoder_is_unavailable(self):
        (self.stores/'codex/session.jsonl.zst').write_bytes(b'unsupported compressed fixture')
        with patch('workledger.native_session_auto._zstd', None): report = discover_projects()
        self.assertIn('COMPRESSED_SESSION_UNSUPPORTED', {i['code'] for i in report['issues']})

    def test_byte_entry_project_and_sql_row_limits_are_reported(self):
        self.jsonl('codex', self.alpha)
        with patch('workledger.project_discovery.MAX_METADATA_BYTES', 3):
            report = discover_projects()
        self.assertFalse(report['scan_complete'])
        self.assertIn('METADATA_BYTE_LIMIT', {i['code'] for i in report['issues']})
        for n in range(3): (self.stores/'codex'/f'ignored-{n}').touch()
        with patch('workledger.project_discovery.MAX_ENTRIES', 2):
            report = discover_projects()
        self.assertIn('STORE_ENTRY_LIMIT', {i['code'] for i in report['issues']})
        self.sql('hermes', [self.alpha, self.beta])
        with patch('workledger.project_discovery.MAX_PROJECTS', 1):
            self.assertIn('PROJECT_LIMIT', {i['code'] for i in discover_projects()['issues']})
        with patch('workledger.project_discovery.MAX_FILES', 1):
            self.assertIn('SESSION_ROW_LIMIT', {i['code'] for i in discover_projects()['issues']})

    def test_public_cli_returns_metadata_json(self):
        self.jsonl('codex', self.alpha)
        output = io.StringIO()
        with patch('workledger.native_session_auto._stores', self.store_resolver), \
             contextlib.redirect_stdout(output):
            self.assertEqual(main(['projects', '--json', '--stores-root', str(self.stores)]), 0)
        self.assertEqual(json.loads(output.getvalue())['projects'][0]['path'], str(self.alpha))

    def test_selected_inventory_preserves_same_names_and_rejects_overlap_or_duplicates(self):
        other = self.project('three/Alpha')
        rows = inventory_selected([self.alpha, other])['projects']
        self.assertEqual(len({p['name'] for p in rows}), 2)
        self.assertTrue(all(p['name'].startswith('Alpha-') for p in rows))
        for paths in ([self.alpha, self.alpha], [self.alpha, self.project('one/Alpha/Nested')]):
            with self.assertRaises(ValueError): inventory_selected(paths)
        with self.assertRaisesRegex(ValueError, 'between 1 and 30'):
            inventory_selected([self.alpha]*31)

    def test_cancel_auto_selection_does_not_scan_project_files_or_create_output(self):
        self.jsonl('codex', self.alpha)
        answers = iter(['auto', 'q'])
        with patch('workledger.library_migration.scan_project', side_effect=AssertionError('project scan')):
            with self.assertRaisesRegex(ValueError, 'cancelled'):
                run_unified_migration(lambda p: next(answers), out=io.StringIO(), base=self.config)
        self.assertFalse(self.config.exists())

    def test_empty_catalog_gives_manual_source_guidance(self):
        with self.assertRaisesRegex(ValueError, 'local project directory source'):
            run_unified_migration(lambda p: 'auto', out=io.StringIO(), base=self.config)
        self.assertFalse(self.config.exists())

    def test_manual_source_does_not_implicitly_scan_client_catalogs(self):
        answers = iter(['1', str(self.alpha.parent), '2', 'no'])
        with patch('workledger.project_discovery.discover_projects', side_effect=AssertionError('implicit native scan')):
            with self.assertRaisesRegex(ValueError, 'no explicit confirmation'):
                run_unified_migration(lambda p: next(answers), out=io.StringIO(), base=self.config)
        self.assertFalse(self.config.exists())

    @unittest.skipUnless(HAS_CRYPTO, 'secure extra required')
    def test_auto_continuation_consumes_selected_verified_history_and_records_workspace(self):
        self.jsonl('claude', self.alpha); self.jsonl('codex', self.beta)
        answers = iter(['auto', '1', '4', 'YES', 'Continue the prior task', 'YES', 'no'])
        with patch('workledger.native_continuation.run', return_value={
                'status': 'NATIVE_CLI_MISSING', 'target': 'opencode', 'model_calls': 0}) as native_run:
            result = run_unified_migration(lambda p: next(answers), lambda p: SECRET,
                                           io.StringIO(), base=self.config, continue_after=True)
        native_run.assert_called_once()
        transfer = Path(result['destination'])
        context = json.loads((transfer/'continuation/run/workspace/OWL_HANDOFF_CONTEXT.json').read_text())
        self.assertEqual(context['history'][0]['messages'][0]['content'], 'PRIVATE_DIALOGUE')
        self.assertFalse((transfer/'projects/backups/Beta.owlsealed').exists())
        self.assertIn(str(transfer/'continuation/run/workspace'), Path(result['report']).read_text())
        self.assertFalse(result['native_model_call_attempted'])

    @unittest.skipUnless(HAS_CRYPTO, 'secure extra required')
    def test_wizard_transfers_only_selected_project_from_separate_parent(self):
        self.jsonl('claude', self.alpha); self.jsonl('codex', self.beta)
        answers = iter(['auto', '1', '2', 'YES']); output = io.StringIO()
        result = run_unified_migration(lambda p: next(answers), lambda p: SECRET, output, base=self.config)
        transfer = Path(result['destination'])
        self.assertEqual(result['outcomes']['local_projects']['projects'], 1)
        self.assertTrue((transfer/'projects/backups/Alpha.owlsealed').exists())
        self.assertFalse((transfer/'projects/backups/Beta.owlsealed').exists())
        self.assertIn('PRIVATE_DIALOGUE', (transfer/'projects/recipients/Alpha/codex/project/OWL_PROJECT_HISTORY.json').read_text())
        self.assertNotIn('PRIVATE_DIALOGUE', output.getvalue())
        self.assertTrue((self.alpha/'README.md').exists())

    @unittest.skipUnless(HAS_CRYPTO, 'secure extra required')
    def test_cross_parent_same_name_bulk_has_two_independently_verified_backups(self):
        other = self.project('three/Alpha')
        target = self.root/'out'
        result = migrate(None, target, ['codex'], 'Continue', SECRET, project_paths=[self.alpha, other],
                         approve_destinations=True, acknowledge_private_history=True,
                         acknowledge_multi_recipient_disclosure=True)
        self.assertEqual(result['project_count'], 2)
        self.assertEqual(verify_library(target, SECRET)['recipient_workspaces'], 2)
        self.assertEqual(len(list((target/'backups').glob('*.owlsealed'))), 2)

    @unittest.skipUnless(HAS_CRYPTO, 'secure extra required')
    def test_cloud_and_auto_projects_can_share_a_batch(self):
        from workledger.connect_manager import add_export
        self.jsonl('codex', self.alpha)
        cloud = self.root/'cloud.zip'
        with zipfile.ZipFile(cloud, 'w') as archive:
            archive.writestr('conversations.json', json.dumps([{'conversation_id': 'one', 'mapping': {
                'u': {'parent': None, 'message': {'author': {'role': 'user'}, 'content': {'parts': ['Cloud fixture']}}}}, 'current_node': 'u'}]))
        add_export('chatgpt-web', cloud, self.config)
        answers = iter(['1,auto', '1', '2', 'YES'])
        result = run_unified_migration(lambda p: next(answers), lambda p: SECRET, io.StringIO(), base=self.config)
        self.assertEqual(result['source_categories'], 2)
        self.assertEqual(result['recipient_contexts_verified'], 2)

    def test_output_inside_selected_project_is_rejected_before_directory_creation(self):
        self.jsonl('codex', self.alpha)
        answers = iter(['auto', '1', '2', 'YES'])
        with self.assertRaisesRegex(ValueError, 'outside selected source'):
            run_unified_migration(lambda p: next(answers), lambda p: self.fail('passphrase requested'),
                                  io.StringIO(), base=self.alpha/'config')
        self.assertFalse((self.alpha/'config').exists())
