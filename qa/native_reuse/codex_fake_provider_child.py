"""Inside an isolated bubblewrap namespace: real Codex agent, fake local LLM.

Test fixture, never production. This process may only talk to localhost
inside its empty network namespace; host HOME/auth and outbound network
are not mounted. Output is metadata and a verified synthetic OWL archive.
"""
import hashlib
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WORK = Path('/work')
MARKER = 'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT'
PROMPT = 'Continue the OWL imported test task. Reply with OWL_CODEX_LOOPBACK_DONE.'
REPLY = 'OWL_CODEX_LOOPBACK_DONE_' + MARKER
SID = (WORK / 'session-id').read_text().strip()
REQUESTS = []


class Provider(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        return

    def do_GET(self):
        self.send_response(404)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_POST(self):
        if self.path not in ('/v1/responses', '/responses'):
            self.send_response(404)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        n = int(self.headers.get('Content-Length', '0'))
        if n <= 0 or n > 1024 * 1024:
            self.send_error(413)
            return
        request = json.loads(self.rfile.read(n))
        REQUESTS.append(request)
        event_id = 'resp_owl_synthetic_1'
        item_id = 'msg_owl_synthetic_1'
        output_item = {'id': item_id, 'type': 'message', 'role': 'assistant',
                       'status': 'completed',
                       'content': [{'type': 'output_text', 'text': REPLY, 'annotations': []}]}
        response = {'id': event_id, 'object': 'response', 'created_at': 1793797200,
                    'status': 'completed', 'model': request.get('model', 'gpt-5'),
                    'output': [output_item], 'parallel_tool_calls': False,
                    'usage': {'input_tokens': 30, 'output_tokens': 20,
                              'total_tokens': 50,
                              'input_tokens_details': {'cached_tokens': 0},
                              'output_tokens_details': {'reasoning_tokens': 0}}}
        events = [
            {'type': 'response.created',
             'response': dict(response, status='in_progress', output=[])},
            {'type': 'response.output_item.added',
             'output_index': 0,
             'item': dict(output_item, status='in_progress', content=[])},
            {'type': 'response.content_part.added', 'output_index': 0,
             'item_id': item_id, 'content_index': 0,
             'part': {'type': 'output_text', 'text': '', 'annotations': []}},
            {'type': 'response.output_text.delta', 'output_index': 0,
             'item_id': item_id, 'content_index': 0, 'delta': REPLY},
            {'type': 'response.output_text.done', 'output_index': 0,
             'item_id': item_id, 'content_index': 0, 'text': REPLY},
            {'type': 'response.content_part.done', 'output_index': 0,
             'item_id': item_id, 'content_index': 0,
             'part': output_item['content'][0]},
            {'type': 'response.output_item.done',
             'output_index': 0, 'item': output_item},
            {'type': 'response.completed', 'response': response},
        ]
        body = ''.join('event: '+e['type']+'\n'+'data: '+json.dumps(e)+'\n\n'
                       for e in events).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()


server = ThreadingHTTPServer(('127.0.0.1', 0), Provider)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_address[1]

config = f'''model = "gpt-5"
model_provider = "owl_local"
approval_policy = "never"
sandbox_mode = "read-only"
model_reasoning_effort = "low"

[model_providers.owl_local]
name = "OWL isolated mock Responses API"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 0
stream_max_retries = 0
'''
(WORK / 'config.toml').write_text(config)
(WORK / 'config.toml').chmod(0o600)
env = {'HOME': '/work/home', 'CODEX_HOME': '/work', 'PATH': '/usr/bin:/bin',
       'LANG': 'C.UTF-8', 'NO_PROXY': '*',
       'OPENAI_BASE_URL': f'http://127.0.0.1:{port}/v1'}
codex = subprocess.Popen(
    ['/usr/bin/codex', 'app-server', '--listen', 'stdio://',
     '-c', 'model_provider="owl_local"',
     '-c', f'model_providers.owl_local.base_url="http://127.0.0.1:{port}/v1"',
     '-c', 'model_providers.owl_local.wire_api="responses"',
     '-c', 'model_providers.owl_local.requires_openai_auth=false',
     '-c', 'model_providers.owl_local.supports_websockets=false',
     '-c', 'model="gpt-5"'],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=(WORK / 'codex-stderr.log').open('wb'),
    bufsize=0, env=env, cwd='/work/workspace'
)
selector = selectors.DefaultSelector()
selector.register(codex.stdout, selectors.EVENT_READ)
pending = b''
deadline = time.monotonic() + 25
observed = []
log = []


def send(data):
    codex.stdin.write((json.dumps(data, separators=(',', ':'))+'\n').encode())
    codex.stdin.flush()


def receive_until(predicate):
    global pending
    while time.monotonic() < deadline:
        while b'\n' in pending:
            line, pending = pending.split(b'\n', 1)
            if not line.strip():
                continue
            message = json.loads(line)
            observed.append(message)
            if predicate(message):
                return message
        if selector.select(min(0.25, max(0, deadline-time.monotonic()))):
            chunk = os.read(codex.stdout.fileno(), 1024 * 1024)
            if not chunk:
                raise RuntimeError('codex exited while reading response')
            pending += chunk
            if len(pending) > 16 * 1024 * 1024:
                raise RuntimeError('excessive codex response')
        elif codex.poll() is not None:
            raise RuntimeError('codex terminated early')
    raise TimeoutError('codex loopback deadline exhausted')


def call(identity, method, params):
    send({'id': identity, 'method': method, 'params': params})
    result = receive_until(lambda m: m.get('id') == identity)
    if 'error' in result:
        log.append({'method': method, 'error': result['error']})
    return result


def flatten(turns):
    messages = []
    for t in turns:
        for i in t.get('items', []):
            if i.get('type') == 'userMessage':
                parts = [p.get('text') for p in i.get('content', [])
                         if isinstance(p, dict) and p.get('type') == 'text']
                if len(parts) == 1:
                    messages.append({'role': 'user', 'content': parts[0]})
            elif i.get('type') == 'agentMessage' and isinstance(i.get('text'), str):
                messages.append({'role': 'assistant', 'content': i['text']})
    return messages


try:
    init = call(1, 'initialize', {'clientInfo': {
        'name': 'owl-offline-fake-model-e2e', 'version': '0.1'}})
    if 'error' in init:
        raise RuntimeError('initialize rejected')
    send({'method': 'initialized'})
    resumed = call(2, 'thread/resume', {'threadId': SID,
        'cwd': '/work/workspace', 'sandbox': 'read-only',
        'model': 'gpt-5', 'modelProvider': 'owl_local',
        'approvalPolicy': 'never'})
    if 'error' in resumed:
        raise RuntimeError('thread/resume rejected: ' + json.dumps(resumed['error']))
    before = flatten(resumed['result']['thread'].get('turns', []))
    started = call(3, 'turn/start', {
        'threadId': SID,
        'input': [{'type': 'text', 'text': PROMPT}],
        'cwd': '/work/workspace',
        'approvalPolicy': 'never',
        'model': 'gpt-5'})
    if 'error' in started:
        raise RuntimeError('turn/start rejected: ' + json.dumps(started['error']))
    try:
        completed = receive_until(lambda m: m.get('method') in
            ('turn/completed', 'turn/failed'))
    except Exception:
        print(json.dumps({'debug_provider_requests':len(REQUESTS),
            'debug_request_models':[p.get('model') for p in REQUESTS],
            'debug_notifications':[m.get('method') for m in observed if m.get('method')][-35:],
            'debug_rpc_errors':log,
            'debug_codex_stderr':(WORK/'codex-stderr.log').read_text(errors='replace')[-1100:]}),
            file=sys.stderr, flush=True)
        raise
    read = call(4, 'thread/read', {'threadId': SID, 'includeTurns': True})
    if 'error' in read:
        raise RuntimeError('thread/read rejected: ' + json.dumps(read['error']))
    after = flatten(read['result']['thread'].get('turns', []))
    request_flat = json.dumps(REQUESTS, ensure_ascii=False)
    evidence = {
        'schema': 'owl-codex-fake-loopback-1',
        'status': 'completed' if completed.get('method') == 'turn/completed' else 'failed',
        'before': before, 'after': after,
        'provider_calls_local_only': len(REQUESTS),
        'model_prompt_contains_prior_marker': MARKER in request_flat,
        'model_prompt_contains_continuation': PROMPT in request_flat,
        'new_reply_exact': bool(after and after[-1] == {'role': 'assistant', 'content': REPLY}),
        'local_mock_reply': REPLY,
        'request_paths': ['/v1/responses' for _ in REQUESTS],
        'rpc_errors': log,
        'rpc_methods': [m.get('method') for m in observed if m.get('method')],
        'no_external_network': True,
        'real_provider_calls': 0,
        'model_is_scripted_not_actual_inference': True,
    }
    (WORK / 'loopback-result.json').write_text(json.dumps(evidence, ensure_ascii=False))
    print(json.dumps({k: v for k, v in evidence.items() if k not in ('before', 'after')},
                     ensure_ascii=False), flush=True)
finally:
    selector.close()
    codex.terminate()
    try:
        codex.communicate(timeout=3)
    except subprocess.TimeoutExpired:
        codex.kill()
        codex.communicate()
    server.shutdown()
