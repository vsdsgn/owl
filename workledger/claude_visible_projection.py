"""Explicit-loss projection of a locally selected REAL Claude Code session.

This is a conservative VISIBLE transcript and hash-only tool evidence export.
It is not native runtime restoration and never executes source tool records.
Hidden reasoning / request blobs remain only in private source.original.jsonl.
"""
import collections
import json
import stat
import tempfile
import uuid
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .portable import _decode, canonical, digest
from .route_bundle import ARCHIVE_LIMIT, pack_route, unpack_route, verify_bundle
from .router import _publish, _source

SCHEMA = 'owl-claude-visible-projection-1'
MAX_NATIVE = 16 * 1024 * 1024
MAX_LINE = 2 * 1024 * 1024
METADATA = frozenset(('atis-latch', 'queue-operation', 'attachment',
    'last-prompt', 'mode', 'api-request-shape', 'api-request-blob',
    'api-request', 'system', 'cost-state', 'progress', 'file-history-snapshot'))
TOOLS = frozenset(('Read', 'Edit', 'Glob', 'Grep'))
FILES = frozenset(('context.owlpack', 'source.original.jsonl',
    'loss-report.json', 'READY.json'))
FILES_WITH_ROUTE = FILES | {'source.owlroute'}


def _read_source(file):
    path = Path(file)
    if path.is_symlink() or not path.is_file() or not stat.S_ISREG(path.stat().st_mode):
        raise ValueError('must provide a regular native session explicitly')
    if path.stat().st_size > MAX_NATIVE:
        raise ValueError('native session too large')
    with path.open('rb') as stream:
        raw = stream.read(MAX_NATIVE + 1)
    if len(raw) > MAX_NATIVE:
        raise ValueError('native session too large')
    return raw


def _analyze(raw, goal):
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid OWL goal')
    if any(len(line) > MAX_LINE for line in raw.splitlines()):
        raise ValueError('native line too long')
    rows = [_decode(line) for line in raw.splitlines() if line.strip()]
    if not rows or len(rows) > 10000:
        raise ValueError('invalid native record count')
    messages, calls, omissions = [], {}, collections.Counter()
    session_id = None
    seen = set()
    final_assistant_stop = None
    for record in rows:
        if not isinstance(record, dict):
            raise ValueError('invalid native event')
        ident = record.get('sessionId')
        if not isinstance(ident, str):
            raise ValueError('native record without session identity')
        try:
            uuid.UUID(ident)
        except ValueError:
            raise ValueError('invalid native session UUID') from None
        if session_id is None:
            session_id = ident
        elif ident != session_id:
            raise ValueError('mixed native sessions')
        parent = record.get('parentUuid')
        if parent is not None and parent not in seen:
            raise ValueError('unresolved native lineage parent')
        current = record.get('uuid')
        kind = record.get('type')
        if kind in ('user', 'assistant') and (
                not isinstance(current, str) or not current):
            raise ValueError('native Claude conversation row missing UUID')
        if current is not None:
            if not isinstance(current, str) or not current or current in seen:
                raise ValueError('duplicate native record UUID')
            seen.add(current)
        if kind not in ('user', 'assistant'):
            if kind not in METADATA:
                raise ValueError('unknown native event category')
            omissions['native-' + kind] += 1
            continue
        if (record.get('isMeta') is True or
                record.get('isSidechain') is True or
                record.get('isCompactSummary') is True or
                record.get('isApiErrorMessage') is True):
            raise ValueError('hidden, divergent, or error message')
        message = record.get('message')
        if not isinstance(message, dict) or message.get('role') != kind:
            raise ValueError('native role mismatch')
        if any(message.get(field) not in (None, False, [], {}, '') for field in
               ('hidden', 'reasoning_content', 'tool_calls')):
            raise ValueError('unsupported message hidden payload')
        if message.get('status') not in (None, 'completed'):
            raise ValueError('unfinished native message status')
        if kind == 'assistant':
            final_assistant_stop = message.get('stop_reason')
            if final_assistant_stop not in (None, 'end_turn', 'stop_sequence', 'tool_use'):
                raise ValueError('unsupported assistant completion status')
        blocks = message.get('content')
        if isinstance(blocks, str):
            blocks = [{'type':'text', 'text':blocks}]
        if not isinstance(blocks, list):
            raise ValueError('unsupported native message content')
        omissions['native-message-metadata'] += 1
        for block in blocks:
            if not isinstance(block, dict):
                raise ValueError('invalid native block')
            typ = block.get('type')
            if typ == 'text':
                text = block.get('text')
                if not isinstance(text, str) or not text.strip() or len(text) > 100000:
                    raise ValueError('unsupported visible text')
                messages.append({'role':kind, 'content':text})
            elif typ == 'thinking':
                if kind != 'assistant':
                    raise ValueError('hidden block outside assistant')
                omissions['hidden-thinking-block'] += 1
            elif typ == 'tool_use':
                if kind != 'assistant' or block.get('name') not in TOOLS or not isinstance(block.get('input'),dict):
                    raise ValueError('unsupported native tool call')
                cid = block.get('id')
                if not isinstance(cid, str) or not 0 < len(cid) <= 128 or cid in calls:
                    raise ValueError('duplicate/invalid native tool id')
                calls[cid] = {'call_id':cid, 'tool_name':block['name'],
                    'status':'requested', 'payload':{
                        'input_sha256':digest(canonical(block['input'])),
                        'redacted':'arguments are not re-executable'}}
                omissions['tool-arguments-hash-only'] += 1
            elif typ == 'tool_result':
                if kind != 'user':
                    raise ValueError('tool result in nonuser record')
                cid = block.get('tool_use_id')
                if cid not in calls or calls[cid]['status'] != 'requested':
                    raise ValueError('orphan or duplicated tool result')
                calls[cid]['status'] = 'failed' if block.get('is_error') is True else 'completed'
                calls[cid]['payload']['result_sha256'] = digest(canonical(block.get('content')))
                omissions['tool-results-hash-only'] += 1
            else:
                raise ValueError('unsupported native block type')
    if any(c['status'] == 'requested' for c in calls.values()):
        raise ValueError('unfinished native tool call')
    if not messages or messages[-1]['role'] != 'assistant':
        raise ValueError('missing completed visible assistant response')
    if final_assistant_stop not in ('end_turn', 'stop_sequence'):
        raise ValueError('last assistant turn is not terminally completed')
    envelope = {
        'schema':'owl-context-envelope-1','goal':goal,
        'source':'claude-code-real-visible-projection',
        'messages':messages,'tool_events':list(calls.values()),'attachments':[]}
    validate_envelope(envelope)
    report = {
        'schema':SCHEMA,'original_sha256':digest(raw),
        'original_record_count':len(rows),'visible_message_count':len(messages),
        'tool_event_count':len(calls),'omitted_counts':dict(omissions),
        'full_native_state_lossless':False,'hidden_reasoning_exported':False,
        'tool_replay_permitted':False,'native_runtime_resumed_by_export':False,
        'raw_source_preserved_private':True,'network_permitted':False,
    }
    return envelope, report


def _prefix_count(envelope, source_archive, folder):
    """Rehydrate original verified OWL route from supplied archive bytes only."""
    if source_archive is None:
        return 0
    from .native_export import _expected_chat
    archive = folder / 'original-source.owlroute'
    archive.write_bytes(source_archive)
    archive.chmod(0o600)
    verify_bundle(archive)
    route_dir = folder / 'verified-original-route'
    unpack_route(archive, route_dir)
    expected, _ = _expected_chat(route_dir)
    original_goal = unpack_bundle(route_dir / 'context.owlpack')[0]['goal']
    if original_goal != envelope['goal']:
        raise ValueError('continuation goal differs from original OWL route')
    if envelope['messages'][:len(expected)] != expected:
        raise ValueError('real Claude session lost or changed original OWL route prefix')
    return len(expected)


def _report_with_provenance(report, original_route, prefix_count):
    return dict(report,
        original_route_present=original_route is not None,
        original_route_sha256=(digest(original_route)
                               if original_route is not None else None),
        original_route_prefix_messages_verified=prefix_count,
        original_native_session_plaintext=True,
        source_authenticity_cryptographically_proven=False)


def export_claude_visible(input_file, goal, new_dir, *, acknowledge_loss=False,
                          acknowledge_plaintext=False, verified_route_directory=None):
    if acknowledge_loss is not True:
        raise ValueError('explicit --acknowledge-loss required for metadata/reasoning')
    if acknowledge_plaintext is not True:
        raise ValueError('explicit --acknowledge-plaintext required for raw session archive')
    target = Path(new_dir)
    if target.exists() or target.is_symlink():
        raise FileExistsError('refuse to overwrite real session projection')
    raw = _read_source(input_file)
    env, report = _analyze(raw, goal)
    with tempfile.TemporaryDirectory(prefix='.owl-claude-projection-') as d:
        workspace = Path(d)
        original_route = None
        if verified_route_directory is not None:
            archive = workspace / 'source.owlroute'
            pack_route(verified_route_directory, archive)
            original_route = _source(archive, ARCHIVE_LIMIT)
        prefix_count = _prefix_count(env, original_route, workspace)
        report = _report_with_provenance(report, original_route, prefix_count)
        archive = workspace / 'context.owlpack'
        pack_bundle(env, {}, archive)
        package = _source(archive, 12 * 1024 * 1024)
        files = {'context.owlpack':package,
                 'source.original.jsonl':raw,
                 'loss-report.json':canonical(report)}
        if original_route is not None:
            files['source.owlroute'] = original_route
        _publish(target, files)
    return {'status':'staged_verified_visible_projection',
        'visible_messages':report['visible_message_count'],
        'hashed_tool_events':report['tool_event_count'],
        'source_prefix_verified':prefix_count,
        'metadata_loss_categories':len(report['omitted_counts']),
        'native_state_lossless':False,
        'raw_source_plaintext':True,
        'network_permitted':False}


def verify_claude_visible(path):
    root = Path(path)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid projection directory')
    names = {p.name for p in root.iterdir()}
    if names not in (FILES, FILES_WITH_ROUTE):
        raise ValueError('unexpected projection files')
    raw = _source(root / 'source.original.jsonl', MAX_NATIVE)
    report = _decode(_source(root / 'loss-report.json', 100000))
    archive_bytes = _source(root / 'context.owlpack', 12 * 1024 * 1024)
    ready = _decode(_source(root / 'READY.json', 8192))
    files = {'source.original.jsonl':raw, 'loss-report.json':canonical(report),
             'context.owlpack':archive_bytes}
    original_route = None
    if 'source.owlroute' in names:
        original_route = _source(root / 'source.owlroute', ARCHIVE_LIMIT)
        files['source.owlroute'] = original_route
    if (not isinstance(ready, dict) or set(ready) != {
            'schema', 'files', 'network_permitted'} or
            ready['schema'] != 'owl-route-ready-1' or
            ready['network_permitted'] is not False or
            ready['files'] != {k:digest(v) for k,v in files.items()}):
        raise ValueError('projection READY integrity mismatch')
    if not isinstance(report, dict) or report.get('schema') != SCHEMA:
        raise ValueError('invalid projection receipt')
    with tempfile.TemporaryDirectory(prefix='.owl-claude-verify-') as d:
        workspace = Path(d)
        archive = workspace / 'context.owlpack'
        archive.write_bytes(archive_bytes)
        archive.chmod(0o600)
        restored, assets, _ = unpack_bundle(archive)
        if assets:
            raise ValueError('visible Claude projection must not embed media')
        expected, expected_report = _analyze(raw, restored['goal'])
        prefix_count = _prefix_count(expected, original_route, workspace)
        expected_report = _report_with_provenance(
            expected_report, original_route, prefix_count)
    if report != expected_report:
        raise ValueError('projection receipt mismatch')
    if restored != expected:
        raise ValueError('native source differs from visible OWL projection')
    return {'status':'verified', 'messages':len(restored['messages']),
        'hashed_tool_events':len(restored['tool_events']),
        'source_prefix_verified':prefix_count,
        'native_state_lossless':False,
        'raw_source_plaintext':True, 'network_permitted':False}
