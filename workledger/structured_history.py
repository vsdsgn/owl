"""Opaque, non-executable and branch-aware conversation evidence in OWL v2.

The canonical history graph is an immutable content-addressed JSON attachment,
not a fake text message. Binary assets preserve image/audio/document bytes and
are never parsed, executed, decoded, or sent to an external provider.
"""
import os
import re
import tempfile
from pathlib import Path

from .assets import ASSET_PREFIX, MAX_ASSETS, MAX_ASSET_BYTES, pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .handoff_cli import write_new
from .portable import _decode, canonical, digest

SCHEMA = 'owl-structured-history-1'
MEDIA_TYPE = 'application/vnd.owl.structured-history+json'
MAX_DOCUMENT = 2 * 1024 * 1024
MAX_EVENTS = 10000
MAX_PARTS = 128
IDS = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$')
SHA = re.compile(r'^[0-9a-f]{64}$')
MEDIA = re.compile(r'^[A-Za-z0-9.+-]+/[A-Za-z0-9.+-]+$')
KINDS = ('message', 'tool_call', 'tool_result')


def _valid_id(value):
    if not isinstance(value, str) or not IDS.fullmatch(value):
        raise ValueError('invalid structured event identifier')
    return value


def _json_file(source):
    source = Path(source)
    if source.is_symlink() or not source.is_file():
        raise ValueError('source must be a regular local file')
    with source.open('rb') as stream:
        raw = stream.read(MAX_DOCUMENT + 1)
    if len(raw) > MAX_DOCUMENT:
        raise ValueError('structured history exceeds 2 MiB')
    return _decode(raw)


def validate_history(history):
    """Strict ordered DAG, tool pairing, part order, and exact asset inventory."""
    if not isinstance(history, dict) or set(history) != {
            'schema', 'session_id', 'source', 'goal', 'events',
            'active_head', 'assets'} or history['schema'] != SCHEMA:
        raise ValueError('invalid structured history schema')
    _valid_id(history['session_id'])
    if (not isinstance(history['source'], str) or
            not 0 < len(history['source']) <= 128 or
            not isinstance(history['goal'], str) or
            not history['goal'].strip() or len(history['goal']) > 10000):
        raise ValueError('invalid structured history source or goal')
    events = history['events']
    if not isinstance(events, list) or not events or len(events) > MAX_EVENTS:
        raise ValueError('invalid structured history events')
    assets = history['assets']
    if not isinstance(assets, list) or len(assets) > MAX_ASSETS - 1:
        raise ValueError('too many structured binary assets')
    binary = {}
    for item in assets:
        if (not isinstance(item, dict) or set(item) != {'sha256', 'media_type'} or
                not isinstance(item['sha256'], str) or not SHA.fullmatch(item['sha256']) or
                not isinstance(item['media_type'], str) or not MEDIA.fullmatch(item['media_type']) or
                len(item['media_type']) > 128 or item['sha256'] in binary):
            raise ValueError('invalid or duplicate binary asset metadata')
        binary[item['sha256']] = item['media_type']

    ids = set()
    parents = {}
    calls = {}
    results = set()
    referenced = set()
    event_counts = {'message': 0, 'tool_call': 0, 'tool_result': 0}
    root_count = 0
    for index, ev in enumerate(events):
        if not isinstance(ev, dict):
            raise ValueError('invalid event object')
        kind = ev.get('kind')
        if kind not in KINDS:
            raise ValueError('unsupported structured event kind')
        eid = _valid_id(ev.get('id'))
        if eid in ids:
            raise ValueError('duplicate structured event id')
        parent = ev.get('parent_id')
        if parent is not None and (not isinstance(parent, str) or parent not in ids):
            raise ValueError('missing, forward or cyclic parent reference')
        if parent is None:
            root_count += 1
            if index != 0:
                raise ValueError('disconnected structured event root')
        ids.add(eid)
        parents[eid] = parent
        event_counts[kind] += 1
        if kind == 'message':
            if set(ev) != {'id', 'parent_id', 'kind', 'role', 'parts'} or ev['role'] not in (
                    'system', 'developer', 'user', 'assistant', 'tool'):
                raise ValueError('unsupported structured message')
            parts = ev['parts']
            if not isinstance(parts, list) or not parts or len(parts) > MAX_PARTS:
                raise ValueError('invalid structured message parts')
            for part in parts:
                if not isinstance(part, dict):
                    raise ValueError('invalid structured content part')
                if part.get('type') == 'text':
                    if (set(part) != {'type', 'text'} or
                            not isinstance(part.get('text'), str) or
                            len(part['text']) > 100000):
                        raise ValueError('invalid structured text part')
                elif part.get('type') == 'asset':
                    if (set(part) != {'type', 'sha256'} or
                            part.get('sha256') not in binary):
                        raise ValueError('missing or unknown structured asset reference')
                    referenced.add(part['sha256'])
                else:
                    raise ValueError('unsupported structured content part')
        elif kind == 'tool_call':
            if (set(ev) != {'id', 'parent_id', 'kind', 'call_id', 'tool_name', 'arguments'} or
                    not isinstance(ev.get('tool_name'), str) or
                    not 0 < len(ev['tool_name']) <= 128 or
                    not isinstance(ev.get('arguments'), dict)):
                raise ValueError('invalid structured tool call')
            call_id = _valid_id(ev.get('call_id'))
            if call_id in calls:
                raise ValueError('duplicate structured tool call')
            calls[call_id] = eid
        else:
            if (set(ev) != {'id', 'parent_id', 'kind', 'call_id', 'status', 'output'} or
                    ev.get('status') not in ('completed', 'failed') or
                    not isinstance(ev.get('output'), dict)):
                raise ValueError('invalid structured tool result')
            call_id = _valid_id(ev.get('call_id'))
            if call_id not in calls or call_id in results:
                raise ValueError('unmatched or duplicate structured tool result')
            current = parent
            while current is not None and current != calls[call_id]:
                current = parents[current]
            if current != calls[call_id]:
                raise ValueError('tool result not descended from matching call')
            results.add(call_id)
    if root_count != 1 or history['active_head'] not in ids:
        raise ValueError('invalid structured history root or active head')
    if referenced != set(binary):
        raise ValueError('unreferenced structured asset')
    if len(canonical(history)) > MAX_DOCUMENT:
        raise ValueError('structured history exceeds 2 MiB')
    return event_counts


def _asset_file(directory, sha):
    if not SHA.fullmatch(sha):
        raise ValueError('invalid asset hash')
    path = Path(directory) / sha
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or unsafe local binary asset')
    with path.open('rb') as stream:
        value = stream.read(MAX_ASSET_BYTES + 1)
    if len(value) > MAX_ASSET_BYTES or digest(value) != sha:
        raise ValueError('binary asset size or SHA256 mismatch')
    return value


def _make_envelope(history, raw, binaries):
    entries = [{'uri': ASSET_PREFIX + digest(raw), 'sha256': digest(raw),
                'media_type': MEDIA_TYPE}]
    entries.extend({'uri': ASSET_PREFIX + item['sha256'],
                    'sha256': item['sha256'], 'media_type': item['media_type']}
                   for item in history['assets'])
    envelope = {'schema': 'owl-context-envelope-1', 'goal': history['goal'],
                'source': history['source'], 'messages': [],
                'tool_events': [], 'attachments': entries}
    validate_envelope(envelope)
    return envelope, {digest(raw): raw, **binaries}


def pack_history(source_json, assets_dir, new_owlpack):
    history = _json_file(source_json)
    counts = validate_history(history)
    raw = canonical(history)
    binary = {}
    for item in history['assets']:
        binary[item['sha256']] = _asset_file(assets_dir, item['sha256'])
    envelope, assets = _make_envelope(history, raw, binary)
    target = Path(new_owlpack)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, pathname = tempfile.mkstemp(prefix='.owl-structured-', suffix='.tmp',
                                   dir=target.parent)
    os.close(fd)
    scratch = Path(pathname)
    try:
        pack_bundle(envelope, assets, scratch)
        confirmed, recovered, _ = unpack_bundle(scratch)
        if confirmed != envelope or recovered != assets:
            raise ValueError('structured OWL archive roundtrip failed')
        os.link(scratch, target)  # exclusive, no-clobber POSIX publish
    finally:
        scratch.unlink(missing_ok=True)
    return _summary(history, raw, counts)


def _summary(history, raw, counts):
    parent_counts = {}
    for item in history['events']:
        if item['parent_id'] is not None:
            parent_counts[item['parent_id']] = parent_counts.get(item['parent_id'], 0) + 1
    return {
        'status': 'structured_history_verified',
        'schema': SCHEMA,
        'history_sha256': digest(raw),
        'events': len(history['events']),
        'event_types': counts,
        'branches': sum(n - 1 for n in parent_counts.values() if n > 1),
        'binary_assets': len(history['assets']),
        'raw_media_preserved': True,
        'tool_calls_executed': 0,
        'provider_calls_made': 0,
        'native_agent_state_restored': False,
        'network_permitted': False,
        'origin_authenticated': False,
    }


def inspect_history(source_owlpack):
    file = Path(source_owlpack)
    if file.is_symlink() or not file.is_file():
        raise ValueError('expected regular local OWL archive')
    # Our writer always emits a ZIP with no comment and EOCD at the end.
    # ZIP readers tolerate appended bytes; reject them rather than accepting
    # ambiguous archive evidence after transport.
    with file.open('rb') as stream:
        stream.seek(0, os.SEEK_END)
        if stream.tell() < 22:
            raise ValueError('truncated structured ZIP archive')
        stream.seek(-22, os.SEEK_END)
        footer = stream.read(22)
    if footer[:4] != b'PK\x05\x06' or footer[-2:] != b'\x00\x00':
        raise ValueError('structured archive trailing data or ZIP comment')
    envelope, assets, _ = unpack_bundle(file)
    if (envelope['messages'] or envelope['tool_events'] or
            len(envelope['attachments']) < 1 or
            envelope['attachments'][0]['media_type'] != MEDIA_TYPE):
        raise ValueError('not an inert OWL structured history archive')
    first = envelope['attachments'][0]['sha256']
    raw = assets[first]
    history = _decode(raw)
    if canonical(history) != raw:
        raise ValueError('noncanonical structured event graph')
    counts = validate_history(history)
    if (history['source'] != envelope['source'] or
            history['goal'] != envelope['goal'] or
            len(envelope['attachments']) != len(history['assets']) + 1):
        raise ValueError('structured archive envelope mismatch')
    for item, ref in zip(history['assets'], envelope['attachments'][1:]):
        if (ref['sha256'] != item['sha256'] or
                ref['media_type'] != item['media_type']):
            raise ValueError('structured archive asset inventory mismatch')
    return history, {sha: data for sha, data in assets.items() if sha != first}, _summary(history, raw, counts)


def extract_history(archive, new_directory):
    history, assets, metadata = inspect_history(archive)
    target = Path(new_directory)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-structured-extract-',
                                     dir=target.parent) as d:
        stage = Path(d)
        out_assets = stage / 'assets'
        out_assets.mkdir(mode=0o700)
        write_new(stage / 'history.json', canonical(history))
        for sha, data in assets.items():
            write_new(out_assets / sha, data)
        target.mkdir(mode=0o700)
        moved = []
        try:
            os.replace(stage / 'assets', target / 'assets')
            moved.append(target / 'assets')
            os.replace(stage / 'history.json', target / 'history.json')
            moved.append(target / 'history.json')
        except BaseException:
            import shutil
            for path in moved:
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink(missing_ok=True)
            target.rmdir()
            raise
    return dict(metadata, status='structured_history_extracted')
