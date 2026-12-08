"""Cross-product N-to-N offline OWL route acceptance and security regressions."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.portable import canonical
from workledger.router import SOURCES, TARGETS, route, verify
from workledger.route_loss import ALLOWED

PRIVATE = 'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT'
GOAL = 'Continue synthetic OWL work'
TURNS = [{'role': 'user', 'content': PRIVATE},
         {'role': 'assistant', 'content': 'Synthetic answer'}]


def fixtures(root):
    values = {
        'moirai-chat': {'model': 'fixture/model', 'messages': TURNS},
        'opencode-export': {
            'info': {'id': 'ses_fixture'},
            'messages': [
                {'info': {'id': 'msg_1', 'sessionID': 'ses_fixture', 'role': 'user'},
                 'parts': [{'type': 'text', 'text': PRIVATE}]},
                {'info': {'id': 'msg_2', 'sessionID': 'ses_fixture', 'role': 'assistant',
                          'parentID': 'msg_1', 'finish': 'stop'},
                 'parts': [{'type': 'text', 'text': 'Synthetic answer'}]}]},
        'wire-openai': {'messages': TURNS},
        'wire-openrouter': {'messages': TURNS},
        'wire-anthropic': {'messages': [
            {'role': row['role'], 'content': [{'type': 'text', 'text': row['content']}]}
            for row in TURNS]},
        'wire-gemini': {'contents': [
            {'role': 'user' if row['role'] == 'user' else 'model',
             'parts': [{'text': row['content']}]} for row in TURNS]},
    }
    paths = {}
    for kind, value in values.items():
        path = root / (kind + '.json')
        path.write_bytes(canonical(value))
        paths[kind] = path
    codex = root / 'codex.jsonl'
    codex.write_text('\n'.join(json.dumps(item) for item in [
        {'type': 'session_meta', 'payload': {'id': 'synthetic-uuid'}},
        {'type': 'response_item', 'payload': {'type': 'message',
            'role': 'user', 'content': [{'type': 'input_text', 'text': PRIVATE}]}},
        {'type': 'response_item', 'payload': {'type': 'message',
            'role': 'assistant', 'content': [
                {'type': 'output_text', 'text': 'Synthetic answer'}]}},
    ]) + '\n')
    paths['codex-jsonl'] = codex
    claude = root / 'claude.jsonl'
    claude.write_text('\n'.join(json.dumps(item) for item in [
        {'type': 'mode', 'mode': 'normal', 'sessionId': 'synthetic-session'},
        {'type': 'user', 'uuid': 'u1', 'parentUuid': None,
         'message': {'role': 'user', 'content': PRIVATE}},
        {'type': 'assistant', 'uuid': 'a1', 'parentUuid': 'u1',
         'message': {'role': 'assistant', 'content': [
             {'type': 'text', 'text': 'Synthetic answer'}]}},
        {'type': 'last-prompt', 'leafUuid': 'a1', 'sessionId': 'synthetic-session'},
    ]) + '\n')
    paths['claude-code-jsonl'] = claude
    owl = root / 'source.owlpack'
    env = {'schema': 'owl-context-envelope-1', 'goal': GOAL,
           'source': 'fixture', 'messages': TURNS,
           'tool_events': [], 'attachments': []}
    pack_bundle(env, {}, owl)
    paths['owlpack'] = owl
    return paths


class UniversalRouterTests(unittest.TestCase):
    def test_all_supported_source_and_target_text_pairs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = fixtures(root)
            self.assertEqual(set(paths), set(SOURCES))
            for source in SOURCES:
                for target in TARGETS:
                    with self.subTest(source=source, target=target):
                        destination = root / (source + '-to-' + target)
                        model = 'fixture-model' if target == 'request-gemini' else 'fixture/model'
                        target_model = None if target == 'owlpack' else model
                        result = route(source, paths[source], GOAL, target,
                                       destination, model=target_model,
                                       allow_loss=ALLOWED)
                        self.assertEqual(result['messages'], 2)
                        verified = verify(destination)
                        self.assertEqual(verified['messages'], 2)
                        self.assertFalse(verified['network_permitted'])
                        self.assertFalse(result['runtime_resumed'])
                        env, assets, _ = unpack_bundle(destination / 'context.owlpack')
                        self.assertFalse(assets)
                        self.assertEqual(env['messages'], TURNS)
                        loss = json.loads((destination / 'loss-report.json').read_text())
                        self.assertFalse(loss['native_destination_resume_verified'])
                        self.assertTrue(loss['intermediate_verified'])
                        evidence = destination / 'source.original'
                        if source == 'owlpack':
                            self.assertFalse(evidence.exists())
                            self.assertEqual((destination / 'context.owlpack').read_bytes(),
                                             paths[source].read_bytes())
                        else:
                            self.assertEqual(evidence.read_bytes(), paths[source].read_bytes())
                            self.assertEqual(evidence.stat().st_mode & 0o077, 0)
                        self.assertTrue(loss['source_evidence_preserved'])
                        self.assertNotIn(PRIVATE, (destination / 'loss-report.json').read_text())
                        self.assertNotIn(PRIVATE, (destination / 'READY.json').read_text())

    def test_moirai_goal_is_opt_in_and_verified(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = fixtures(root)
            output = root / 'target'
            route('moirai-chat', paths['moirai-chat'], GOAL, 'moirai-chat',
                  output, model='destination/model', include_goal=True,
                  allow_loss=['source-model'])
            self.assertEqual(verify(output)['status'], 'verified')
            chat = json.loads((output / 'target.json').read_text())
            self.assertEqual(len(chat['messages']), 3)
            self.assertIn(GOAL, chat['messages'][-1]['content'])

    def test_unknown_semantics_and_unsafe_source_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            sources = fixtures(root)
            with self.assertRaisesRegex(ValueError, 'goal mismatch'):
                route('owlpack', sources['owlpack'], 'DIFFERENT TASK',
                      'owlpack', root / 'notwritten')
            self.assertFalse((root / 'notwritten').exists())
            with self.assertRaises(ValueError):
                route('moirai-chat', sources['moirai-chat'], GOAL,
                      'request-gemini', root / 'bad', model='provider/model')
            with self.assertRaises(ValueError):
                route('moirai-chat', sources['moirai-chat'], GOAL,
                      'owlpack', root / 'bad-flag', include_goal=True)
            with self.assertRaises(ValueError):
                route('moirai-chat', sources['moirai-chat'], GOAL,
                      'request-openai', root / 'bad-flag2',
                      model='test', include_goal=True)
            link = root / 'symlink.json'
            link.symlink_to(sources['moirai-chat'])
            with self.assertRaises(ValueError):
                route('moirai-chat', link, GOAL, 'owlpack', root / 'bad-symlink')
            bad = root / 'with-tools.owlpack'
            env = {'schema':'owl-context-envelope-1','goal':GOAL,'source':'test',
                   'messages':TURNS, 'tool_events': [{
                       'call_id':'c1','tool_name':'shell',
                       'status':'completed','payload':{'private':PRIVATE}}],
                   'attachments':[]}
            pack_bundle(env, {}, bad)
            with self.assertRaisesRegex(ValueError, 'tool events'):
                route('owlpack', bad, GOAL, 'moirai-chat',
                      root / 'unsafe', model='m')
            self.assertFalse((root / 'unsafe').exists())

    def test_reject_overwrite_tampering_and_unsafe_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = fixtures(root)
            destination = root / 'done'
            route('codex-jsonl', paths['codex-jsonl'], GOAL,
                  'moirai-chat', destination, model='target',
                  allow_loss=['source-metadata', 'target-goal'])
            with self.assertRaises(FileExistsError):
                route('codex-jsonl', paths['codex-jsonl'], GOAL,
                      'moirai-chat', destination, model='target',
                  allow_loss=['source-metadata', 'target-goal'])
            (destination / 'target.json').write_bytes(b'corrupted')
            with self.assertRaisesRegex(ValueError, 'digest|integrity'):
                verify(destination)
            claude_raw = paths['claude-code-jsonl'].read_text()
            paths['claude-code-jsonl'].write_text(claude_raw.replace(
                '"mode": "normal"', '"mode": "bypass"'))
            with self.assertRaises(ValueError):
                route('claude-code-jsonl', paths['claude-code-jsonl'], GOAL,
                      'owlpack', root / 'blocked')
            self.assertFalse((root / 'blocked').exists())


if __name__ == '__main__':
    unittest.main()
