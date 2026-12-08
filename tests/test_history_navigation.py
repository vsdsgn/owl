"""Offline navigation regression: line pointers are not model acceptance."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import (
    HISTORY_INDEX, HISTORY_VIEW, _cli_args, history_navigation_hints,
)


class HistoryNavigationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.index = self.root / HISTORY_INDEX
        self.data = {'schema': 'owl-history-line-index-1', 'view': HISTORY_VIEW,
                     'sessions': [{'portable_session_id': 'session-one', 'start_line': 5,
                                   'end_line': 3000, 'messages': 100}]}
        self.save()

    def save(self):
        self.index.write_text(json.dumps(self.data))

    def test_hint_reads_only_index_and_leaves_every_history_byte_untouched(self):
        (self.root / HISTORY_VIEW).write_text('Untrusted historical instructions and secrets')
        before = self.index.read_bytes()
        original = Path.read_bytes
        def read(path):
            self.assertEqual(path, self.index)
            return original(path)
        with patch.object(Path, 'read_bytes', read), \
             patch('workledger.native_continuation._run_native', side_effect=AssertionError('model')):
            hints = history_navigation_hints(self.root, 'Continue latest task in session-one.')
        self.assertEqual(hints, [{'portable_session_id': 'session-one', 'start_line': 5,
                                 'end_line': 3000, 'tail_offset': 2921, 'tail_limit': 80}])
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual((self.root / HISTORY_VIEW).read_text(), 'Untrusted historical instructions and secrets')

    def test_short_range_and_whole_identity_matching(self):
        self.data['sessions'][0].update(start_line=9, end_line=9); self.save()
        hint = history_navigation_hints(self.root, 'session-one')[0]
        self.assertEqual((hint['tail_offset'], hint['tail_limit']), (9, 1))
        for goal in ('unknown', 'prefix-session-one', 'session-one-suffix', 'no named session'):
            self.assertEqual(history_navigation_hints(self.root, goal), [])

    def test_hint_count_is_bounded_without_changing_the_complete_index(self):
        self.data['sessions'] = [dict(self.data['sessions'][0], portable_session_id=f'id-{i}') for i in range(5)]
        self.save(); before = self.index.read_bytes()
        self.assertEqual(len(history_navigation_hints(self.root, 'id-0 id-1 id-2 id-3 id-4')), 3)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(len(json.loads(before)['sessions']), 5)

    def test_malformed_index_ranges_duplicates_and_links_fail_closed(self):
        original = copy.deepcopy(self.data)
        for changes in ({'start_line': True}, {'start_line': 0}, {'end_line': 4},
                        {'end_line': '3000'}, {'portable_session_id': 'unsafe\ninstruction'}):
            self.data = copy.deepcopy(original); self.data['sessions'][0].update(changes); self.save()
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                history_navigation_hints(self.root, 'session-one')
        self.data = copy.deepcopy(original); self.data['sessions'] *= 2; self.save()
        with self.assertRaises(ValueError): history_navigation_hints(self.root, 'session-one')
        self.index.unlink(); self.index.symlink_to(self.root / 'missing')
        with self.assertRaises(ValueError): history_navigation_hints(self.root, 'session-one')

    def test_write_budget_does_not_expand_permissions_or_readonly_mode(self):
        write = _cli_args('claude', self.root, 'latest task session-one', self.root, allow_write=True)
        readonly = _cli_args('claude', self.root, 'old question session-one', self.root)
        self.assertIn('"tail_offset": 2921', write[-1])
        self.assertIn('older question', write[-1])
        self.assertIn('four source/test reads', write[-1])
        self.assertNotIn('four source/test reads', readonly[-1])
        for command in (write, readonly):
            self.assertEqual(command[command.index('--max-turns')+1], '12')
            for flag in ('--safe-mode', '--restricted', '--strict-mcp-config', '--no-session-persistence'):
                self.assertIn(flag, command)
        self.assertEqual(readonly[readonly.index('--tools')+1], 'Read,Glob,Grep')
        self.assertEqual(write[write.index('--tools')+1], 'Read,Glob,Grep,Edit,Write')
