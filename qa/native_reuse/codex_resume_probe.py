#!/usr/bin/env python3
"""OFFLINE synthetic Codex resume-only acceptance; never starts an agent turn.

Runs official Codex 0.153.0 app-server in mandatory bubblewrap network,
PID and filesystem isolation. Reads an independently verified candidate,
creates an ephemeral CODEX_HOME, invokes initialize, thread/resume and
thread/read ONLY. Does not perform inference, auth or tool execution.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import tempfile
import time
import uuid

from workledger.codex_history_candidate import verify_candidate

ROOT = Path('/opt/owl-isolated/staging/native-bridge-sandbox')
VERSION = 'codex-cli 0.153.0'


def _hash_items(turns):
    hashed = []
    if not isinstance(turns, list):
        return hashed
    for turn in turns:
        for item in turn.get('items', []):
            typ = item.get('type')
            if typ == 'userMessage':
                content = [p.get('text') for p in item.get('content', [])
                           if isinstance(p, dict) and p.get('type') == 'text']
                text = content[0] if len(content) == 1 else None
            elif typ == 'agentMessage':
                text = item.get('text')
            else:
                continue
            hashed.append({'type': typ,
                           'sha256': hashlib.sha256(text.encode()).hexdigest()
                           if isinstance(text, str) else None})
    return hashed


def probe(candidate, timeout=25):
    candidate = Path(candidate).resolve(strict=True)
    if ROOT.resolve(strict=True) not in candidate.parents:
        raise ValueError('only isolated OWL sandbox candidate allowed')
    verified = verify_candidate(candidate)
    if verified['messages'] < 1 or verified['messages'] > 40:
        raise ValueError('unsupported synthetic message count')
    rows = [json.loads(row) for row in
            (candidate/'candidate-session.jsonl').read_text().splitlines()]
    ident = rows[0]['payload']['id']
    uuid.UUID(ident)
    if shutil.which('bwrap') is None:
        raise RuntimeError('mandatory bubblewrap unavailable')
    version = subprocess.run(['/usr/bin/codex', '--version'],
                             text=True, capture_output=True,
                             check=True, timeout=5).stdout.strip()
    if version != VERSION:
        raise ValueError('Codex version changed')

    with tempfile.TemporaryDirectory(dir=ROOT, prefix='owl-codex-resume-') as temp:
        home = Path(temp)
        profile = home/'profile'
        profile.mkdir(mode=0o700)
        (profile/'home').mkdir(mode=0o700)
        (profile/'workspace').mkdir(mode=0o700)
        session_dir = profile/'sessions/2026/11/04'
        session_dir.mkdir(parents=True, mode=0o700)
        session_path = session_dir/('rollout-2026-11-04T08-00-00-'+ident+'.jsonl')
        session_path.write_bytes((candidate/'candidate-session.jsonl').read_bytes())
        session_path.chmod(0o600)
        (profile/'session_index.jsonl').write_text(
            json.dumps({'id': ident, 'thread_name': 'OWL synthetic resume-only',
                        'updated_at': '2026-11-04T08:00:00Z'})+'\n')
        (profile/'session_index.jsonl').chmod(0o600)

        cmd = ['bwrap','--unshare-net','--unshare-pid','--die-with-parent',
               '--ro-bind','/usr','/usr','--ro-bind','/bin','/bin',
               '--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64',
               '--proc','/proc','--dev-bind','/dev','/dev','--tmpfs','/tmp',
               '--bind',str(profile),'/owl-profile',
               '--chdir','/owl-profile/workspace',
               '--setenv','HOME','/owl-profile/home',
               '--setenv','CODEX_HOME','/owl-profile',
               '--setenv','PATH','/usr/bin:/bin',
               '/usr/bin/codex','app-server','--listen','stdio://']
        env = {'PATH':'/usr/bin:/bin', 'LANG':'C.UTF-8', 'NO_PROXY':'*'}
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env, bufsize=0)
        selector = selectors.DefaultSelector()
        selector.register(proc.stdout, selectors.EVENT_READ)
        pending = b''
        deadline = time.monotonic() + timeout

        def send(data):
            proc.stdin.write((json.dumps(data, separators=(',', ':'))+'\n').encode())
            proc.stdin.flush()

        def call(ident_request, method, params):
            nonlocal pending
            send({'id':ident_request,'method':method,'params':params})
            while time.monotonic() < deadline:
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    if obj.get('id') == ident_request:
                        return obj
                waiting = max(0, deadline-time.monotonic())
                if selector.select(min(waiting, 0.25)):
                    chunk = os.read(proc.stdout.fileno(), 1024*1024)
                    if not chunk:
                        raise RuntimeError('Codex app-server closed')
                    pending += chunk
                    if len(pending) > 8*1024*1024:
                        raise ValueError('oversized response')
                elif proc.poll() is not None:
                    raise RuntimeError('Codex process ended')
            raise TimeoutError('Codex resume-only probe timed out')

        try:
            initialize = call(1,'initialize',{
                'clientInfo':{'name':'owl-offline-resume-only','version':'0.1.0'}})
            if 'error' in initialize:
                raise RuntimeError('Codex app-server init rejected')
            send({'method':'initialized'})
            resume = call(2,'thread/resume',{
                'threadId':ident,'cwd':'/owl-profile/workspace',
                'sandbox':'read-only','approvalPolicy':'never'})
            evidence = {'schema':'owl-official-codex-offline-resume-1',
                        'codex_version':VERSION,'synthetic_only':True,
                        'network_disabled_by_namespace':True,
                        'real_account_access':False,'turn_start_called':False,
                        'tool_execution_requested':False,'paid_inference_requested':False,
                        'expected_session_id':ident,
                        'resume_accepted':'error' not in resume,
                        'resume_error': str(resume.get('error',{}).get('message',''))[:250]
                        if 'error' in resume else None}
            if 'error' not in resume:
                thread=resume.get('result',{}).get('thread',{})
                evidence['resume_thread_id_matched'] = thread.get('id') == ident
                evidence['resume_turns'] = len(thread.get('turns', []))
                evidence['resume_items_sha256'] = _hash_items(thread.get('turns', []))
                read = call(3,'thread/read',{'threadId':ident,'includeTurns':True})
                evidence['read_after_resume_accepted']='error' not in read
                if 'error' not in read:
                    rt=read.get('result',{}).get('thread',{}).get('turns',[])
                    evidence['read_after_resume_turns']=len(rt)
                    evidence['read_after_resume_items_sha256']=_hash_items(rt)
            print(json.dumps(evidence,sort_keys=True))
            return 0 if evidence['resume_accepted'] and evidence.get(
                'resume_thread_id_matched',False) else 3
        finally:
            selector.close()
            proc.terminate()
            try:
                proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()


if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('verified_synthetic_candidate')
    p.add_argument('--timeout',type=float,default=25)
    args=p.parse_args()
    raise SystemExit(probe(args.verified_synthetic_candidate,args.timeout))
