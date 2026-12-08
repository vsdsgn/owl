"""Offline batch ChatGPT migration checks with fabricated conversations."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from workledger.assets import unpack_bundle
from workledger.chatgpt_stream import iter_conversations
from workledger.chatgpt_batch import import_batch, verify_batch
from workledger.portable import digest

CLI = [sys.executable, '-m', 'workledger.handoff_cli', 'batch-chatgpt']
SECRET = 'SYNTHETIC_PRIVATE_TRANSCRIPT_SENTINEL'


def record(identifier, *, content=None, hidden=False, title='Synthetic title'):
    message = {'author': {'role': 'user'}, 'content': {
        'content_type': 'text', 'parts': [content if content is not None else SECRET]}}
    if hidden:
        message['metadata'] = {'is_visually_hidden_from_conversation': True}
    return {'id': identifier, 'title': title, 'current_node': 'n',
            'mapping': {'n': {'parent': None, 'message': message}}}


def write(root, records):
    path = root / 'conversations.json'
    path.write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
    return path


class StreamingReaderTests(unittest.TestCase):
    def test_across_all_chunk_boundaries_and_escaped_strings(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            records = [record('one', content='hello \\" escape } [ ä 漢字'),
                       record('two', content='second'), record('three')]
            source = write(root, records)
            for chunk in (1, 2, 3, 7, 11, 64, 65536):
                with self.subTest(chunk=chunk):
                    self.assertEqual(list(iter_conversations(source, chunk_chars=chunk)), records)

    def test_bad_top_level_duplicate_key_and_truncated_arrays_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'source.json'
            invalid = ('{}', '[{}] garbage', '[{},]', '[{"id":"one","id":"two"}]', '[{"id":"one"}', '[] trailing')
            for text in invalid:
                with self.subTest(text=text):
                    source.write_text(text)
                    with self.assertRaises(ValueError):
                        list(iter_conversations(source, chunk_chars=3))

    def test_oversized_individual_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('big', title='x' * 120)])
            with patch('workledger.chatgpt_stream.MAX_CONVERSATION_CHARS', 80):
                with self.assertRaisesRegex(ValueError, 'exceeds'):
                    list(iter_conversations(source, chunk_chars=4))


class BatchImportTests(unittest.TestCase):
    def test_official_conversation_id_alias_in_streaming_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            official = record("official")
            official["conversation_id"] = official.pop("id")
            conflict = record("different")
            conflict["conversation_id"] = "conflicting"
            source = write(root, [official, conflict])
            result = import_batch(source, root / "export")
            self.assertEqual(result["imported_count"], 1)
            self.assertEqual(result["skipped_count"], 1)
            archive, assets, _ = unpack_bundle(
                root / "export" / "000001.owlpack")
            self.assertEqual(archive["messages"][0]["content"], SECRET)
            self.assertEqual(assets, {})
            summary = json.loads(
                (root / "export" / "loss-report.json").read_text())
            self.assertEqual(summary["items"][1]["reason"],
                             "missing_or_duplicate_id")

    def test_imports_supported_and_reports_hidden_multimodal_and_duplicate(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [
                record('first'), record('second', hidden=True),
                record('third', content='another supported turn'), record('first'),
                {'id':'bad-no-mapping', 'title':'test'},
            ])
            output = root / 'owl-out'
            result = subprocess.run(CLI + [str(source), str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), json.dumps({
                'conversation_count':5, 'imported_count':2, 'network_permitted':False, 'skipped_count':3, 'source_file_count':1}, sort_keys=True))
            ready = json.loads((output / 'READY.json').read_text())
            summary_bytes = (output / 'loss-report.json').read_bytes()
            report = json.loads(summary_bytes)
            self.assertEqual(ready['report_sha256'], digest(summary_bytes))
            self.assertEqual([x['status'] for x in report['items']], ['imported', 'skipped', 'imported', 'skipped', 'skipped'])
            self.assertFalse(report['entire_source_lossless'])
            self.assertNotIn(SECRET, summary_bytes.decode())
            self.assertNotIn('first', summary_bytes.decode())
            self.assertNotIn('Synthetic title', result.stdout)
            for f in output.iterdir():
                self.assertEqual(f.stat().st_mode & 0o077, 0)
            first, assets, _ = unpack_bundle(output / '000001.owlpack')
            self.assertEqual(first['messages'][0]['content'], SECRET)
            self.assertEqual(assets, {})
            self.assertFalse((output / '000002.owlpack').exists())
            self.assertTrue((output / '000003.owlpack').exists())

    def test_batch_verifier_detects_mutations_and_incomplete_transfers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('first'), record('hidden', hidden=True), record('third')])
            output = root / 'transfer'
            import_batch(source, output)
            verified = verify_batch(output)
            self.assertEqual(verified['status'], 'verified')
            self.assertEqual(verified['imported_count'], 2)
            self.assertEqual(verified['skipped_count'], 1)
            self.assertFalse(verified['authenticity_verified'])
            bundle = output / '000001.owlpack'
            original = bundle.read_bytes()
            bundle.write_bytes(original + b'corruption')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                verify_batch(output)
            bundle.write_bytes(original)
            self.assertEqual(verify_batch(output)['imported_count'], 2)
            marker = output / 'READY.json'
            marker.rename(output / 'NOT-READY.json')
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                verify_batch(output)

    def test_verifier_rejects_extra_missing_and_symlink_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            self.assertEqual(verify_batch(output)['imported_count'], 1)
            extra = output / 'untracked.txt'
            extra.write_text('ignore me? no')
            with self.assertRaisesRegex(ValueError, 'unexpected or missing'):
                verify_batch(output)
            extra.unlink()
            bundle = output / '000001.owlpack'
            saved = output / 'saved'
            bundle.rename(saved)
            bundle.symlink_to(saved)
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                verify_batch(output)
            bundle.unlink()
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                verify_batch(output)

    def test_verifier_rejects_tampered_report_and_count(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            report = output / 'loss-report.json'
            original = report.read_bytes()
            report.write_bytes(original + b' ')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                verify_batch(output)
            report.write_bytes(original)
            marker = output / 'READY.json'
            ready = json.loads(marker.read_text())
            ready['imported_count'] += 1
            marker.write_text(json.dumps(ready))
            with self.assertRaisesRegex(ValueError, 'count mismatch'):
                verify_batch(output)

    def test_ready_marker_rejects_network_permission_and_unexpected_keys(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            marker = output / 'READY.json'
            baseline = marker.read_bytes()
            ready = json.loads(baseline)
            for change in ('enable-network', 'extra-field', 'missing-flag'):
                with self.subTest(change=change):
                    mutated = dict(ready)
                    if change == 'enable-network':
                        mutated['network_permitted'] = True
                    elif change == 'extra-field':
                        mutated['source_is_trusted'] = True
                    else:
                        mutated.pop('network_permitted')
                    marker.write_text(json.dumps(mutated))
                    with self.assertRaisesRegex(ValueError, 'invalid batch ready marker'):
                        verify_batch(output)
            marker.write_bytes(baseline)
            self.assertEqual(verify_batch(output)['status'], 'verified')

    def test_archive_size_is_checked_before_hashing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            archive = output / '000001.owlpack'
            self.assertGreater(archive.stat().st_size, 0)
            with patch('workledger.chatgpt_batch.MAX_ZIP_BYTES',
                       archive.stat().st_size - 1):
                with patch('workledger.chatgpt_batch._file_sha256',
                           side_effect=AssertionError('oversized archive hashed')):
                    with self.assertRaisesRegex(ValueError, 'size or type invalid'):
                        verify_batch(output)

    def test_batch_aggregate_budget_is_checked_before_hashing_last_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one'), record('two')]), output)
            first = output / '000001.owlpack'
            second = output / '000002.owlpack'
            threshold = first.stat().st_size + second.stat().st_size - 1
            from workledger.chatgpt_batch import _file_sha256
            hashed = []

            def tracked_hash(path):
                hashed.append(Path(path).name)
                return _file_sha256(path)

            with patch('workledger.chatgpt_batch.MAX_BATCH_BYTES', threshold):
                with patch('workledger.chatgpt_batch._file_sha256',
                           side_effect=tracked_hash):
                    with self.assertRaisesRegex(ValueError, 'aggregate budget'):
                        verify_batch(output)
            self.assertEqual(hashed, ['000001.owlpack'])
            self.assertEqual(verify_batch(output)['status'], 'verified')

    def test_multiple_numbered_shards_are_sorted_and_combined(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / 'official-export'
            src.mkdir()
            (src / 'user.json').write_text('{}')
            (src / 'conversations-004.json').write_text(json.dumps([record('last')]))
            (src / 'conversations-002.json').write_text(json.dumps([
                record('first'), record('skip', hidden=True)]))
            (src / 'conversations-003.json').write_text(json.dumps([record('next')]))
            output = root / 'batch'
            report = import_batch(src, output)
            self.assertEqual(report['source_file_count'], 3)
            self.assertEqual(report['conversation_count'], 4)
            self.assertEqual(report['imported_count'], 3)
            self.assertEqual(report['skipped_count'], 1)
            inventory = json.loads((output / 'loss-report.json').read_text())
            self.assertEqual([x['source_file_index'] for x in inventory['items']], [1, 1, 2, 3])
            self.assertEqual([x['archive'] for x in inventory['items']], [
                '000001.owlpack', None, '000003.owlpack', '000004.owlpack'])
            self.assertEqual(verify_batch(output)['imported_count'], 3)

    def test_source_directory_rejects_ambiguous_or_nonregular_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export'
            source.mkdir()
            (source / 'user.json').write_text('{}')
            output = root / 'batch'
            with self.assertRaisesRegex(ValueError, 'no recognized'):
                import_batch(source, output)
            (source / 'conversations-000.json').write_text(json.dumps([record('one')]))
            (source / 'conversations.json').write_text(json.dumps([record('two')]))
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                import_batch(source, output)
            (source / 'conversations.json').unlink()
            (source / 'conversations-0.json').write_text(json.dumps([record('three')]))
            with self.assertRaisesRegex(ValueError, 'duplicate numbered'):
                import_batch(source, output)
            (source / 'conversations-0.json').unlink()
            (source / 'conversations-000.json').unlink()
            (source / 'conversations-000.json').symlink_to(root / 'missing')
            with self.assertRaisesRegex(ValueError, 'nonregular'):
                import_batch(source, output)
            self.assertFalse(output.exists())

    def test_truncated_later_shard_cannot_publish_partial_batch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export'
            source.mkdir()
            (source / 'conversations-000.json').write_text(json.dumps([record('one')]))
            (source / 'conversations-001.json').write_text('[{"id":"truncated"},')
            output = root / 'batch'
            with self.assertRaises(ValueError):
                import_batch(source, output)
            self.assertFalse(output.exists())
            self.assertFalse(list(root.glob('.owl-chatgpt-batch-*')))

    def test_directory_with_single_conversations_json(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export'
            source.mkdir()
            (source / 'conversations.json').write_text(json.dumps([record('one')]))
            (source / 'user.json').write_text('{}')
            result = import_batch(source, root / 'batch')
            self.assertEqual(result['source_file_count'], 1)
            self.assertEqual(result['imported_count'], 1)
            self.assertEqual(verify_batch(root / 'batch')['imported_count'], 1)

    def test_missing_interior_shard_is_not_silently_accepted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / 'export'
            src.mkdir()
            (src / 'conversations-000.json').write_text(json.dumps([record('first')]))
            (src / 'conversations-002.json').write_text(json.dumps([record('last')]))
            output = root / 'batch'
            with self.assertRaisesRegex(ValueError, 'missing numbered conversation shard'):
                import_batch(src, output)
            self.assertFalse(output.exists())

    def test_duplicate_ids_across_shards_are_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export'
            source.mkdir()
            (source / 'conversations-000.json').write_text(json.dumps([record('same')]))
            (source / 'conversations-001.json').write_text(json.dumps([record('same')]))
            result = import_batch(source, root / 'batch')
            self.assertEqual(result['imported_count'], 1)
            self.assertEqual(result['skipped_count'], 1)
            entries = json.loads((root / 'batch' / 'loss-report.json').read_text())['items']
            self.assertEqual(entries[1]['reason'], 'missing_or_duplicate_id')

    def test_oversized_ready_marker_is_rejected_before_json_decode(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            (output / 'READY.json').write_bytes(b'x' * 4097)
            with self.assertRaisesRegex(ValueError, 'ready marker too large'):
                verify_batch(output)

    def test_verify_cli_reports_metadata_without_exposing_content(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            output = root / 'transfer'
            import_batch(write(root, [record('one')]), output)
            result = subprocess.run([sys.executable, '-m', 'workledger.handoff_cli',
                                     'verify-chatgpt-batch', str(output)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['status'], 'verified')
            self.assertEqual(report['conversation_count'], 1)
            self.assertFalse(report['authenticity_verified'])
            self.assertNotIn(SECRET, result.stdout + result.stderr)

    def test_opt_in_titles_and_ids_only_when_explicit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('sensitive-id', title='Secret synthetic name')])
            result = subprocess.run(CLI + [str(source), str(root / 'opted'),
                                            '--include-titles', '--include-ids'],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((root / 'opted' / 'loss-report.json').read_text())
            self.assertTrue(report['titles_included'])
            self.assertTrue(report['source_ids_included'])
            self.assertEqual(report['items'][0]['title'], 'Secret synthetic name')
            self.assertEqual(report['items'][0]['source_id'], 'sensitive-id')
            self.assertNotIn('Secret synthetic name', result.stdout)

    def test_existing_output_and_dangling_link_are_never_replaced(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('one')])
            directory = root / 'already-existing'
            directory.mkdir()
            marker = directory / 'sentinel'
            marker.write_text('keep')
            with self.assertRaises(FileExistsError):
                import_batch(source, directory)
            self.assertEqual(marker.read_text(), 'keep')
            dangling = root / 'dangling'
            dangling.symlink_to(root / 'missing')
            with self.assertRaises(FileExistsError):
                import_batch(source, dangling)
            self.assertTrue(dangling.is_symlink())
            self.assertFalse((root / 'missing').exists())
            self.assertFalse(list(root.glob('.owl-chatgpt-batch-*')))

    def test_truncated_input_must_not_publish_partial_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'source.json'
            raw = json.dumps(record('one'))
            source.write_text('[' + raw + ',')
            with self.assertRaises(ValueError):
                import_batch(source, root / 'destination')
            self.assertFalse((root / 'destination').exists())
            self.assertFalse(list(root.glob('.owl-chatgpt-batch-*')))

    def test_large_export_over_old_32_mib_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('large', title='a' * (33 * 1024 * 1024))])
            self.assertGreater(source.stat().st_size, 32 * 1024 * 1024)
            result = import_batch(source, root / 'finished')
            self.assertEqual(result['imported_count'], 1)
            self.assertTrue((root / 'finished' / 'READY.json').exists())
            self.assertLess((root / 'finished' / 'loss-report.json').stat().st_size, 2048)

    def test_output_bundle_limit_rejects_only_oversized_conversation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = write(root, [record('large-content', content='x' * (4 * 1024 * 1024)), record('small')])
            result = import_batch(source, root / 'finished')
            self.assertEqual(result['imported_count'], 1)
            self.assertEqual(result['skipped_count'], 1)
            report = json.loads((root / 'finished' / 'loss-report.json').read_text())
            self.assertEqual(report['items'][0]['reason'], 'unrepresentable_or_oversized_context')
            self.assertEqual(report['items'][1]['status'], 'imported')


if __name__ == '__main__':
    unittest.main()
