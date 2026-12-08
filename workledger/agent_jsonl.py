"""Conservative offline projection of local Codex and Claude Code JSONL sessions.

This module never reads home-directory sessions automatically, invokes agents,
executes tools or claims source session identity. Use only a caller-supplied file.
"""
import hashlib
import json
from pathlib import Path

from .envelope import validate_envelope
from .portable import _decode

ADAPTERS = ('codex', 'claude-code')
MAX_LINES = 100000
MAX_LINE = 2 * 1024 * 1024
MAX_BYTES = 128 * 1024 * 1024


def _text(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100000:
        raise ValueError('unsupported empty or oversized agent text')
    return value


def _single_text_parts(parts, kinds):
    if not isinstance(parts, list) or len(parts) != 1:
        raise ValueError('agent content requires a single plain-text block')
    block = parts[0]
    if not isinstance(block, dict) or block.get('type') not in kinds or set(block) != {'type', 'text'}:
        raise ValueError('agent tool, reasoning, media or structured content unsupported')
    return _text(block['text'])


def _parse_codex(records, omissions):
    primary = []
    event_turns = []
    saw_meta = False
    for row in records:
        kind = row.get('type')
        payload = row.get('payload')
        if not isinstance(payload, dict):
            raise ValueError('malformed Codex record payload')
        # Native session identity must precede every turn/event. Otherwise a
        # partial concatenated session can be wrongly assigned later metadata.
        if not saw_meta and kind != 'session_meta':
            raise ValueError('Codex session metadata must be first record')
        if kind == 'session_meta':
            if saw_meta or not isinstance(payload.get('id'), str):
                raise ValueError('Codex session metadata missing or duplicated')
            saw_meta = True
            omissions['session_meta'] = omissions.get('session_meta', 0) + 1
        elif kind == 'turn_context':
            omissions[kind] = omissions.get(kind, 0) + 1
        elif kind == 'compacted':
            raise ValueError('Codex compaction is not lossless plain text')
        elif kind == 'response_item':
            subtype = payload.get('type')
            if subtype != 'message':
                raise ValueError('Codex reasoning, tool call or nonmessage response item unsupported')
            if payload.get('recipient') not in (None, 'all'):
                raise ValueError('tool-directed Codex response item')
            if payload.get('channel') not in (None, 'final'):
                raise ValueError('non-final Codex response item')
            if payload.get('phase') not in (None, 'final_answer'):
                raise ValueError('intermediate Codex response item')
            # A partial Responses item is not a completed public conversation.
            # Reject unknown semantic fields rather than silently erasing them.
            if payload.get('status') not in (None, 'completed'):
                raise ValueError('incomplete or unknown Codex response item status')
            if 'end_turn' in payload and payload['end_turn'] is not True:
                raise ValueError('unfinished Codex response item')
            allowed = {'type', 'role', 'content', 'recipient', 'channel', 'phase',
                       'status', 'end_turn', 'tool_calls', 'reasoning',
                       'reasoning_content', 'hidden'}
            if set(payload) - allowed:
                raise ValueError('unsupported Codex response item fields')
            if any(payload.get(field) not in (None, False, [], {}, '') for field in
                   ('tool_calls', 'reasoning', 'reasoning_content', 'hidden')):
                raise ValueError('Codex hidden or structured response')
            role = payload.get('role')
            if role not in ('user', 'assistant'):
                raise ValueError('Codex system/developer or tool message cannot be public chat')
            primary.append({'role': role, 'content': _single_text_parts(
                payload.get('content'),
                ('input_text',) if role == 'user' else ('output_text',))})
        elif kind == 'event_msg':
            subtype = payload.get('type')
            if subtype in ('user_message', 'agent_message'):
                if subtype == 'agent_message' and payload.get('phase') not in (None, 'final_answer'):
                    raise ValueError('Codex non-final agent message unsupported')
                event_turns.append({
                    'role': 'user' if subtype == 'user_message' else 'assistant',
                    'content': _text(payload.get('message')),
                })
            elif subtype in ('token_count', 'task_started', 'task_complete', 'turn_complete'):
                omissions[subtype] = omissions.get(subtype, 0) + 1
            else:
                raise ValueError('unsupported Codex event type')
        else:
            raise ValueError('unsupported Codex record type')
    if not saw_meta:
        raise ValueError('missing Codex session metadata')
    if primary and event_turns and primary != event_turns:
        raise ValueError('Codex event and response message streams disagree')
    if primary and event_turns:
        omissions['duplicate_event_message_stream'] = len(event_turns)
    return primary or event_turns


def _parse_claude(records, omissions):
    turns = []
    seen_ids = set()
    last_message_id = None
    for row in records:
        kind = row.get('type')
        if kind in ('user', 'assistant'):
            if row.get('isSidechain') is True or row.get('isMeta') is True:
                raise ValueError('Claude Code sidechain or hidden metadata message unsupported')
            if any(row.get(field) not in (None, False, [], {}, '') for field in
                   ('isCompactSummary', 'isApiErrorMessage', 'toolUseResult',
                    'sourceToolUseID', 'hidden', 'thinking')):
                raise ValueError('Claude Code hidden summary or tool metadata')
            message = row.get('message')
            if not isinstance(message, dict):
                raise ValueError('malformed Claude Code message')
            if any(message.get(field) not in (None, False, [], {}, '') for field in
                   ('tool_calls', 'tool_use', 'thinking', 'thinking_blocks',
                    'reasoning_content', 'hidden', 'tool_call_id')):
                raise ValueError('Claude Code hidden or tool-directed message')
            role = message.get('role', kind)
            if role != kind:
                raise ValueError('Claude Code role mismatch')
            content = message.get('content')
            if isinstance(content, str):
                text = _text(content)
            else:
                text = _single_text_parts(content, ('text',))
            message_id = row.get('uuid')
            parent = row.get('parentUuid')
            # Without a unique UUID, disconnected roots with parentUuid=None
            # can be silently flattened into one invented conversation.
            if not isinstance(message_id, str) or not message_id or message_id in seen_ids:
                raise ValueError('missing, duplicate or invalid Claude Code message UUID')
            seen_ids.add(message_id)
            if parent is not None and (not isinstance(parent, str) or parent not in seen_ids):
                raise ValueError('Claude Code branch references unavailable parent')
            # Parent links must follow a single contiguous lineage. Otherwise
            # flattening a fork or a second root would fabricate history order.
            if turns and parent != last_message_id:
                raise ValueError('Claude Code diverging or disconnected lineage')
            if parent is not None:
                omissions['parent_links_not_ported'] = omissions.get('parent_links_not_ported', 0) + 1
            turns.append({'role': role, 'content': text})
            last_message_id = message_id
            omissions['message_metadata_not_ported'] = omissions.get('message_metadata_not_ported', 0) + 1
        elif kind in ('progress', 'queue-operation', 'system', 'file-history-snapshot'):
            omissions[kind] = omissions.get(kind, 0) + 1
        elif kind in ('mode', 'permission-mode', 'ai-title', 'last-prompt'):
            # SessionPort 0.3.2's known non-conversation records. Accept only
            # an explicitly verified structural subset and disclose every
            # omitted record. No titles or prior prompts appear in receipts.
            required = {
                'mode': {'type', 'mode', 'sessionId'},
                'permission-mode': {'type', 'permissionMode', 'sessionId'},
                'ai-title': {'type', 'aiTitle', 'sessionId'},
                'last-prompt': {'type', 'leafUuid', 'sessionId'},
            }[kind]
            if (set(row) != required or
                    not isinstance(row.get('sessionId'), str) or
                    not 0 < len(row['sessionId']) <= 128):
                raise ValueError('unsupported Claude Code native metadata shape')
            if kind == 'mode' and row['mode'] != 'normal':
                raise ValueError('unsupported Claude Code mode')
            if kind == 'permission-mode' and row['permissionMode'] != 'default':
                raise ValueError('unsupported Claude Code permission mode')
            if kind == 'ai-title' and (not isinstance(row['aiTitle'], str) or
                                       not 0 < len(row['aiTitle']) <= 200):
                raise ValueError('invalid Claude Code title metadata')
            if kind == 'last-prompt' and (not last_message_id or
                                          row['leafUuid'] != last_message_id):
                raise ValueError('invalid Claude Code lineage tail')
            omissions[kind] = omissions.get(kind, 0) + 1
        else:
            raise ValueError('unsupported Claude Code record type')
    return turns


def import_agent_session(format_name, file_path, goal):
    """Import explicitly selected local JSONL; loss report never echoes content."""
    if format_name not in ADAPTERS:
        raise ValueError('unsupported agent session adapter')
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid goal')
    path = Path(file_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('source must be a regular local JSONL file')
    omissions = {}
    rows = []
    content_hash = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for line_no, line in enumerate(stream, 1):
            if line_no > MAX_LINES:
                raise ValueError('agent session exceeds line limit')
            size += len(line)
            if size > MAX_BYTES or len(line) > MAX_LINE:
                raise ValueError('agent session exceeds byte limit')
            content_hash.update(line)
            if not line.strip():
                continue
            parsed = _decode(line)
            if not isinstance(parsed, dict):
                raise ValueError('invalid agent JSONL record')
            rows.append(parsed)
    if not rows:
        raise ValueError('empty agent session')
    messages = (_parse_codex(rows, omissions) if format_name == 'codex'
                else _parse_claude(rows, omissions))
    if not messages:
        raise ValueError('no supported conversation turns')
    envelope = {
        'schema': 'owl-context-envelope-1',
        'goal': goal, 'source': format_name + '-jsonl-text',
        'messages': messages, 'tool_events': [], 'attachments': [],
    }
    validate_envelope(envelope)
    return envelope, {
        'schema': 'owl-agent-jsonl-projection-1',
        'source_format': format_name,
        'source_sha256': content_hash.hexdigest(),
        'source_record_count': len(rows),
        'message_count': len(messages),
        'omitted_records_or_metadata': omissions,
        'full_session_lossless': False,
        'tool_events_ported': False,
        'attachments_ported': False,
        'private_message_bodies_in_report': False,
        'network_permitted': False,
        'authenticity_verified': False,
    }
