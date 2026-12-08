"""Offline, fail-closed OWL multimodal history -> provider request shapes.

Supported user media: images to all four, PDF to Anthropic/Gemini,
audio WAV/MP3 and short MP4 video to Gemini. Source assets remain untouched.
"""
import base64
import os
import tempfile
from pathlib import Path

from .handoff_cli import write_new
from .portable import _decode, canonical, digest
from .structured_history import inspect_history
from .vendor_requests import PROVIDERS, GOAL_PREFIX, _validate_model

ALLOWED_IMAGES = ('image/png', 'image/jpeg', 'image/webp')
ALLOWED_PDF = ('application/pdf',)
ALLOWED_AUDIO = ('audio/wav', 'audio/mp3', 'audio/mpeg')
ALLOWED_VIDEO = ('video/mp4',)
SUPPORTED_MEDIA = {
    'openai': frozenset(ALLOWED_IMAGES),
    'openrouter': frozenset(ALLOWED_IMAGES),
    'anthropic': frozenset(ALLOWED_IMAGES + ALLOWED_PDF),
    'gemini': frozenset(ALLOWED_IMAGES + ALLOWED_PDF + ALLOWED_AUDIO + ALLOWED_VIDEO),
}
MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_SOURCE_BYTES = 12 * 1024 * 1024 + 65536
MAX_OUTPUT_TOKENS = 2048
EXPECTED = {'source.owlpack', 'request.json', 'loss-report.json', 'READY.json'}


def _source(source):
    p = Path(source)
    if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError('source must be a bounded regular OWL archive')
    graph, assets, meta = inspect_history(p)
    return p, graph, assets, meta


def _media_type(media, data, provider):
    if media not in SUPPORTED_MEDIA[provider]:
        raise ValueError('unsupported media type for target provider')
    if (media == 'image/png' and not data.startswith(b'\x89PNG\r\n\x1a\n') or
        media == 'image/jpeg' and not data.startswith(b'\xff\xd8\xff') or
        media == 'image/webp' and not (len(data) >= 12 and
                                      data[:4] == b'RIFF' and data[8:12] == b'WEBP') or
        media == 'application/pdf' and not data.startswith(b'%PDF-') or
        media == 'audio/wav' and not (len(data) >= 12 and
                                     data[:4] == b'RIFF' and data[8:12] == b'WAVE') or
        media == 'video/mp4' and not (len(data) >= 12 and data[4:8] == b'ftyp') or
        media in ('audio/mp3', 'audio/mpeg') and not (
            data.startswith(b'ID3') or
            len(data) >= 2 and data[0] == 0xff and data[1] & 0xe0 == 0xe0)):
        raise ValueError('media payload does not match declared media signature')


def _graph_path(graph, allow_branch_selection):
    events = {event['id']: event for event in graph['events']}
    path = []
    current = graph['active_head']
    while current is not None:
        event = events[current]
        path.append(event)
        current = event['parent_id']
    path.reverse()
    skipped = len(graph['events']) - len(path)
    if skipped and allow_branch_selection is not True:
        raise ValueError('explicit --allow-branch-selection required for omitted branches')
    if any(ev['kind'] != 'message' for ev in path):
        raise ValueError('selected branch contains tool calls/results; no implicit replay or omission')
    return path, skipped


def _provider_parts(event, provider, asset_map, media_types):
    parts = []
    for part in event['parts']:
        if part['type'] == 'text':
            if provider in ('openai', 'openrouter', 'anthropic'):
                parts.append({'type': 'text', 'text': part['text']})
            else:
                parts.append({'text': part['text']})
            continue
        if event['role'] != 'user':
            raise ValueError('media input permitted only in user turns')
        sha = part['sha256']
        media = media_types[sha]
        blob = asset_map[sha]
        _media_type(media, blob, provider)
        encoded = base64.b64encode(blob).decode('ascii')
        if provider in ('openai', 'openrouter'):
            parts.append({'type': 'image_url', 'image_url': {
                'url': 'data:' + media + ';base64,' + encoded}})
        elif provider == 'anthropic':
            parts.append({'type': 'image' if media in ALLOWED_IMAGES else 'document',
                          'source': {
                'type': 'base64', 'media_type': media, 'data': encoded}})
        else:
            # Gemini generateContent accepts inlineData with original MIME for
            # images, documents and audio. This is an inert API-shaped request.
            parts.append({'inlineData': {'mimeType': media, 'data': encoded}})
    return parts


def image_request(archive, provider, model, *, max_output_tokens=128,
                  allow_branch_selection=False):
    if provider not in PROVIDERS:
        raise ValueError('unsupported vision provider')
    _validate_model(model, provider)
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= MAX_OUTPUT_TOKENS:
        raise ValueError('unsupported output token budget')
    _, graph, assets, _ = _source(archive)
    path, omitted_count = _graph_path(graph, allow_branch_selection)
    media = {item['sha256']: item['media_type'] for item in graph['assets']}
    turns = []
    system = None
    for event in path:
        role = event['role']
        if role == 'tool':
            raise ValueError('tool roles not automatically convertible to image requests')
        if role == 'developer' and provider in ('anthropic', 'gemini'):
            raise ValueError('developer role not portable to target API without loss')
        if role in ('system', 'developer'):
            if turns:
                raise ValueError('late instructions not portable to this provider')
            if any(p['type'] != 'text' for p in event['parts']):
                raise ValueError('system/developer media cannot be projected')
            text = ''.join(p['text'] for p in event['parts'])
            if not text.strip():
                raise ValueError('empty system instruction not permitted')
            if provider in ('anthropic', 'gemini'):
                if system is not None:
                    raise ValueError('multiple system instructions require explicit policy')
                system = text
            else:
                turns.append({'role': role, 'content': text})
            continue
        if role not in ('user', 'assistant'):
            raise ValueError('unknown provider dialogue role')
        # Anthropic and Gemini accept a separate system instruction, but the
        # first dialogue turn itself must be a user message. Later user turns
        # must not launder an assistant-first source conversation into validity.
        if provider in ('anthropic', 'gemini') and not turns and role != 'user':
            raise ValueError('first dialogue turn must be user for this provider')
        if (provider in ('anthropic', 'gemini') and turns and
                turns[-1]['role'] == role):
            raise ValueError('consecutive same-role messages unsupported by selected provider')
        turns.append({'role': role, 'content': _provider_parts(event, provider, assets, media)})
    if not any(t['role'] == 'user' for t in turns):
        raise ValueError('no user message for multimodal provider projection')
    goal_part = {'text': GOAL_PREFIX + graph['goal']}
    if provider in ('openai', 'openrouter', 'anthropic'):
        goal_part = {'type': 'text', 'text': goal_part['text']}
    if turns[-1]['role'] == 'user':
        previous = turns[-1]['content']
        if isinstance(previous, str):
            previous = [{'type': 'text', 'text': previous}]
        turns[-1]['content'] = list(previous) + [goal_part]
    else:
        turns.append({'role': 'user', 'content': [goal_part]})
    if provider in ('openai', 'openrouter'):
        body = {'model': model, 'messages': turns,
                'max_completion_tokens' if provider == 'openai' else 'max_tokens': max_output_tokens}
        endpoint = '/v1/chat/completions' if provider == 'openai' else '/api/v1/chat/completions'
    elif provider == 'anthropic':
        body = {'model': model, 'messages': turns, 'max_tokens': max_output_tokens}
        if system is not None:
            body['system'] = system
        endpoint = '/v1/messages'
    else:
        body = {'contents': [{'role': 'model' if t['role']=='assistant' else 'user',
                              'parts': t['content']} for t in turns],
                'generationConfig': {'maxOutputTokens': max_output_tokens}}
        if system is not None:
            body['systemInstruction'] = {'parts': [{'text': system}]}
        endpoint = '/v1beta/models/' + model + ':generateContent'
    report = {'schema': 'owl-structured-image-projection-1',
              'provider': provider, 'model': model,
              'selected_branch_head': graph['active_head'],
              'selected_messages': len(path),
              'unselected_branch_events': omitted_count,
              'branch_selection_explicitly_allowed': allow_branch_selection is True,
              'media_types_projected': sorted({media[p['sha256']]
                  for e in path for p in e['parts'] if p['type']=='asset'}),
              'tool_calls_executed': 0,
              'tool_state_transferred': False,
              'full_graph_preserved_in_source_archive': True,
              'request_has_hidden_branch_events': False,
              'native_account_state_transferred': False,
              'network_permitted': False,
              'origin_authenticated': False}
    req = {'provider': provider, 'endpoint': endpoint, 'body': body,
           'network_permitted': False, 'tool_replay_permitted': False,
           'origin_authenticated': False}
    if len(canonical(req)) > MAX_REQUEST_BYTES:
        raise ValueError('inline media request exceeds 16 MiB')
    return req, report


def _bounded(path, max_size):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or unsafe structured request file')
    with path.open('rb') as stream:
        result = stream.read(max_size + 1)
    if len(result) > max_size:
        raise ValueError('oversized structured request file')
    return result


def publish_image_request(archive, provider, model, output, *,
                          max_output_tokens=128, allow_branch_selection=False):
    request, report = image_request(archive, provider, model,
                                    max_output_tokens=max_output_tokens,
                                    allow_branch_selection=allow_branch_selection)
    source_bytes = _bounded(archive, MAX_SOURCE_BYTES)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-image-request-', dir=target.parent) as tmp:
        stage = Path(tmp)
        write_new(stage/'source.owlpack', source_bytes)
        req = canonical(request)
        rec = canonical(report)
        write_new(stage/'request.json', req)
        write_new(stage/'loss-report.json', rec)
        write_new(stage/'READY.json', canonical({
            'schema': 'owl-structured-image-ready-1',
            'archive_sha256': digest(source_bytes),
            'request_sha256': digest(req),
            'report_sha256': digest(rec),
            'network_permitted': False,
        }))
        target.mkdir(mode=0o700)
        moved = []
        try:
            for name in ('source.owlpack','request.json','loss-report.json'):
                os.replace(stage/name, target/name)
                moved.append(target/name)
            os.replace(stage/'READY.json', target/'READY.json')
        except BaseException:
            for path in moved:
                path.unlink(missing_ok=True)
            target.rmdir()
            raise
    return {'status': 'image_request_prepared', 'provider': provider,
            'selected_messages': report['selected_messages'],
            'unselected_branch_events': report['unselected_branch_events'],
            'media_types_projected': report['media_types_projected'],
            'network_permitted': False, 'provider_calls_made': 0}


def verify_image_request(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir() or {p.name for p in root.iterdir()} != EXPECTED:
        raise ValueError('invalid image request directory inventory')
    archive = _bounded(root/'source.owlpack', MAX_SOURCE_BYTES)
    req = _bounded(root/'request.json', MAX_REQUEST_BYTES)
    rec = _bounded(root/'loss-report.json', 32768)
    ready = _bounded(root/'READY.json', 4096)
    report = _decode(rec)
    actual = _decode(req)
    marker = _decode(ready)
    if (canonical(report) != rec or canonical(actual) != req or
            canonical(marker) != ready or
            marker != {'schema': 'owl-structured-image-ready-1',
                       'archive_sha256': digest(archive),
                       'request_sha256': digest(req),
                       'report_sha256': digest(rec),
                       'network_permitted': False}):
        raise ValueError('image request digest mismatch')
    rebuilt, expected = image_request(
        root/'source.owlpack', report['provider'], report['model'],
        max_output_tokens=actual['body'].get('max_tokens',
            actual['body'].get('max_completion_tokens',
                actual['body'].get('generationConfig', {}).get('maxOutputTokens', 128))),
        allow_branch_selection=report['branch_selection_explicitly_allowed'])
    if actual != rebuilt or report != expected:
        raise ValueError('image request or loss report does not match source archive')
    return {'status': 'verified', 'provider': report['provider'],
            'media_types_projected': report['media_types_projected'],
            'unselected_branch_events': report['unselected_branch_events'],
            'origin_authenticated': False, 'provider_calls_made': 0,
            'network_permitted': False}
