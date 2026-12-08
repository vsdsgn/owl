"""Local QA budget: <=3 POST attempts and <=$5 accounted spending.

Default mode requires a provider-enforced <=$5 key. Explicit existing-key mode
instead requires server price filters, bounded text/output and a $0.05 reservation.

No CLI/automatic inference. Caller supplies an explicitly authorized request/key.
Existing OWL HTTPS transport retains endpoint, TLS, redirect and size guards.
"""
import fcntl
import json
import math
import os
from pathlib import Path
import stat

from workledger.openrouter_probe import https_json, KEY_ENDPOINT, INFERENCE_ENDPOINT
from workledger.portable import canonical, digest


def number(n):
    return type(n) in (int, float) and math.isfinite(n)


def capped_key(response):
    d = response.get('data', {}) if isinstance(response, dict) else {}
    if (not number(d.get('limit')) or not 0 < d['limit'] <= 5
            or not number(d.get('limit_remaining')) or not 0 < d['limit_remaining'] <= d['limit']
            or d.get('limit_reset', 'missing') is not None
            or d.get('is_management_key') is not False
            or d.get('is_provisioning_key') is not False
            or d.get('include_byok_in_limit') is not True):
        raise ValueError('Dedicated non-resetting key capped at $5 including BYOK required')
    return {'limit_usd': d['limit'], 'remaining_usd': d['limit_remaining']}


class Budget:
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(mode=0o700, exist_ok=True)
        info = self.root.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError('private ordinary QA directory required')
        self.path = self.root / 'budget.json'

    def _save(self, state):
        temp = self.root / 'budget.next'
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as file:
            file.write(canonical(state)); file.flush(); os.fsync(file.fileno())
        os.replace(temp, self.path)
        directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)

    def post(self, key, body, transport=https_json, *, allow_existing_key=False):
        if not isinstance(key, str) or not key.startswith('sk-or-'):
            raise ValueError('dedicated key required')
        allowed = {'model','messages','max_tokens','stream','tool_choice','provider',
                   'reasoning','usage','response_format'}
        provider = {'allow_fallbacks': False, 'require_parameters': True, 'data_collection': 'deny'}
        if allow_existing_key:
            provider['max_price'] = {'prompt': 1, 'completion': 2, 'request': 0}
        if (not isinstance(body, dict) or set(body) - allowed
                or body.get('model') != 'anthropic/claude-haiku-5.5' or body.get('stream') is not False
                or type(body.get('max_tokens')) is not int or not 1 <= body['max_tokens'] <= 4096
                or body.get('tool_choice') != 'none' or body.get('tools')
                or body.get('provider') != provider):
            raise ValueError('unreviewed QA request')
        if allow_existing_key:
            messages = body.get('messages')
            if (not isinstance(messages, list) or len(messages) != 1
                    or set(messages[0]) != {'role','content'} or messages[0]['role'] != 'user'
                    or not isinstance(messages[0]['content'], str)
                    or len(canonical(body)) > 16384):
                raise ValueError('existing-key request exceeds reviewed text bound')
        fd = os.open(self.root / 'budget.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.path.is_symlink(): raise ValueError('linked budget denied')
            state = json.loads(self.path.read_text()) if self.path.exists() else {
                'schema': 'owl-openrouter-5usd-3posts-1', 'posts': []}
            if (state.get('schema') != 'owl-openrouter-5usd-3posts-1'
                    or not isinstance(state.get('posts'), list) or len(state['posts']) >= 3):
                raise ValueError('three-POST budget exhausted or invalid')
            spent = 0
            for post in state['posts']:
                if post.get('state') != 'ACCOUNTED' or not number(post.get('cost_usd')) or post['cost_usd'] < 0:
                    raise ValueError('unknown prior outcome: reconcile manually, never retry')
                spent += post['cost_usd']
            request_hash = digest(canonical(body))
            if any(post.get('request_sha256') == request_hash for post in state['posts']):
                raise ValueError('request already attempted: inspect existing result')
            reservation = .05 if allow_existing_key else 0
            if spent >= 5 or spent + reservation > 5: raise ValueError('dollar budget exhausted')
            key_response = transport('GET', KEY_ENDPOINT, key)
            if allow_existing_key:
                data = key_response.get('data', {})
                if (data.get('is_management_key') is not False or data.get('is_provisioning_key') is not False
                        or not number(data.get('limit_remaining')) or data['limit_remaining'] < reservation):
                    raise ValueError('existing key unavailable or privileged')
                preflight = {'existing_key_explicitly_authorized': True,
                             'remaining_usd': data['limit_remaining'], 'reserved_usd': reservation}
            else:
                preflight = capped_key(key_response)
            post = {'state': 'OUTCOME_UNKNOWN', 'request_sha256': request_hash,
                    'preflight': preflight, 'cost_usd': None}
            state['posts'].append(post); self._save(state)  # durable before dispatch
            response = transport('POST', INFERENCE_ENDPOINT, key, body)
            usage = response.get('usage', {}) if isinstance(response, dict) else {}
            cost = usage.get('cost')
            maximum = min(5-spent, preflight['remaining_usd'], .05 if allow_existing_key else 5)
            if (not number(cost) or not 0 <= cost <= maximum
                    or any(type(usage.get(k)) is not int or usage[k] < 0
                           for k in ('prompt_tokens','completion_tokens'))):
                raise ValueError('unaccounted provider response; stop')
            post.update(state='ACCOUNTED', cost_usd=cost,
                        response_sha256=digest(canonical(response)),
                        prompt_tokens=usage['prompt_tokens'], completion_tokens=usage['completion_tokens'])
            self._save(state)
            return response
