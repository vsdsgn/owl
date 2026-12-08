#!/usr/bin/env python3
"""Offline Codex app-server read-only recognition probe for synthetic isolated history.

No thread/start/resume, turn/start, command execution, credential lookup or inference.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument('codex_home')
    p.add_argument('expected_id')
    p.add_argument('--timeout', type=float, default=12)
    p.add_argument('--include-turns', action='store_true',
                   help='Read target session turns without executing or resuming it')
    p.add_argument('--hash-content', action='store_true',
                   help='Hash visible user/agent text without printing raw content')
    a = p.parse_args()
    home = Path(a.codex_home).resolve(strict=True)
    if not home.is_dir() or not (home / 'session_index.jsonl').is_file():
        raise SystemExit('not an isolated Codex home')
    if not str(home).startswith('/opt/owl-isolated/staging/native-bridge-sandbox/'):
        raise SystemExit('refuse non-test Codex home')
    if len(a.expected_id) > 128 or not a.expected_id:
        raise SystemExit('bad synthetic thread id')

    # HOME and CODEX_HOME are the isolated test home, not the real user's config.
    isolated_home = home / 'runtime-home'
    isolated_home.mkdir(mode=0o700, exist_ok=True)
    env = {'HOME': str(isolated_home), 'CODEX_HOME': str(home),
           'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8',
           'NO_PROXY': '*', 'HTTP_PROXY': 'http://127.0.0.1:9',
           'HTTPS_PROXY': 'http://127.0.0.1:9'}
    proc = subprocess.Popen(['codex', 'app-server', '--listen', 'stdio://'],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, bufsize=0)
    def send(data):
        proc.stdin.write((json.dumps(data, separators=(',', ':')) + '\n').encode())
        proc.stdin.flush()

    def get_response(ident, deadline):
        sel = selectors.DefaultSelector()
        sel.register(proc.stdout, selectors.EVENT_READ)
        pending = b''
        try:
            while time.monotonic() < deadline:
                events = sel.select(timeout=min(.3, max(0, deadline-time.monotonic())))
                if not events:
                    if proc.poll() is not None:
                        raise RuntimeError('codex exited before JSONRPC response')
                    continue
                b = os.read(proc.stdout.fileno(), 1048576)
                if not b:
                    raise RuntimeError('codex app-server closed output')
                pending += b
                if len(pending) > 6*1024*1024:
                    raise RuntimeError('oversized server response')
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    if not line.strip():
                        continue
                    msg = json.loads(line)
                    if msg.get('id') == ident:
                        if 'error' in msg:
                            return {'error': msg['error']}
                        return msg.get('result', {})
            raise TimeoutError('app server read request timed out')
        finally:
            sel.close()
    try:
        deadline = time.monotonic()+a.timeout
        send({'id':1, 'method':'initialize',
              'params':{'clientInfo': {'name': 'owl-isolated-probe', 'version':'0.1.0'}}})
        init = get_response(1, deadline)
        if 'error' in init:
            raise RuntimeError('Codex initialize failed: '+str(init['error'])[:500])
        send({'method':'initialized'})
        send({'id':2,'method':'thread/list','params':{'limit':100}})
        result = get_response(2, deadline)
        if 'error' in result:
            raise RuntimeError('Codex thread/list failed: '+str(result['error'])[:500])
        items = result.get('data', [])
        if not isinstance(items, list):
            raise RuntimeError('Codex list returned nonlist')
        found = [item for item in items if item.get('id') == a.expected_id]
        evidence = {
            'schema': 'owl-codex-native-recognition-1',
            'codex_version': '0.153.0',
            'appserver_initialized': True,
            'list_completed': True,
            'matched_expected_id': len(found) == 1,
            'listed_sessions': len(items),
            'native_agent_resumed': False,
            'model_api_called': False,
            'tool_execution_triggered': False,
        }
        send({'id':3, 'method':'thread/read',
              'params': {'threadId': a.expected_id, 'includeTurns': a.include_turns}})
        read_result = get_response(3, deadline)
        evidence['read_succeeded'] = 'error' not in read_result
        evidence['read_error'] = str(read_result.get('error', {}))[:240] if 'error' in read_result else None
        evidence['read_thread_id_match'] = (read_result.get('thread', {}).get('id') == a.expected_id
                                            if 'error' not in read_result else False)
        if a.include_turns and 'error' not in read_result:
            turns = read_result.get('thread', {}).get('turns', [])
            evidence['returned_turns'] = len(turns) if isinstance(turns, list) else None
            evidence['returned_item_types'] = [item.get('type') for turn in turns
                for item in turn.get('items', []) if isinstance(item, dict)] if isinstance(turns, list) else []
            if a.hash_content:
                digests = []
                for turn in turns:
                    for item in turn.get('items', []):
                        if item.get('type') == 'userMessage':
                            parts = item.get('content', [])
                            texts = [part['text'] for part in parts
                                     if isinstance(part, dict) and part.get('type') == 'text'
                                     and isinstance(part.get('text'), str)]
                            value = texts[0] if len(texts) == 1 else None
                        elif item.get('type') == 'agentMessage':
                            value = item.get('text')
                        else:
                            continue
                        digests.append(hashlib.sha256(value.encode('utf-8')).hexdigest()
                                       if isinstance(value, str) else None)
                evidence['returned_text_sha256'] = digests
        print(json.dumps(evidence, sort_keys=True))
        return 0 if evidence['read_succeeded'] and evidence['read_thread_id_match'] else 3
    finally:
        proc.terminate()
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate(timeout=2)


if __name__ == '__main__':
    raise SystemExit(main())
