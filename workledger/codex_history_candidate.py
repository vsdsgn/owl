"""Experimental Codex 0.153.0 history-event candidate, file-only.

Derives a new immutable artifact from a verified pinned Moirai export.
Does not rewrite the third-party converter, launch Codex, register sessions,
or claim target runtime compatibility. The *original* JSONL is retained.
"""
import json
import tempfile
import uuid
from pathlib import Path

from .agent_jsonl import import_agent_session
from .assets import unpack_bundle
from .native_export import MAX_NATIVE_BYTES, _expected_chat, verify_native
from .portable import _decode, canonical, digest
from .route_bundle import ARCHIVE_LIMIT, unpack_route, verify_bundle
from .router import _publish, _source

SCHEMA = 'owl-codex-history-candidate-1'
OUTPUTS = {
    'candidate-session.jsonl', 'original-native.jsonl',
    'source.owlroute', 'candidate-report.json', 'READY.json'
}
SOURCE_REV = '41e22fee981a63b3698df7ed36bad393cda24715'
LAYER = 'owl-codex-legacy-visible-events-v1'


def _messages(raw):
    rows = [_decode(line) for line in raw.splitlines() if line.strip()]
    if not rows or rows[0].get('type') != 'session_meta':
        raise ValueError('Codex candidate requires session_meta first')
    try:
        uuid.UUID(rows[0]['payload']['id'])
    except (KeyError, TypeError, ValueError):
        raise ValueError('non-UUID Codex session id') from None
    if len(rows) < 2:
        raise ValueError('missing Codex source messages')
    for row in rows[1:]:
        if not isinstance(row, dict) or row.get('type') != 'response_item':
            raise ValueError('candidate source must be unmodified Moirai text-only response_item JSONL')
        payload = row.get('payload')
        if not isinstance(payload, dict) or payload.get('type') != 'message':
            raise ValueError('nonmessage source record')
        role = payload.get('role')
        if role not in ('user', 'assistant'):
            raise ValueError('unsupported source role')
        parts = payload.get('content')
        expected_kind = 'input_text' if role == 'user' else 'output_text'
        if (not isinstance(parts, list) or len(parts) != 1 or
                not isinstance(parts[0], dict) or
                set(parts[0]) != {'type', 'text'} or
                parts[0]['type'] != expected_kind or
                not isinstance(parts[0]['text'], str) or not parts[0]['text']):
            raise ValueError('source is not supported single text block')
    return rows


def _derive(original):
    rows = _messages(original)
    out = [canonical(rows[0]) + b'\n']
    counts = {'user': 0, 'assistant': 0}
    for row in rows[1:]:
        payload = row['payload']
        role = payload['role']
        text = payload['content'][0]['text']
        counts[role] += 1
        # The official Codex legacy history builder reads event_msg, not
        # ordinary response_item content. Keep both streams in lockstep.
        if role == 'user':
            event = {'type': 'user_message', 'message': text,
                     'images': [], 'local_images': [], 'text_elements': []}
        else:
            event = {'type': 'agent_message', 'message': text,
                     'phase': 'final_answer'}
        out.append(canonical(row) + b'\n')
        out.append(canonical({'type': 'event_msg',
                              'timestamp': row.get('timestamp'),
                              'payload': event}) + b'\n')
    result = b''.join(out)
    if len(result) > MAX_NATIVE_BYTES:
        raise ValueError('candidate exceeds text size limit')
    return result, counts, len(rows) - 1


def _source_evidence(root):
    bundle_path = root / 'source.owlroute'
    verified = verify_bundle(bundle_path)
    with tempfile.TemporaryDirectory(prefix='.owl-candidate-source-') as temp:
        destination = Path(temp) / 'route'
        unpack_route(bundle_path, destination)
        expected, _ = _expected_chat(destination)
        goal = unpack_bundle(destination / 'context.owlpack')[0]['goal']
    return verified, expected, goal


def stage_candidate(verified_native_directory, new_destination):
    native = verify_native(verified_native_directory)
    if native['format'] != 'codex':
        raise ValueError('Codex history candidate requires verified Codex native export')
    source = Path(verified_native_directory)
    original = _source(source / 'native-session.jsonl', MAX_NATIVE_BYTES)
    candidate, counts, total = _derive(original)
    if total != native['messages']:
        raise ValueError('Moirai message count differs from verified native export')
    destination = Path(new_destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('candidate destination already exists')
    receipt = {
        'schema': SCHEMA, 'layer': LAYER,
        'codex_parser_source_commit': SOURCE_REV,
        'baseline_moirai_sha256': digest(original),
        'candidate_sha256': digest(candidate),
        'source_bundle_sha256': digest(_source(source / 'source.owlroute', ARCHIVE_LIMIT)),
        'original_messages': total, 'derived_user_events': counts['user'],
        'derived_agent_events': counts['assistant'],
        'source_original_retained': True, 'model_inference_performed': False,
        'tool_calls_replayed': False, 'target_runtime_invoked': False,
        'target_store_mutated': False, 'native_resume_verified': False,
        'network_permitted': False,
    }
    _publish(destination, {
        'original-native.jsonl': original,
        'candidate-session.jsonl': candidate,
        'source.owlroute': _source(source / 'source.owlroute', ARCHIVE_LIMIT),
        'candidate-report.json': canonical(receipt),
    })
    return verify_candidate(destination)


def verify_candidate(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('candidate directory must be regular')
    if {entry.name for entry in root.iterdir()} != OUTPUTS:
        raise ValueError('candidate inventory mismatch')
    ready = _decode(_source(root / 'READY.json', 4096))
    if (not isinstance(ready, dict) or set(ready) != {
            'schema', 'files', 'network_permitted'} or
            ready['schema'] != 'owl-route-ready-1' or
            ready['network_permitted'] is not False or
            set(ready['files']) != OUTPUTS - {'READY.json'}):
        raise ValueError('candidate checksum manifest invalid')
    files = {
        'original-native.jsonl': _source(root / 'original-native.jsonl', MAX_NATIVE_BYTES),
        'candidate-session.jsonl': _source(root / 'candidate-session.jsonl', MAX_NATIVE_BYTES),
        'source.owlroute': _source(root / 'source.owlroute', ARCHIVE_LIMIT),
        'candidate-report.json': _source(root / 'candidate-report.json', 100000),
    }
    if any(ready['files'][k] != digest(v) for k, v in files.items()):
        raise ValueError('candidate checksum mismatch')
    report = _decode(files['candidate-report.json'])
    if not isinstance(report, dict) or set(report) != {
            'schema', 'layer', 'codex_parser_source_commit',
            'baseline_moirai_sha256', 'candidate_sha256', 'source_bundle_sha256',
            'original_messages', 'derived_user_events', 'derived_agent_events',
            'source_original_retained', 'model_inference_performed',
            'tool_calls_replayed', 'target_runtime_invoked', 'target_store_mutated',
            'native_resume_verified', 'network_permitted'}:
        raise ValueError('candidate receipt malformed')
    expected_candidate, counts, total = _derive(files['original-native.jsonl'])
    if expected_candidate != files['candidate-session.jsonl']:
        raise ValueError('candidate not deterministically derived from original')
    verified_source, expected_chat, goal = _source_evidence(root)
    with tempfile.TemporaryDirectory(prefix='.owl-candidate-import-') as d:
        original = Path(d) / 'original.jsonl'
        original.write_bytes(files['original-native.jsonl'])
        derived = Path(d) / 'candidate.jsonl'
        derived.write_bytes(files['candidate-session.jsonl'])
        original_env, _ = import_agent_session('codex', original, goal)
        derived_env, _ = import_agent_session('codex', derived, goal)
        if (original_env['messages'] != expected_chat or
                derived_env['messages'] != expected_chat or
                len(expected_chat) != total):
            raise ValueError('candidate visible chat disagrees with source OWL')
    required = {
        'schema': SCHEMA, 'layer': LAYER,
        'codex_parser_source_commit': SOURCE_REV,
        'baseline_moirai_sha256': digest(files['original-native.jsonl']),
        'candidate_sha256': digest(files['candidate-session.jsonl']),
        'source_bundle_sha256': digest(files['source.owlroute']),
        'original_messages': total, 'derived_user_events': counts['user'],
        'derived_agent_events': counts['assistant'],
        'source_original_retained': True, 'model_inference_performed': False,
        'tool_calls_replayed': False, 'target_runtime_invoked': False,
        'target_store_mutated': False, 'native_resume_verified': False,
        'network_permitted': False,
    }
    if report != required:
        raise ValueError('candidate receipt misrepresents verified capability')
    return {
        'status': 'candidate_verified_offline',
        'format': 'codex', 'messages': total,
        'event_msg_visible_messages': total,
        'source_messages': verified_source['messages'],
        'official_runtime_history_hydrated': False,
        'native_runtime_resumed': False, 'network_permitted': False,
    }
