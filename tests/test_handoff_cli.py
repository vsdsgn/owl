"""Synthetic offline standalone handoff acceptance."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

class HandoffCliTest(unittest.TestCase):
    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-m', 'workledger.handoff_cli', *map(str, args)], capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def test_offline_roundtrip_and_provider_request(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'context.json'
            envelope = {'schema':'owl-context-envelope-1','goal':'Continue test','source':'fixture','messages':[{'role':'user','content':'Hello'}],'tool_events':[],'attachments':[]}
            source.write_text(json.dumps(envelope))
            archive = root / 'test.owlpack'
            self.run_cli('pack', source, archive)
            self.run_cli('inspect', archive)
            output = root / 'handoff.txt'
            self.run_cli('text', archive, output)
            self.assertIn('Continue test', output.read_text())
            request = root / 'request.json'
            self.run_cli('request', archive, 'anthropic', 'claude-test', request)
            self.assertFalse(json.loads(request.read_text())['network_permitted'])
            self.run_cli('pack', source, archive, ok=False)

    def test_tool_events_refused_for_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'context.json'
            envelope = {'schema':'owl-context-envelope-1','goal':'Continue test','source':'fixture','messages':[{'role':'user','content':'Hello'}],'tool_events':[{'call_id':'1','tool_name':'noop','status':'completed','payload':{}}],'attachments':[]}
            source.write_text(json.dumps(envelope))
            archive = root / 'test.owlpack'
            self.run_cli('pack', source, archive)
            output = root / 'handoff.txt'
            self.run_cli('text', archive, output, ok=False)
            self.assertFalse(output.exists())

class ChatGPTImportCliTest(unittest.TestCase):
    def test_import_and_inspect(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'conversations.json'
            source.write_text(json.dumps([{'id':'c1','current_node':'n1','mapping':{'n1':{'parent':None,'message':{'author':{'role':'user'},'content':{'content_type':'text','parts':['Hello']}}}}}]))
            archive = root / 'chat.owlpack'
            command = [sys.executable, '-m', 'workledger.handoff_cli']
            result = subprocess.run(command + ['import-chatgpt',str(source),'c1','Continue',str(archive)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['import_report']['selected_messages'],1)
            result = subprocess.run(command + ['inspect',str(archive)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['messages'],1)
