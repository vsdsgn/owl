"""Offline process-level ChatGPT export audit/import/handoff tests."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class ChatGPTCliE2E(unittest.TestCase):
    def invoke(self, *args, success=True):
        result = subprocess.run([sys.executable, '-m', 'workledger.handoff_cli', *map(str, args)], capture_output=True, text=True)
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def fixture(self, root, *, multimodal=False):
        content = {'content_type': 'multimodal_text' if multimodal else 'text', 'parts': ['Hello']}
        export = [{'id':'test-id','title':'PRIVATE TITLE','current_node':'assistant','mapping':{
            'root':{'parent':None,'message':None},
            'user':{'parent':'root','message':{'author':{'role':'user'},'content':content}},
            'assistant':{'parent':'user','message':{'author':{'role':'assistant'},'content':{'content_type':'text','parts':['Response']}}},
            'unused':{'parent':'root','message':{'author':{'role':'user'},'content':{'content_type':'text','parts':['PRIVATE BRANCH']}}}
        }}]
        source = root / 'conversations.json'
        source.write_text(json.dumps(export), encoding='utf-8')
        return source

    def test_audit_import_text_and_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.fixture(root)
            audit = root / 'audit.json'
            self.invoke('audit-chatgpt', source, 'test-id', audit)
            report = json.loads(audit.read_text())
            self.assertEqual(report['unselected_message_nodes'], 1)
            self.assertFalse(report['entire_source_lossless'])
            self.assertNotIn('PRIVATE TITLE', audit.read_text())
            self.assertNotIn('PRIVATE BRANCH', audit.read_text())
            self.assertEqual(os.stat(audit).st_mode & 0o077, 0)
            archive = root / 'chat.owlpack'
            self.invoke('import-chatgpt', source, 'test-id', 'Continue this task', archive)
            self.invoke('inspect', archive)
            text = root / 'handoff.txt'
            self.invoke('text', archive, text)
            self.assertIn('Hello', text.read_text())
            self.assertIn('Response', text.read_text())
            self.assertNotIn('PRIVATE BRANCH', text.read_text())
            request = root / 'request.json'
            self.invoke('request', archive, 'openai', 'gpt-test', request)
            self.assertFalse(json.loads(request.read_text())['network_permitted'])
            self.invoke('audit-chatgpt', source, 'test-id', audit, success=False)
            self.invoke('import-chatgpt', source, 'test-id', 'Continue', archive, success=False)

    def test_multimodal_blocks_import_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.fixture(root, multimodal=True)
            audit = root / 'audit.json'
            self.invoke('audit-chatgpt', source, 'test-id', audit)
            self.assertFalse(json.loads(audit.read_text())['selected_text_importable'])
            archive = root / 'chat.owlpack'
            self.invoke('import-chatgpt', source, 'test-id', 'Continue', archive, success=False)
            self.assertFalse(archive.exists())

if __name__ == '__main__':
    unittest.main()
