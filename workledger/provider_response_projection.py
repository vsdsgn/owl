"""Explicit, audited plain-text projection from a supplied provider response.

Never fetches provider responses, executes tools, or treats a caller-supplied
JSON document as cryptographically authenticated. Hidden reasoning may be
omitted ONLY on explicit opt-in and its omission is recorded, not silent.
"""
import os
import tempfile
from copy import deepcopy
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .portable import _decode, canonical, digest
from .vendor_requests import append_supplied_response

MAX_RESPONSE_BYTES = 128 * 1024
ALLOWED_PROVIDERS = ('openai', 'openrouter')
REASONING_FIELDS = ('reasoning', 'reasoning_details')


def _reasoning_metadata(message):
    """Return sanitized message and names of substantive hidden fields."""
    if not isinstance(message, dict):
        raise ValueError('unsupported provider message')
    # Only keys that the STRICT existing parser already understands are
    # allowed; tool calls, refusals and media still fail via strict parser.
    allowed = {
        'role', 'content', 'tool_calls', 'function_call', 'refusal',
        'annotations', 'reasoning', 'reasoning_details', 'audio',
    }
    if set(message) - allowed:
        raise ValueError('unknown provider message metadata')
    if message.get('role') != 'assistant' or not isinstance(message.get('content'), str):
        raise ValueError('expected plain text assistant response')
    if not message['content'].strip():
        raise ValueError('empty provider assistant text')
    lost = []
    cleaned = dict(message)
    for key in REASONING_FIELDS:
        value = cleaned.get(key)
        if value not in (None, '', [], {}):
            # Count only field names; never copy values into any report.
            if key == 'reasoning' and not isinstance(value, str):
                raise ValueError('unsupported hidden reasoning shape')
            if key == 'reasoning_details' and not isinstance(value, list):
                raise ValueError('unsupported structured reasoning shape')
            lost.append(key)
        cleaned[key] = None if key == 'reasoning' else []
    return cleaned, lost


def append_with_declared_loss(envelope, provider, supplied_response,
                              *, allow_reasoning_loss=False):
    """Convert explicit visible assistant text, recording any dropped reasoning."""
    if provider not in ALLOWED_PROVIDERS:
        raise ValueError('unsupported provider for audited reasoning loss')
    canonical(supplied_response)
    if not isinstance(supplied_response, dict):
        raise ValueError('expected provider response object')
    choices = supplied_response.get('choices')
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise ValueError('expected one provider response choice')
    if choices[0].get('finish_reason') != 'stop':
        raise ValueError('nonfinal provider response')
    sanitized, loss = _reasoning_metadata(choices[0].get('message'))
    if loss and allow_reasoning_loss is not True:
        raise ValueError('explicit allow_reasoning_loss required for hidden metadata')
    copied = deepcopy(supplied_response)
    copied['choices'][0]['message'] = sanitized
    # Re-use strict parser as final acceptance gate: tools/media/refusals
    # are never silently dropped by the new compatibility path.
    appended = append_supplied_response(envelope, provider, copied)
    receipt = {
        'schema': 'owl-provider-visible-response-projection-1',
        'source_provider': provider,
        'raw_response_sha256': digest(canonical(supplied_response)),
        'visible_text_sha256': digest(appended['receipt']['text'].encode('utf-8')),
        'visible_text_preserved': True,
        'hidden_reasoning_field_names_dropped': sorted(loss),
        'hidden_reasoning_payload_preserved': False,
        'tool_calls_executed_or_imported': False,
        'source_response_authenticated': False,
        # Even a text-only response loses provider-level response objects,
        # token/cost metadata, and choice metadata: never claim full fidelity.
        'full_response_lossless': False,
        'visible_text_lossless': True,
        'nontext_provider_metadata_not_ported': True,
        'explicit_loss_accepted': allow_reasoning_loss is True,
        'network_permitted': False,
    }
    return appended['envelope'], receipt


def _bounded_response(path):
    file = Path(path)
    if file.is_symlink() or not file.is_file():
        raise ValueError('response must be a caller-supplied regular local file')
    with file.open('rb') as handle:
        data = handle.read(MAX_RESPONSE_BYTES + 1)
    if len(data) > MAX_RESPONSE_BYTES:
        raise ValueError('provider response exceeds 128 KiB')
    return _decode(data)


def project_to_directory(provider, input_bundle, response_path, new_output_dir,
                         *, allow_reasoning_loss=False):
    """Append supplied visible text to OWL and publish private loss-audited pack."""
    path = Path(input_bundle)
    if path.is_symlink() or not path.is_file():
        raise ValueError('source archive must be a regular local file')
    original, assets, _ = unpack_bundle(path)
    if assets or original['tool_events'] or original['attachments']:
        raise ValueError('plain-text projection cannot replay tools or assets')
    record = _bounded_response(response_path)
    envelope, receipt = append_with_declared_loss(
        original, provider, record, allow_reasoning_loss=allow_reasoning_loss)
    destination = Path(new_output_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-supplied-response-', dir=destination.parent) as temp:
        staging = Path(temp)
        archive = staging / 'context.owlpack'
        pack_bundle(envelope, {}, archive)
        confirmed, confirmed_assets, _ = unpack_bundle(archive)
        if confirmed != envelope or confirmed_assets:
            raise ValueError('supplied-response archive verification failed')
        loss = canonical(receipt)
        write_new(staging / 'loss-report.json', loss)
        write_new(staging / 'READY.json', canonical({
            'schema': 'owl-supplied-response-ready-1',
            'archive_sha256': digest(archive.read_bytes()),
            'report_sha256': digest(loss),
            'network_permitted': False,
        }))
        destination.mkdir(mode=0o700)
        published = []
        try:
            for name in ('context.owlpack', 'loss-report.json'):
                os.replace(staging / name, destination / name)
                published.append(destination / name)
            os.replace(staging / 'READY.json', destination / 'READY.json')
            published.append(destination / 'READY.json')
        except BaseException:
            for item in published:
                item.unlink(missing_ok=True)
            destination.rmdir()
            raise
    return {
        'status': 'supplied_visible_text_projected',
        'provider': provider,
        'message_count': len(envelope['messages']),
        'dropped_hidden_field_names': receipt['hidden_reasoning_field_names_dropped'],
        'full_response_lossless': False,
        'visible_text_lossless': True,
        'network_permitted': False,
        'provider_calls_attempted': 0,
    }
