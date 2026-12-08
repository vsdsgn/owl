import json
import tempfile
import unittest
from pathlib import Path

import workledger.native_continuation as mod


def _setup(tmp, files, history):
    ws = Path(tmp)
    inv = ws / mod.INVENTORY_FILE
    inv.write_text(json.dumps({'files': [{'path': p} for p in files]}), encoding='utf-8')
    (ws / 'OWL_HANDOFF_CONTEXT.json').write_text(json.dumps({'history': history}), encoding='utf-8')
    return ws


def _session(*user_msgs):
    return {'messages': [{'role': 'user', 'content': m} for m in user_msgs]}


class FocusGoalPriorityTests(unittest.TestCase):
    def test_explicit_goal_paths_suppress_stale_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _setup(tmp, ['src/a.py', 'tests/test_a.py', 'src/stale.py'],
                        [_session('work on src/stale.py')])
            got = mod.focus_files(ws, 'fix src/a.py and tests/test_a.py')
            self.assertEqual(got, ['src/a.py', 'tests/test_a.py'])

    def test_goal_order_preserved_and_deduplicated(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _setup(tmp, ['src/a.py', 'src/b.py'], [])
            got = mod.focus_files(ws, 'src/b.py then src/a.py then src/b.py')
            self.assertEqual(got, ['src/b.py', 'src/a.py'])

    def test_maximum_eight_from_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = [f'src/f{i}.py' for i in range(10)]
            ws = _setup(tmp, files, [])
            goal = ' '.join(files)
            self.assertEqual(mod.focus_files(ws, goal), files[:8])

    def test_fallback_to_latest_user_paths_when_goal_names_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _setup(tmp, ['src/a.py', 'src/b.py'],
                        [_session('old src/a.py'), _session('new src/b.py')])
            self.assertEqual(mod.focus_files(ws, 'no paths here'), ['src/a.py', 'src/b.py'])

    def test_excludes_owl_metadata_and_entrypoints_from_goal(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _setup(tmp, ['src/a.py', 'OWL_HANDOFF_CONTEXT.json'], [])
            got = mod.focus_files(ws, 'read OWL_HANDOFF_CONTEXT.json and src/a.py')
            self.assertEqual(got, ['src/a.py'])

    def test_paths_outside_inventory_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = _setup(tmp, ['src/a.py'], [])
            self.assertEqual(mod.focus_files(ws, 'edit src/outside.py'), [])


if __name__ == '__main__':
    unittest.main()
