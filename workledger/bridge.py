"""Offline, versioned and verifiable text history handoff across provider APIs.

Caller supplies provider response.  Nothing in this module performs inference,
uses credentials, or replays tools. The chain provides integrity, not authorship.
"""
import os
import tempfile
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .portable import canonical, _decode, digest
from .vendor_requests import PROVIDERS, GOAL_PREFIX, build_request, append_supplied_response
from .provider_response_projection import append_with_declared_loss

MAX_JSON = 1024 * 1024
MAX_BUNDLE = 12 * 1024 * 1024
PREPARED = {'source.owlpack', 'request.json', 'report.json', 'READY.json'}
ACCEPTED = {'source.owlpack', 'request.json', 'context.owlpack', 'loss-report.json', 'READY.json'}


def _read_bytes(file, limit):
    path = Path(file)
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or unsafe OWL bridge file')
    with path.open('rb') as stream:
        result = stream.read(limit + 1)
    if len(result) > limit:
        raise ValueError('oversized OWL bridge file')
    return result


def _json_bytes(raw, *, require_canonical=True):
    obj = _decode(raw)
    if not isinstance(obj, dict) or (require_canonical and raw != canonical(obj)):
        raise ValueError('noncanonical or nonobject OWL bridge JSON')
    return obj


def _json(file, limit=MAX_JSON, *, require_canonical=True):
    return _json_bytes(_read_bytes(file, limit), require_canonical=require_canonical)


def _archive_from_bytes(raw):
    # Always validate EXACT captured source bytes in a private temporary file.
    # Never parse the mutable caller path and then publish a later re-read.
    with tempfile.TemporaryDirectory(prefix='.owl-bridge-source-') as d:
        path = Path(d) / 'source.owlpack'
        path.write_bytes(raw)
        path.chmod(0o600)
        return _archive(path)


def _archive(file):
    file = Path(file)
    _read_bytes(file, MAX_BUNDLE)
    env, assets, _ = unpack_bundle(file)
    if assets or env['tool_events'] or env['attachments']:
        raise ValueError('OWL bridge is text-only; tools/assets require explicit adapters')
    return env


def _directory(path, expected):
    root = Path(path)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('missing or unsafe OWL bridge directory')
    if {item.name for item in root.iterdir()} != expected:
        raise ValueError('missing or unexpected OWL bridge package files')
    for name in expected:
        if (root / name).is_symlink() or not (root / name).is_file():
            raise ValueError('unsafe OWL bridge package file')
    return root


def _publish(destination, build):
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-bridge-', dir=target.parent) as scratch:
        stage = Path(scratch)
        files, status = build(stage)
        if 'READY.json' not in files:
            raise ValueError('bridge publication requires READY marker')
        target.mkdir(mode=0o700)
        published = []
        try:
            for name in sorted(files - {'READY.json'}):
                os.replace(stage / name, target / name)
                published.append(target / name)
            os.replace(stage / 'READY.json', target / 'READY.json')
            published.append(target / 'READY.json')
        except BaseException:
            for part in published:
                part.unlink(missing_ok=True)
            target.rmdir()
            raise
    return status


def prepare(source_owlpack, provider, model, destination, *, max_output_tokens=128):
    """Package a verifiable, inert request, its source, and explicit limitations."""
    source_bytes = _read_bytes(source_owlpack, MAX_BUNDLE)
    env = _archive_from_bytes(source_bytes)
    request = build_request(env, provider, model, max_output_tokens=max_output_tokens)
    req_bytes = canonical(request)
    report = canonical({
        'schema': 'owl-bridge-prepared-1',
        'provider': provider, 'model': model,
        'request_sha256': digest(req_bytes),
        'source_sha256': digest(source_bytes),
        'source_context_sha256': digest(canonical(env)),
        'max_output_tokens': max_output_tokens,
        'source_account_session_transferred': False,
        'tool_state_transferred': False,
        'provider_call_made': False,
        'network_permitted': False,
    })
    def build(stage):
        write_new(stage / 'source.owlpack', source_bytes)
        write_new(stage / 'request.json', req_bytes)
        write_new(stage / 'report.json', report)
        write_new(stage / 'READY.json', canonical({
            'schema': 'owl-bridge-prepared-ready-1',
            'report_sha256': digest(report),
            'network_permitted': False,
        }))
        return PREPARED, {
            'status': 'prepared', 'provider': provider, 'message_count': len(env['messages']),
            'network_permitted': False, 'provider_calls_made': 0,
        }
    return _publish(destination, build)


def _prepared_snapshot(directory):
    """Capture source and request exactly once; verify the exact bytes returned.

    The caller may only publish these verified bytes, never re-open mutable
    prepared input paths after this function succeeds.
    """
    root = _directory(directory, PREPARED)
    ready = _json(root / 'READY.json', 4096)
    report_raw = _read_bytes(root / 'report.json', 32768)
    report = _json_bytes(report_raw)
    if (ready != {'schema': 'owl-bridge-prepared-ready-1',
                  'report_sha256': digest(report_raw), 'network_permitted': False} or
            report.get('schema') != 'owl-bridge-prepared-1' or
            report.get('network_permitted') is not False or
            report.get('provider_call_made') is not False or
            report.get('tool_state_transferred') is not False or
            report.get('source_account_session_transferred') is not False):
        raise ValueError('invalid bridge prepared receipt')
    source_bytes = _read_bytes(root / 'source.owlpack', MAX_BUNDLE)
    req_bytes = _read_bytes(root / 'request.json', MAX_JSON)
    env = _archive_from_bytes(source_bytes)
    req = _json_bytes(req_bytes)
    expected = build_request(env, report['provider'], report['model'],
                             max_output_tokens=report['max_output_tokens'])
    if (req != expected or report['request_sha256'] != digest(req_bytes) or
            report['source_sha256'] != digest(source_bytes) or
            report['source_context_sha256'] != digest(canonical(env))):
        raise ValueError('prepared request/source integrity mismatch')
    return env, report, req, source_bytes, req_bytes


def verify_prepared(directory):
    """Preserve the public three-value API for read-only verification."""
    env, report, req, _, _ = _prepared_snapshot(directory)
    return env, report, req


def accept(prepared_directory, provider_response_json, new_directory,
           *, allow_reasoning_loss=False):
    """Append *supplied* provider response, record loss and link source checkpoint."""
    env, report, req, original, prepared_request = _prepared_snapshot(prepared_directory)
    supplied = _json(provider_response_json, 128 * 1024, require_canonical=False)
    provider = report['provider']
    if provider in ('openai', 'openrouter'):
        result, receipt = append_with_declared_loss(
            env, provider, supplied, allow_reasoning_loss=allow_reasoning_loss)
        dropped = receipt['hidden_reasoning_field_names_dropped']
        response_sha = receipt['raw_response_sha256']
        visible_sha = receipt['visible_text_sha256']
    else:
        conversion = append_supplied_response(env, provider, supplied)
        result = conversion['envelope']
        dropped = []
        response_sha = conversion['receipt']['response_sha256']
        visible_sha = digest(conversion['receipt']['text'].encode('utf-8'))
    # If source ended with a user turn, the provider actually received that
    # turn with GOAL_PREFIX appended. Materialize those exact transmitted
    # bytes in the continued history: otherwise a later model would be given
    # a fabricated (incomplete) prior conversation.
    extended_last_user = bool(env['messages'] and env['messages'][-1]['role'] == 'user')
    if extended_last_user:
        result['messages'][-2]['content'] = (
            env['messages'][-1]['content'] + '\n\n' + GOAL_PREFIX + env['goal'])
    # Publish the exact source/request snapshots already checked above.
    # Re-reading the prepared directory here would reopen a TOCTOU race.
    loss = canonical({
        'schema': 'owl-bridge-accepted-1',
        'provider': provider,
        'model_requested': report['model'],
        'source_context_sha256': digest(canonical(env)),
        'source_archive_sha256': digest(original),
        'source_request_sha256': digest(prepared_request),
        'supplied_response_sha256': response_sha,
        'visible_response_sha256': visible_sha,
        'visible_text_preserved': True,
        'last_user_goal_materialized': extended_last_user,
        'hidden_reasoning_fields_dropped': dropped,
        'full_provider_response_lossless': False,
        'origin_authenticated': False,
        'provider_calls_made': 0,
        'network_permitted': False,
        'tool_replay_permitted': False,
    })
    def build(stage):
        write_new(stage / 'source.owlpack', original)
        write_new(stage / 'request.json', prepared_request)
        pack_bundle(result, {}, stage / 'context.owlpack')
        packed = _archive(stage / 'context.owlpack')
        if packed != result:
            raise ValueError('result archive roundtrip mismatch')
        write_new(stage / 'loss-report.json', loss)
        write_new(stage / 'READY.json', canonical({
            'schema': 'owl-bridge-accepted-ready-1',
            'source_sha256': digest(original),
            'request_sha256': digest(prepared_request),
            'archive_sha256': digest(_read_bytes(stage / 'context.owlpack', MAX_BUNDLE)),
            'loss_report_sha256': digest(loss),
            'network_permitted': False,
        }))
        return ACCEPTED, {
            'status': 'accepted_supplied_response', 'provider': provider,
            'message_count': len(result['messages']),
            'hidden_reasoning_fields_dropped': dropped,
            'origin_authenticated': False, 'provider_calls_made': 0,
            'network_permitted': False,
        }
    return _publish(new_directory, build)


def verify_accepted(directory):
    root = _directory(directory, ACCEPTED)
    ready = _json(root / 'READY.json', 4096)
    report = _json(root / 'loss-report.json', 32768)
    original = _read_bytes(root / 'source.owlpack', MAX_BUNDLE)
    request = _read_bytes(root / 'request.json', MAX_JSON)
    archive = _read_bytes(root / 'context.owlpack', MAX_BUNDLE)
    loss = _read_bytes(root / 'loss-report.json', 32768)
    if (ready != {
            'schema': 'owl-bridge-accepted-ready-1',
            'source_sha256': digest(original), 'request_sha256': digest(request),
            'archive_sha256': digest(archive), 'loss_report_sha256': digest(loss),
            'network_permitted': False
        } or report.get('schema') != 'owl-bridge-accepted-1' or
            report.get('network_permitted') is not False or
            report.get('tool_replay_permitted') is not False or
            report.get('origin_authenticated') is not False or
            report.get('provider_calls_made') != 0 or
            report.get('full_provider_response_lossless') is not False):
        raise ValueError('invalid bridge accepted receipt')
    source = _archive(root / 'source.owlpack')
    target = _archive(root / 'context.owlpack')
    req = _json(root / 'request.json')
    expected = build_request(source, report['provider'], report['model_requested'],
                             max_output_tokens=req['body'].get('max_tokens',
                                 req['body'].get('max_completion_tokens',
                                 req['body'].get('generationConfig', {}).get('maxOutputTokens', 256))))
    if (req != expected or
            report['source_archive_sha256'] != digest(original) or
            report['source_request_sha256'] != digest(request) or
            report['source_context_sha256'] != digest(canonical(source))):
        raise ValueError('accepted parent context/request mismatch')
    from copy import deepcopy
    prefix = deepcopy(source['messages'])
    was_user_tail = bool(prefix and prefix[-1]['role'] == 'user')
    if type(report.get('last_user_goal_materialized')) is not bool or (
            report['last_user_goal_materialized'] != was_user_tail):
        raise ValueError('bridge continuation goal materialization mismatch')
    if was_user_tail:
        prefix[-1]['content'] = (
            prefix[-1]['content'] + '\n\n' + GOAL_PREFIX + source['goal'])
    else:
        prefix.append({'role': 'user', 'content': GOAL_PREFIX + source['goal']})
    if (target['messages'][:-1] != prefix or
            target['messages'][-1]['role'] != 'assistant' or
            digest(target['messages'][-1]['content'].encode('utf-8')) !=
            report['visible_response_sha256'] or
            target['goal'] != source['goal'] or target['source'] != source['source']):
        raise ValueError('accepted continuation was altered or disconnected')
    return target, {
        'status': 'verified', 'provider': report['provider'],
        'message_count': len(target['messages']),
        'hidden_reasoning_fields_dropped': report['hidden_reasoning_fields_dropped'],
        'network_permitted': False, 'origin_authenticated': False,
    }
