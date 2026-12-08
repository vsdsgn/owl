"""One fixed synthetic OpenRouter reply recovery from trusted shape receipt.

This is NOT a general content recovery, live API client or full response import:
only the known marker whose SHA-256 matches the recorded provider text hash is
reconstructed. Reasoning details are explicitly counted as lost, not exposed.
"""
import hashlib
import json
import os
import tempfile
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .openrouter_probe import ALLOWED_MODEL, SYNTHETIC_ENVELOPE, dry_run
from .portable import _decode, canonical, digest
from .vendor_requests import build_request

MARKER = 'OWL_REAL_PROVIDER_HANDOFF_OK'
TARGETS = ('openai', 'openrouter', 'anthropic', 'gemini')
EXPECTED_MESSAGE_SHAPE = {
    'role': 'string-nonempty',
    'content': 'string-nonempty',
    'reasoning': 'null',
    'reasoning_details': 'array-nonempty',
    'refusal': 'null',
}


def _bounded_json(path, max_size=65536):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or unsafe diagnostic file')
    with path.open('rb') as stream:
        payload = stream.read(max_size + 1)
    if len(payload) > max_size:
        raise ValueError('diagnostic file exceeds size limit')
    obj = _decode(payload)
    if not isinstance(obj, dict):
        raise ValueError('invalid diagnostic JSON')
    return obj


def verified_marker_from_shape(attempt, shape):
    """Verify only expected fixed, synthetic text; never guess arbitrary text."""
    if (attempt.get('state') != 'OUTCOME_UNKNOWN_UNTIL_RECONCILED' or
            attempt.get('model') != ALLOWED_MODEL or
            attempt.get('one_post_no_retry') is not True or
            attempt.get('max_output_tokens') != 48 or
            attempt.get('provider_key_policy') != '$50/month, NOT a lifetime cap' or
            attempt.get('request_sha256') != dry_run()['request_sha256']):
        raise ValueError('missing expected existing-key one-shot attempt evidence')
    if (shape.get('schema') != 'owl-provider-shape-1' or
            shape.get('model') != ALLOWED_MODEL or
            shape.get('choices_count') != 1 or
            shape.get('finish_reason') != 'stop' or
            shape.get('message_shape') != EXPECTED_MESSAGE_SHAPE or
            shape.get('assistant_text_chars') != len(MARKER) or
            shape.get('assistant_text_sha256') != hashlib.sha256(MARKER.encode()).hexdigest()):
        raise ValueError('provider response does not prove expected synthetic marker')
    for field in ('response_sha256',):
        value = shape.get(field)
        if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            raise ValueError('invalid provider response digest')
    cost = shape.get('reported_cost_usd')
    if type(cost) not in (float, int) or not 0 <= cost <= 0.01:
        raise ValueError('missing or oversized one-call cost evidence')
    tokens = ('prompt_tokens', 'completion_tokens')
    if any(type(shape.get(k)) is not int or shape[k] < 0 for k in tokens):
        raise ValueError('invalid token accounting')
    envelope = {
        **SYNTHETIC_ENVELOPE,
        'messages': SYNTHETIC_ENVELOPE['messages'] + [{'role': 'assistant', 'content': MARKER}],
    }
    receipt = {
        'schema': 'owl-openrouter-known-marker-recovery-1',
        'evidence_scope': 'provider-shape-hash-matched-fixed-synthetic-marker',
        'model_requested': ALLOWED_MODEL,
        'original_response_sha256': shape['response_sha256'],
        'recovered_text_sha256': shape['assistant_text_sha256'],
        'provider_reported_cost_usd': cost,
        'provider_reported_prompt_tokens': shape['prompt_tokens'],
        'provider_reported_completion_tokens': shape['completion_tokens'],
        'reasoning_details_present_unpreserved': True,
        'raw_response_available': False,
        'original_response_reconstructable': False,
        'full_response_lossless': False,
        'response_origin_cryptographically_authenticated': False,
        'network_permitted': False,
        'provider_calls_attempted': 0,
    }
    return envelope, receipt


def recover_synthetic_marker(evidence_dir, destination_dir):
    evidence = Path(evidence_dir)
    if evidence.is_symlink() or not evidence.is_dir():
        raise ValueError('invalid evidence folder')
    attempt = _bounded_json(evidence / 'attempt.json')
    shape = _bounded_json(evidence / 'provider-shape.json')
    envelope, receipt = verified_marker_from_shape(attempt, shape)
    destination = Path(destination_dir)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-shape-recovery-', dir=destination.parent) as work:
        root = Path(work)
        archive = root / 'context.owlpack'
        pack_bundle(envelope, {}, archive)
        verified, assets, _ = unpack_bundle(archive)
        if verified != envelope or assets:
            raise ValueError('reconstructed OWL archive verification failed')
        report_data = canonical(receipt)
        write_new(root / 'loss-report.json', report_data)
        ready_data = canonical({
            'schema': 'owl-openrouter-known-marker-ready-1',
            'archive_sha256': digest(archive.read_bytes()),
            'loss_report_sha256': digest(report_data),
            'network_permitted': False,
        })
        destination.mkdir(mode=0o700)
        moved = []
        try:
            for filename in ('context.owlpack', 'loss-report.json'):
                os.replace(root / filename, destination / filename)
                moved.append(destination / filename)
            write_new(destination / 'READY.json', ready_data)
        except BaseException:
            for item in moved:
                item.unlink(missing_ok=True)
            destination.rmdir()
            raise
    return {'status': 'fixed_synthetic_marker_recovered',
            'message_count': len(envelope['messages']),
            'reasoning_details_present_unpreserved': True,
            'network_permitted': False,
            'paid_provider_calls_attempted': 0}


def project_targets(archive_path, output_directory):
    envelope, assets, _ = unpack_bundle(archive_path)
    if assets:
        raise ValueError('text-only provider projection refuses attachments')
    target = Path(output_directory)
    target.mkdir(mode=0o700)
    written = []
    try:
        for provider in TARGETS:
            request = build_request(envelope, provider, 'fixture-synthetic-model', max_output_tokens=32)
            output = target / (provider + '.json')
            write_new(output, canonical(request))
            written.append(output)
    except BaseException:
        for item in written:
            item.unlink(missing_ok=True)
        target.rmdir()
        raise
    return {'status': 'inert_provider_requests_ready', 'providers': list(TARGETS),
            'history_messages': len(envelope['messages']),
            'network_permitted': False, 'paid_provider_calls_attempted': 0}


def accept_evidence(evidence_dir, new_output_dir):
    """Archive the fixed-marker proof plus four inert continuations together.

    This accepts only the known hash-verified synthetic response, never an
    arbitrary historical conversation or unverified provider identity.
    """
    evidence = Path(evidence_dir)
    if evidence.is_symlink() or not evidence.is_dir():
        raise ValueError('invalid local diagnostic evidence directory')
    attempt_bytes = canonical(_bounded_json(evidence / 'attempt.json'))
    shape_bytes = canonical(_bounded_json(evidence / 'provider-shape.json'))
    # Validate the source completely before claiming the new destination.
    verified_marker_from_shape(_decode(attempt_bytes), _decode(shape_bytes))

    target = Path(new_output_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-real-evidence-', dir=target.parent) as d:
        stage = Path(d)
        source = stage / 'source'
        source.mkdir(mode=0o700)
        write_new(source / 'attempt.json', attempt_bytes)
        write_new(source / 'provider-shape.json', shape_bytes)
        recover_synthetic_marker(source, stage / 'recovered')
        project_targets(stage / 'recovered' / 'context.owlpack', stage / 'requests')
        manifest = {
            'schema': 'owl-real-synthetic-acceptance-1',
            'status': 'hash_verified_fixed_synthetic_marker',
            'evidence_sha256': {
                'attempt.json': digest(attempt_bytes),
                'provider-shape.json': digest(shape_bytes),
            },
            'verified_source_receipt': {
                'context.owlpack': digest((stage / 'recovered' / 'context.owlpack').read_bytes()),
                'loss-report.json': digest((stage / 'recovered' / 'loss-report.json').read_bytes()),
            },
            'requests_sha256': {
                p: digest((stage / 'requests' / (p + '.json')).read_bytes())
                for p in TARGETS
            },
            'source_response_authenticated': False,
            'raw_response_available': False,
            'reasoning_details_present_unpreserved': True,
            'paid_provider_calls_attempted': 0,
            'network_permitted': False,
        }
        report = canonical(manifest)
        write_new(stage / 'acceptance.json', report)
        ready = canonical({
            'schema': 'owl-real-synthetic-acceptance-ready-1',
            'acceptance_sha256': digest(report),
            'network_permitted': False,
        })
        target.mkdir(mode=0o700)
        moved = []
        try:
            for part in ('source', 'recovered', 'requests', 'acceptance.json'):
                os.replace(stage / part, target / part)
                moved.append(target / part)
            write_new(target / 'READY.json', ready)
        except BaseException:
            import shutil
            for p in moved:
                if p.is_dir():
                    shutil.rmtree(p)
                else:
                    p.unlink(missing_ok=True)
            target.rmdir()
            raise
    return {
        'status': 'hash_verified_fixed_synthetic_marker',
        'requests': list(TARGETS),
        'network_permitted': False,
        'paid_provider_calls_attempted': 0,
        'source_response_authenticated': False,
        'reasoning_details_present_unpreserved': True,
    }


def verify_accepted_evidence(directory):
    """Check archive plus every inert request after copying the whole batch."""
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid acceptance directory')
    if {x.name for x in root.iterdir()} != {
            'source', 'recovered', 'requests', 'acceptance.json', 'READY.json'}:
        raise ValueError('missing or unexpected acceptance artifacts')
    for p in root.rglob('*'):
        if p.is_symlink():
            raise ValueError('unsafe symlink in acceptance package')
    manifest = _bounded_json(root / 'acceptance.json')
    ready = _bounded_json(root / 'READY.json')
    if (ready.get('schema') != 'owl-real-synthetic-acceptance-ready-1' or
            ready.get('network_permitted') is not False or
            ready.get('acceptance_sha256') != digest((root / 'acceptance.json').read_bytes())):
        raise ValueError('acceptance READY checksum mismatch')
    if (manifest.get('schema') != 'owl-real-synthetic-acceptance-1' or
            manifest.get('source_response_authenticated') is not False or
            manifest.get('paid_provider_calls_attempted') != 0 or
            manifest.get('network_permitted') is not False):
        raise ValueError('invalid acceptance manifest')
    if {p.name for p in (root / 'source').iterdir()} != {'attempt.json', 'provider-shape.json'}:
        raise ValueError('invalid acceptance source evidence')
    attempt_bytes = (root / 'source' / 'attempt.json').read_bytes()
    shape_bytes = (root / 'source' / 'provider-shape.json').read_bytes()
    if len(attempt_bytes) > 65536 or len(shape_bytes) > 65536:
        raise ValueError('oversized acceptance source proof')
    if manifest.get('evidence_sha256') != {
        'attempt.json': digest(attempt_bytes),
        'provider-shape.json': digest(shape_bytes),
    }:
        raise ValueError('acceptance source checksum mismatch')
    expected, _ = verified_marker_from_shape(_decode(attempt_bytes), _decode(shape_bytes))
    recovered = root / 'recovered'
    if {p.name for p in recovered.iterdir()} != {'context.owlpack', 'loss-report.json', 'READY.json'}:
        raise ValueError('invalid recovered archive inventory')
    archive, assets, _ = unpack_bundle(recovered / 'context.owlpack')
    if archive != expected or assets:
        raise ValueError('acceptance archive does not match the evidence')
    if manifest.get('verified_source_receipt') != {
        'context.owlpack': digest((recovered / 'context.owlpack').read_bytes()),
        'loss-report.json': digest((recovered / 'loss-report.json').read_bytes()),
    }:
        raise ValueError('acceptance recovered archive/report checksum mismatch')
    loss = _bounded_json(recovered / 'loss-report.json')
    proof = _bounded_json(recovered / 'READY.json')
    if (proof.get('archive_sha256') != manifest['verified_source_receipt']['context.owlpack'] or
            proof.get('loss_report_sha256') != manifest['verified_source_receipt']['loss-report.json'] or
            loss.get('reasoning_details_present_unpreserved') is not True or
            loss.get('raw_response_available') is not False):
        raise ValueError('acceptance recovered archive READY mismatch')
    requests = root / 'requests'
    if {p.name for p in requests.iterdir()} != {p + '.json' for p in TARGETS}:
        raise ValueError('invalid provider request inventory')
    request_digests = {}
    for provider in TARGETS:
        request_name = provider + '.json'
        file = requests / request_name
        actual_bytes = file.read_bytes()
        if len(actual_bytes) > 65536:
            raise ValueError('oversized acceptance provider request')
        expected_request = canonical(build_request(
            archive, provider, 'fixture-synthetic-model', max_output_tokens=32))
        if actual_bytes != expected_request:
            raise ValueError('inert provider request does not match archive')
        request_digests[provider] = digest(actual_bytes)
    if manifest.get('requests_sha256') != request_digests:
        raise ValueError('acceptance provider request digests mismatch')
    return {
        'status': 'verified',
        'message_count': len(archive['messages']),
        'providers': list(TARGETS),
        'source_response_authenticated': False,
        'raw_response_available': False,
        'network_permitted': False,
        'provider_calls_attempted': 0,
    }
