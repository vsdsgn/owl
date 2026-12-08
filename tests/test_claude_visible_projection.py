"""Strict, explicitly acknowledged REAL Claude Code visible projection tests.

All checked-in fixtures are synthetic. Real user/session JSONL is never
committed; an independent live file was verified privately on personal VPS.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from tests.test_native_export import create_handoff
from workledger.assets import unpack_bundle
from workledger.claude_visible_projection import (
    _analyze, _read_source, export_claude_visible, verify_claude_visible)
from workledger.portable import canonical, digest


def messages_for_route(route_dir):
    return json.loads((route_dir/'target.json').read_text())['messages']


def native_fixture(messages, *, session=None, with_tools=True):
    session = session or str(uuid4())
    records = []
    parent = None

    def add(role, content, **overrides):
        nonlocal parent
        current = str(uuid4())
        row = {
            'type':role, 'sessionId':session, 'uuid':current,
            'parentUuid':parent,
            'message':{'role':role, 'content':content}
        }
        row.update(overrides)
        parent = current
        records.append(row)

    for msg in messages:
        add(msg['role'],msg['content'])
    if with_tools:
        add('assistant',[
            {'type':'thinking','thinking':'SYNTHETIC_REASONING_DO_NOT_EXPORT'},
            {'type':'tool_use','id':'tool_synthetic_001','name':'Read',
             'input':{'file_path':'/synthetic-only/fake.py'}}
        ])
        add('user',[{'type':'tool_result',
                     'tool_use_id':'tool_synthetic_001',
                     'content':'SYNTHETIC_TOOL_RESULT'}])
    add('assistant','SYNTHETIC_CLAUDE_NEW_ANSWER')
    records[-1]['message']['stop_reason']='end_turn'
    return records


def write_records(path, records):
    path.write_bytes(b''.join(canonical(row)+b'\n' for row in records))
    path.chmod(0o600)
    return path


class ClaudeVisibleProjectionTests(unittest.TestCase):
    def test_realistic_native_jsonl_route_prefix_and_tool_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route = create_handoff(root)
            goal = unpack_bundle(route/'context.owlpack')[0]['goal']
            original = messages_for_route(route)
            source = write_records(root/'session.jsonl',native_fixture(original))
            out = root/'projection'
            with self.assertRaisesRegex(ValueError,'acknowledge-loss'):
                export_claude_visible(source,goal,out)
            with self.assertRaisesRegex(ValueError,'acknowledge-plaintext'):
                export_claude_visible(source,goal,out,acknowledge_loss=True)
            self.assertFalse(out.exists())

            exported = export_claude_visible(
                source,goal,out,acknowledge_loss=True,
                acknowledge_plaintext=True,verified_route_directory=route)
            self.assertEqual(exported['source_prefix_verified'],3)
            self.assertEqual(exported['hashed_tool_events'],1)
            self.assertFalse(exported['native_state_lossless'])
            checked = verify_claude_visible(out)
            self.assertEqual(checked['messages'],4)
            self.assertEqual(checked['source_prefix_verified'],3)
            self.assertEqual(checked['hashed_tool_events'],1)

            package, assets, _=unpack_bundle(out/'context.owlpack')
            self.assertEqual(package['messages'][:3],original)
            self.assertEqual(package['messages'][-1]['content'],'SYNTHETIC_CLAUDE_NEW_ANSWER')
            self.assertNotIn('SYNTHETIC_REASONING_DO_NOT_EXPORT',
                             json.dumps(package))
            self.assertNotIn('SYNTHETIC_TOOL_RESULT',json.dumps(package))
            self.assertEqual(assets,{})
            self.assertEqual(package['tool_events'][0]['status'],'completed')
            self.assertEqual(len(package['tool_events'][0]['payload']['result_sha256']),64)
            receipt=json.loads((out/'loss-report.json').read_text())
            self.assertTrue(receipt['original_route_present'])
            self.assertTrue(receipt['original_native_session_plaintext'])
            self.assertFalse(receipt['source_authenticity_cryptographically_proven'])
            self.assertFalse(receipt['tool_replay_permitted'])
            self.assertEqual(receipt['omitted_counts']['hidden-thinking-block'],1)
            self.assertEqual(out.stat().st_mode & 0o077,0)
            self.assertTrue(all(f.stat().st_mode & 0o077 == 0 for f in out.iterdir()))
            with self.assertRaises(FileExistsError):
                export_claude_visible(source,goal,out,acknowledge_loss=True,
                                      acknowledge_plaintext=True)

    def test_package_detects_tamper_even_with_ready_hash_resealed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            route=create_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            source=write_records(root/'session.jsonl',
                                 native_fixture(messages_for_route(route)))
            out=root/'projected'
            export_claude_visible(source,goal,out,
                                 acknowledge_loss=True,acknowledge_plaintext=True,
                                 verified_route_directory=route)
            self.assertEqual(verify_claude_visible(out)['status'],'verified')
            session = out/'source.original.jsonl'
            session.write_bytes(session.read_bytes().replace(
                b'SYNTHETIC_CLAUDE_NEW_ANSWER',b'SYNTHETIC_CLAUDE_TAMPERED_01'))
            # An attacker able to re-seal a SHA cannot forge an archive
            # that still independently matches the unchanged OWL projection.
            receipt_file=out/'loss-report.json'
            report=json.loads(receipt_file.read_text())
            report['original_sha256']=digest(session.read_bytes())
            receipt_file.write_bytes(canonical(report))
            ready_file=out/'READY.json'
            ready=json.loads(ready_file.read_text())
            ready['files']['source.original.jsonl']=digest(session.read_bytes())
            ready['files']['loss-report.json']=digest(receipt_file.read_bytes())
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError,
                                        'native source differs from visible OWL'):
                verify_claude_visible(out)

    def test_refuse_missing_uuid_mixed_session_orphan_and_branch(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            route=create_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            original=native_fixture(messages_for_route(route))
            corrupt=[]
            missing=json.loads(json.dumps(original))
            missing[1].pop('uuid')
            corrupt.append(missing)
            mixed=json.loads(json.dumps(original))
            mixed[-1]['sessionId']=str(uuid4())
            corrupt.append(mixed)
            broken_parent=json.loads(json.dumps(original))
            broken_parent[1]['parentUuid']=str(uuid4())
            corrupt.append(broken_parent)
            branch=json.loads(json.dumps(original))
            branch[-1]['isSidechain']=True
            corrupt.append(branch)
            orphan=json.loads(json.dumps(original))
            for row in orphan:
                for part in row['message']['content'] if isinstance(row['message']['content'],list) else []:
                    if part['type']=='tool_result':
                        part['tool_use_id']='missing-call'
            corrupt.append(orphan)
            unfinished=json.loads(json.dumps(original))
            unfinished[-1]['message']['stop_reason']='tool_use'
            corrupt.append(unfinished)
            expected=['missing UUID','mixed native sessions','unresolved native lineage',
                      'divergent','orphan','not terminally completed']
            for index,(rows,reason) in enumerate(zip(corrupt,expected)):
                with self.subTest(case=index):
                    src=write_records(root/f'case-{index}.jsonl',rows)
                    with self.assertRaisesRegex(ValueError,reason):
                        export_claude_visible(src,goal,root/f'no-output-{index}',
                                             acknowledge_loss=True,
                                             acknowledge_plaintext=True)

    def test_original_source_prefix_is_required_when_supplied(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            route=create_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            records=native_fixture(messages_for_route(route))
            records[0]['message']['content']='CHANGED_SOURCE_MESSAGE'
            src=write_records(root/'changed.jsonl',records)
            with self.assertRaisesRegex(ValueError,'lost or changed original'):
                export_claude_visible(src,goal,root/'bad-prefix',
                                      acknowledge_loss=True,
                                      acknowledge_plaintext=True,
                                      verified_route_directory=route)
            self.assertFalse((root/'bad-prefix').exists())

    def test_cli_import_and_verify_both_are_supported_without_route(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            route=create_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            src=write_records(root/'input.jsonl',
                              native_fixture(messages_for_route(route),
                                             with_tools=False))
            target=root/'cli-result'
            cli=[sys.executable,'-m','workledger.route_cli']
            p=subprocess.run(cli+['import-claude-visible',str(src),goal,
                         str(target),'--acknowledge-loss','--acknowledge-plaintext'],
                         check=True,capture_output=True,text=True)
            receipt=json.loads(p.stdout)
            self.assertEqual(receipt['source_prefix_verified'],0)
            q=subprocess.run(cli+['verify-claude-visible',str(target)],
                             check=True,capture_output=True,text=True)
            self.assertEqual(json.loads(q.stdout)['messages'],4)


if __name__ == '__main__':
    unittest.main()
