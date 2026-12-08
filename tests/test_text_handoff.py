"""Synthetic explicit-loss tool-evidence to text continuation tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from workledger.assets import pack_bundle, unpack_bundle
from workledger.portable import canonical, digest
from workledger.router import route, verify
from workledger.text_handoff import export_text_handoff, verify_text_handoff

GOAL='Continue the synthetic OWL route snapshot task'


def fixture():
    return {'schema':'owl-context-envelope-1','source':'claude-test',
        'goal':GOAL,'messages':[
            {'role':'user','content':'SYNTHETIC_PRIVATE_OWL_TASK'},
            {'role':'assistant','content':'SYNTHETIC_CLAUDE_COMPLETED_PATCH'}],
        'tool_events':[{'call_id':'synthetic-tool','tool_name':'Edit',
            'status':'completed','payload':{
                'input_sha256':digest(b'SYNTHETIC_INPUT'),
                'result_sha256':digest(b'SYNTHETIC_RESULT')}}],
        'attachments':[]}


class TextHandoffTests(unittest.TestCase):
    def test_loss_acknowledgement_and_downstream_route(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); src=root/'source.owlpack'; pack_bundle(fixture(),{},src)
            output=root/'new-private'
            with self.assertRaisesRegex(ValueError,'acknowledge-tool-loss'):
                export_text_handoff(src,output)
            self.assertFalse(output.exists())
            staged=export_text_handoff(src,output,acknowledge_tool_loss=True)
            self.assertEqual(staged['messages'],2)
            self.assertEqual(staged['tool_evidence_not_transferred'],1)
            checked=verify_text_handoff(output)
            self.assertEqual(checked['status'],'verified')
            projected,assets,_=unpack_bundle(output/'text.owlpack')
            self.assertEqual(projected['messages'],fixture()['messages'])
            self.assertFalse(projected['tool_events'])
            self.assertFalse(assets)
            self.assertEqual((output/'source.owlpack').read_bytes(),src.read_bytes())
            report=json.loads((output/'loss-report.json').read_text())
            self.assertFalse(report['filesystem_effects_transferred'])
            self.assertFalse(report['tool_arguments_replayed'])
            self.assertFalse(report['native_agent_state_transferred'])
            self.assertEqual(output.stat().st_mode & 0o077,0)
            self.assertTrue(all(x.stat().st_mode & 0o077 == 0 for x in output.iterdir()))
            with self.assertRaises(FileExistsError):
                export_text_handoff(src,output,acknowledge_tool_loss=True)
            route('owlpack',output/'text.owlpack',GOAL,'moirai-chat',root/'next',
                  model='synthetic-codex',include_goal=True)
            self.assertEqual(verify(root/'next')['messages'],2)
            chat=json.loads((root/'next'/'target.json').read_text())
            self.assertEqual(chat['messages'][:2],fixture()['messages'])
            self.assertEqual(len(chat['messages']),3)

    def test_resealed_tamper_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); src=root/'source.owlpack'; pack_bundle(fixture(),{},src)
            out=root/'dest';export_text_handoff(src,out,acknowledge_tool_loss=True)
            modified=fixture()
            modified['messages'][1]['content']='TAMPERED_OWL_ANSWER'
            new=root/'other.owlpack';pack_bundle(modified,{},new)
            (out/'source.owlpack').write_bytes(new.read_bytes())
            report_file=out/'loss-report.json'
            report=json.loads(report_file.read_text())
            report['source_owlpack_sha256']=digest(new.read_bytes())
            report_file.write_bytes(canonical(report))
            ready_file=out/'READY.json';ready=json.loads(ready_file.read_text())
            ready['files']['source.owlpack']=digest(new.read_bytes())
            ready['files']['loss-report.json']=digest(report_file.read_bytes())
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError,'text messages or source metadata mismatch'):
                verify_text_handoff(out)

    def test_unfinished_tools_and_attachments_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            incomplete=fixture();incomplete['tool_events'][0]['status']='requested'
            src=root/'unfinished.owlpack';pack_bundle(incomplete,{},src)
            with self.assertRaisesRegex(ValueError,'unfinished tool state'):
                export_text_handoff(src,root/'out',acknowledge_tool_loss=True)
            with_media=fixture()
            media_sha = digest(b'fake')
            with_media['attachments']=[{
                'uri':'owl-asset:sha256:'+media_sha,
                'sha256':media_sha,'media_type':'image/png'}]
            media=root/'media.owlpack'
            pack_bundle(with_media,{media_sha:b'fake'},media)
            with self.assertRaisesRegex(ValueError,'refuses attachments'):
                export_text_handoff(media,root/'media-out',acknowledge_tool_loss=True)

    def test_cli_import_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);src=root/'original.owlpack';pack_bundle(fixture(),{},src)
            out=root/'new-out';cli=[sys.executable,'-m','workledger.route_cli']
            result=subprocess.run(cli+['project-owl-text',str(src),str(out),
                                   '--acknowledge-tool-loss'],
                                  check=True,text=True,capture_output=True)
            self.assertEqual(json.loads(result.stdout)['tool_evidence_not_transferred'],1)
            result=subprocess.run(cli+['verify-owl-text',str(out)],
                                  check=True,text=True,capture_output=True)
            self.assertEqual(json.loads(result.stdout)['status'],'verified')


if __name__ == '__main__':
    unittest.main()
