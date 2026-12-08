"""Read-only native Codex/Claude portability diagnostics.

This never changes JSONL, registers a session, or launches a native agent.
For Codex 0.153.0, the official legacy thread history builder uses persisted
event_msg user_message/agent_message events to hydrate visible conversation.
response_item alone is not sufficient for official thread/read turns.
"""
import json
from pathlib import Path

from .native_export import MAX_NATIVE_BYTES, verify_native
from .router import _source

CODEX_PARSER_COMMIT = '41e22fee981a63b3698df7ed36bad393cda24715'
SCHEMA = 'owl-native-readiness-diagnostic-1'


def diagnose_native(directory):
    checked = verify_native(directory)
    native_format = checked['format']
    result = {
        'schema': SCHEMA,
        'format': native_format,
        'verified_portable_messages': checked['messages'],
        'native_agent_invoked': False,
        'native_store_modified': False,
        'model_api_called': False,
        'native_resume_verified': False,
        'runtime_history_hydrated': False,
        'readiness': 'not_verified',
    }
    if native_format != 'codex':
        result['analysis'] = 'claude_runtime_not_inspected'
        return result

    raw = _source(Path(directory) / 'native-session.jsonl', MAX_NATIVE_BYTES)
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    primary = []
    events = []
    for row in rows:
        payload = row.get('payload', {})
        if row.get('type') == 'response_item' and payload.get('type') == 'message':
            if payload.get('role') in ('user', 'assistant'):
                primary.append(payload['role'])
        if row.get('type') == 'event_msg':
            if payload.get('type') in ('user_message', 'agent_message'):
                events.append('user' if payload['type'] == 'user_message' else 'assistant')
    history_event_complete = len(events) == checked['messages'] and events == primary
    result.update({
        'analysis': 'codex-0.153.0-static-legacy-replay-check',
        'official_source_commit': CODEX_PARSER_COMMIT,
        'response_item_messages': len(primary),
        'event_msg_visible_messages': len(events),
        'event_msg_role_sequence_matches_response_items': events == primary,
        'required_history_event_stream_present': history_event_complete,
        'readiness': (
            'requires_official_runtime_confirmation'
            if history_event_complete else 'blocked_missing_history_events'
        ),
        'known_history_issue': (
            None if history_event_complete else
            'Codex history builder does not hydrate user/assistant chat from response_item alone'
        ),
    })
    return result
