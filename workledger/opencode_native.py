"""Strict, inert text projection of caller-selected OpenCode native JSON exports.

OpenCode uses a JSON export with `info` and `messages` (each with `info` and
`parts`). This is NOT Codex/Claude Code JSONL and is not a native import.
"""
from pathlib import Path
from .envelope import validate_envelope
from .portable import _decode, canonical, digest

MAX_EXPORT_BYTES = 4 * 1024 * 1024
MAX_TURNS = 10000
MAX_TEXT = 100000
INFO_KEYS = {
    'id', 'sessionID', 'parentID', 'role', 'time', 'agent', 'model', 'mode',
    'variant', 'path', 'cost', 'tokens', 'summary', 'modelID', 'providerID',
    'finish',
}
PART_KEYS = {'type', 'text', 'id', 'sessionID', 'messageID', 'time'}


def _id(value):
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError('invalid OpenCode identifier')
    return value


def _text(item, session_id, message_id):
    if not isinstance(item, list) or len(item) != 1:
        raise ValueError('OpenCode messages require exactly one text part')
    part = item[0]
    if not isinstance(part, dict) or set(part) - PART_KEYS or part.get('type') != 'text':
        raise ValueError('OpenCode tool, reasoning, media or non-text part unsupported')
    if part.get('sessionID', session_id) != session_id or part.get('messageID', message_id) != message_id:
        raise ValueError('OpenCode part is linked to a different session/message')
    content = part.get('text')
    if not isinstance(content, str) or not content.strip() or len(content) > MAX_TEXT:
        raise ValueError('invalid or oversized OpenCode text')
    return content


def import_export(record, goal):
    """Fail closed on non-text and ambiguous topology; never replay tools."""
    canonical(record)
    if not isinstance(record, dict) or set(record) != {'info', 'messages'}:
        raise ValueError('OpenCode JSON export requires info + messages only')
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid OWL goal')
    info = record['info']
    if not isinstance(info, dict):
        raise ValueError('invalid OpenCode session info')
    session_id = _id(info.get('id'))
    entries = record['messages']
    if not isinstance(entries, list) or not entries or len(entries) > MAX_TURNS:
        raise ValueError('invalid OpenCode message list')
    messages = []
    ids = set()
    last_user = None
    last_role = None
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {'info', 'parts'}:
            raise ValueError('invalid OpenCode message entry')
        meta = entry['info']
        if not isinstance(meta, dict) or set(meta) - INFO_KEYS:
            raise ValueError('unsupported OpenCode message metadata')
        role = meta.get('role')
        if role not in ('user', 'assistant'):
            raise ValueError('unsupported OpenCode role')
        mid = _id(meta.get('id'))
        if mid in ids:
            raise ValueError('duplicate OpenCode message ID')
        ids.add(mid)
        if meta.get('sessionID') != session_id:
            raise ValueError('OpenCode message session ID mismatch')
        if role == 'assistant':
            if last_role != 'user' or meta.get('parentID') != last_user:
                raise ValueError('OpenCode assistant lineage is branched or incomplete')
            if meta.get('finish') not in (None, 'stop', 'end_turn'):
                raise ValueError('OpenCode assistant not a complete final response')
        elif last_role not in (None, 'assistant'):
            raise ValueError('OpenCode consecutive user turns require explicit policy')
        text = _text(entry['parts'], session_id, mid)
        messages.append({'role': role, 'content': text})
        if role == 'user':
            last_user = mid
        last_role = role
    envelope = {
        'schema': 'owl-context-envelope-1',
        'goal': goal,
        'source': 'opencode-export-text',
        'messages': messages,
        'tool_events': [],
        'attachments': [],
    }
    validate_envelope(envelope)
    receipt = {
        'schema': 'owl-opencode-export-projection-1',
        'source_sha256': digest(canonical(record)),
        'message_count': len(messages),
        'session_metadata_not_ported': True,
        'message_metadata_not_ported': True,
        'tool_events_ported': False,
        'agent_state_ported': False,
        'subagent_sessions_ported': False,
        'full_session_lossless': False,
        'private_message_bodies_in_report': False,
        'network_permitted': False,
        'authenticity_verified': False,
    }
    return envelope, receipt


def read_export(path):
    file = Path(path)
    if not file.is_file() or file.is_symlink():
        raise ValueError('expected caller-selected local JSON file')
    with file.open('rb') as stream:
        data = stream.read(MAX_EXPORT_BYTES + 1)
    if len(data) > MAX_EXPORT_BYTES:
        raise ValueError('OpenCode export exceeds 4 MiB')
    return _decode(data)
