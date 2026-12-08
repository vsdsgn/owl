"""Strict offline OWL v2 <-> Moirai generic chat JSON interoperability.

The generic chat format is not a native Codex/Claude/OpenCode session.
No agent stores, provider APIs, tools, or credentials are accessed.
"""
import os
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .portable import _decode, canonical, digest
from .vendor_requests import GOAL_PREFIX

MAX_CHAT_BYTES = 4 * 1024 * 1024
MAX_MESSAGES = 10000
MAX_TEXT_LENGTH = 100000
ROLES = frozenset(('system', 'user', 'assistant'))
ALLOWED_KEYS = frozenset(('model', 'messages'))


def _read(path, maximum):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('expected regular local file')
    with path.open('rb') as stream:
        raw = stream.read(maximum + 1)
    if len(raw) > maximum:
        raise ValueError('input too large')
    return raw


def parse_generic_chat(raw):
    """Accept only the explicitly supported text subset of Moirai chat JSON."""
    chat = _decode(raw)
    if not isinstance(chat, dict) or set(chat) != ALLOWED_KEYS:
        raise ValueError('unsupported generic chat fields')
    model = chat['model']
    if not isinstance(model, str) or not 0 < len(model) <= 128:
        raise ValueError('invalid model identifier')
    messages = chat['messages']
    if not isinstance(messages, list) or not 0 < len(messages) <= MAX_MESSAGES:
        raise ValueError('invalid chat messages')
    normalized = []
    for turn in messages:
        if not isinstance(turn, dict) or set(turn) != {'role', 'content'}:
            raise ValueError('unsupported chat message shape')
        if turn['role'] not in ROLES or not isinstance(turn['content'], str):
            raise ValueError('unsupported chat role or content')
        if len(turn['content']) > MAX_TEXT_LENGTH:
            raise ValueError('chat message too large')
        normalized.append({'role': turn['role'], 'content': turn['content']})
    return model, normalized


def generic_to_owl(raw, goal):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid OWL goal')
    model, turns = parse_generic_chat(raw)
    env = {'schema': 'owl-context-envelope-1', 'goal': goal,
           'source': 'moirai-generic-chat', 'messages': turns,
           'tool_events': [], 'attachments': []}
    validate_envelope(env)
    return env, {
        'schema': 'owl-moirai-chat-loss-1', 'direction': 'moirai-chat-to-owl',
        'source_messages': len(turns), 'output_messages': len(turns),
        'source_model': model, 'source_model_preserved_in_owl': False,
        'source_goal': 'explicit-user-supplied', 'message_content_lost': False,
        'native_session_state_transferred': False, 'tools_replayed': False,
        'origin_authenticated': False,
    }


def owl_to_generic(env, model, include_goal=False):
    validate_envelope(env)
    if not isinstance(model, str) or not 0 < len(model) <= 128:
        raise ValueError('invalid target model')
    if type(include_goal) is not bool:
        raise ValueError('include_goal must be boolean')
    if env['tool_events'] or env['attachments']:
        raise ValueError('tool events/assets not supported in generic chat')
    turns = []
    for turn in env['messages']:
        if 'extensions' in turn or turn['role'] not in ROLES:
            raise ValueError('extensions or roles not supported in generic chat')
        turns.append({'role': turn['role'], 'content': turn['content']})
    if not turns:
        raise ValueError('empty conversation')
    if include_goal:
        turns.append({'role': 'user', 'content': GOAL_PREFIX + env['goal']})
    chat = {'model': model, 'messages': turns}
    if len(canonical(chat)) > MAX_CHAT_BYTES:
        raise ValueError('generic chat exceeds output limit')
    return chat, {
        'schema': 'owl-moirai-chat-loss-1', 'direction': 'owl-to-moirai-chat',
        'source_messages': len(env['messages']), 'output_messages': len(turns),
        'target_model': model, 'target_model_explicitly_selected': True,
        'goal_injected_as_new_user_turn': include_goal,
        'goal_not_transferred': not include_goal,
        'message_content_lost': False, 'native_session_state_transferred': False,
        'tools_replayed': False, 'origin_authenticated': False,
    }


def _publish_package(target, items, report):
    """Exclusive, private output directory; READY published last."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise FileExistsError('destination already exists')
    with tempfile.TemporaryDirectory(prefix='.owl-moirai-stage-', dir=target.parent) as d:
        stage = Path(d)
        for name, data in items.items():
            (stage / name).write_bytes(data)
            os.chmod(stage / name, 0o600)
        receipt = canonical(report)
        (stage / 'loss-report.json').write_bytes(receipt)
        os.chmod(stage / 'loss-report.json', 0o600)
        ready = {
            'schema': 'owl-moirai-ready-1', 'files': {
                name: digest(data) for name, data in
                dict(items, **{'loss-report.json': receipt}).items()
            }, 'network_permitted': False,
        }
        (stage / 'READY.json').write_bytes(canonical(ready))
        os.chmod(stage / 'READY.json', 0o600)
        target.mkdir(mode=0o700)
        moved = []
        try:
            for name in items:
                os.replace(stage / name, target / name)
                moved.append(target / name)
            os.replace(stage / 'loss-report.json', target / 'loss-report.json')
            moved.append(target / 'loss-report.json')
            os.replace(stage / 'READY.json', target / 'READY.json')
        except BaseException:
            for p in moved:
                p.unlink(missing_ok=True)
            target.rmdir()
            raise


def import_chat(source, goal, target):
    env, loss = generic_to_owl(_read(source, MAX_CHAT_BYTES), goal)
    with tempfile.TemporaryDirectory(prefix='.owl-moirai-pack-') as d:
        archive = Path(d) / 'context.owlpack'
        pack_bundle(env, {}, archive)
        _, assets, _ = unpack_bundle(archive)
        if assets:
            raise ValueError('unexpected binary assets')
        _publish_package(target, {'context.owlpack': _read(archive, MAX_ZIP_BYTES)}, loss)
    return {'status': 'imported', 'messages': loss['output_messages'],
            'model_preserved_in_owl': False, 'network_permitted': False}


def export_chat(source, model, target, *, include_goal=False):
    raw = _read(source, MAX_ZIP_BYTES)
    env, assets, _ = unpack_bundle(source)
    if assets:
        raise ValueError('unexpected OWL binary assets')
    chat, loss = owl_to_generic(env, model, include_goal=include_goal)
    _publish_package(target, {'chat.json': canonical(chat), 'source.owlpack': raw}, loss)
    return {'status': 'exported', 'messages': loss['output_messages'],
            'goal_injected': include_goal, 'network_permitted': False}


def verify_package(target):
    path = Path(target)
    if path.is_symlink() or not path.is_dir():
        raise ValueError('expected regular output directory')
    inventory = {p.name for p in path.iterdir()}
    if inventory not in (
            {'context.owlpack', 'loss-report.json', 'READY.json'},
            {'chat.json', 'source.owlpack', 'loss-report.json', 'READY.json'}):
        raise ValueError('unexpected package files')
    marker = _decode(_read(path / 'READY.json', 4096))
    if set(marker) != {'schema', 'files', 'network_permitted'} or (
            marker['schema'] != 'owl-moirai-ready-1' or
            marker['network_permitted'] is not False or
            set(marker['files']) != inventory - {'READY.json'}):
        raise ValueError('invalid READY marker')
    for name, expected_sha in marker['files'].items():
        content = _read(path / name, MAX_ZIP_BYTES)
        if digest(content) != expected_sha:
            raise ValueError('integrity check failed')
    loss = _decode(_read(path / 'loss-report.json', 32768))
    if inventory == {'context.owlpack', 'loss-report.json', 'READY.json'}:
        env, assets, _ = unpack_bundle(path / 'context.owlpack')
        if assets:
            raise ValueError('unexpected archive binary content')
        if loss != generic_to_owl(canonical({'model': loss['source_model'],
                 'messages': env['messages']}), env['goal'])[1]:
            raise ValueError('import loss report mismatch')
    else:
        env, assets, _ = unpack_bundle(path / 'source.owlpack')
        if assets:
            raise ValueError('unexpected archive binary content')
        chat = _decode(_read(path / 'chat.json', MAX_CHAT_BYTES))
        expected_chat, expected_loss = owl_to_generic(
            env, loss['target_model'], include_goal=loss['goal_injected_as_new_user_turn'])
        if chat != expected_chat or loss != expected_loss:
            raise ValueError('export content or loss report mismatch')
    return {'status': 'verified', 'direction': loss['direction'],
            'messages': loss['output_messages'], 'network_permitted': False}
