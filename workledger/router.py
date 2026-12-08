"""Explicit offline N-source to N-destination OWL text routing.

Each route goes via a verified portable OWL envelope. This is deliberately
*not* native target session import, account migration or agent continuation.
Unsupported roles, tools and media are rejected at the target boundary.
"""
import hashlib
import os
import tempfile
from pathlib import Path

from .agent_jsonl import import_agent_session
from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .envelope import validate_envelope
from .moirai_chat import generic_to_owl, owl_to_generic
from .opencode_native import import_export as opencode_import
from .portable import _decode, canonical, digest
from .route_loss import ALLOWED, negotiate
from .route_support import require_capability
from .vendor_requests import PROVIDERS, build_request
from .wire_interop import import_wire

SOURCES = ('moirai-chat', 'codex-jsonl', 'claude-code-jsonl',
           'opencode-export', 'owlpack') + tuple('wire-' + p for p in PROVIDERS)
TARGETS = ('owlpack', 'moirai-chat') + tuple('request-' + p for p in PROVIDERS)
MAX_SOURCE = 12 * 1024 * 1024


def capabilities():
    return {
        'schema': 'owl-route-capabilities-1',
        'sources': list(SOURCES), 'targets': list(TARGETS),
        'intermediate': 'owl-context-envelope-1',
        'routing_architecture': 'source-adapter -> OWL -> destination-adapter',
        'n_to_n_rule': 'capability-negotiated; not all content/role pairs are valid',
        'text_or_verified_inert_evidence_only': True,
        'destination_native_resume': False, 'consumer_account_migration': False,
        'automatic_tool_replay': False, 'network_permitted': False,
        'default_loss_policy': 'reject-unacknowledged',
        'explicit_loss_categories': list(ALLOWED),
    }


def _source(path, limit):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError('source must be explicit, regular local file')
    with p.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('source exceeds byte limit')
    return raw


def _parse(source_kind, source_file, goal):
    if source_kind not in SOURCES:
        raise ValueError('unsupported source route')
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('explicit OWL goal required')
    raw = _source(source_file, MAX_SOURCE)
    sha = hashlib.sha256(raw).hexdigest()
    if source_kind == 'owlpack':
        env, assets, _ = unpack_bundle(source_file)
        if assets:
            raise ValueError('text-only route cannot import media archive')
        validate_envelope(env)
        if env['goal'] != goal:
            raise ValueError('OWL goal mismatch: do not overwrite archived objective')
        report = {'schema': 'owl-route-import-1', 'origin': 'verified-owl-v2',
                  'source_sha256': sha, 'omitted_content': False}
        return env, report, raw, raw
    if source_kind == 'moirai-chat':
        env, report = generic_to_owl(raw, goal)
    elif source_kind in ('codex-jsonl', 'claude-code-jsonl'):
        agent = 'codex' if source_kind == 'codex-jsonl' else 'claude-code'
        env, report = import_agent_session(agent, source_file, goal)
    elif source_kind == 'opencode-export':
        env, report = opencode_import(_decode(raw), goal)
    else:
        env, report = import_wire(source_kind.removeprefix('wire-'), _decode(raw), goal)
    validate_envelope(env)
    # A source-content warning stays visible in the output receipt. OWL never
    # claims those native metadata fields were retained in its text envelope.
    return env, report, None, raw


def _project(env, target_kind, model, include_goal):
    if target_kind == 'owlpack':
        if model is not None or include_goal:
            raise ValueError('model/include-goal not applicable to OWL destination')
        return None, {
            'destination': 'owl-v2-offline', 'native_session_imported': False,
            'text_preserved': True, 'goal_injected': False,
            'runtime_resume_verified': False, 'network_permitted': False}
    if not isinstance(model, str) or not model.strip():
        raise ValueError('target model must be explicitly selected')
    if target_kind == 'moirai-chat':
        chat, loss = owl_to_generic(env, model, include_goal=include_goal)
        return canonical(chat), dict(loss,
            native_session_imported=False, runtime_resume_verified=False,
            network_permitted=False)
    if target_kind.startswith('request-'):
        provider = target_kind.removeprefix('request-')
        if provider not in PROVIDERS:
            raise ValueError('unsupported destination provider')
        if include_goal:
            raise ValueError('provider API request already includes goal explicitly')
        result = build_request(env, provider, model)
        if result['network_permitted'] is not False:
            raise ValueError('live model invocation forbidden')
        return canonical(result), {
            'destination': provider + '-inert-api-request',
            'text_preserved_in_request': True,
            'goal_injected': True,
            'native_session_imported': False, 'runtime_resume_verified': False,
            'provider_calls_made': 0, 'network_permitted': False,
        }
    raise ValueError('unsupported destination route')


def route(source_kind, source_file, goal, target_kind, target_dir, *,
          model=None, include_goal=False, allow_loss=(),
          required_capability='offline-text'):
    if source_kind not in SOURCES or target_kind not in TARGETS:
        raise ValueError('unsupported route endpoint')
    require_capability(source_kind, target_kind, required_capability)
    if type(include_goal) is not bool:
        raise ValueError('invalid include-goal flag')
    env, source_loss, original_pack, source_bytes = _parse(source_kind, source_file, goal)
    if _source(source_file, MAX_SOURCE) != source_bytes:
        raise ValueError('source changed during route import')
    payload, target_loss = _project(env, target_kind, model, include_goal)
    loss_policy = negotiate(source_kind, source_loss, target_kind, target_loss, allow_loss)
    with tempfile.TemporaryDirectory(prefix='.owl-route-pack-') as tmp:
        archive = Path(tmp) / 'context.owlpack'
        if original_pack is None:
            pack_bundle(env, {}, archive)
        else:
            archive.write_bytes(original_pack)
        verified, assets, _ = unpack_bundle(archive)
        if verified != env or assets:
            raise ValueError('intermediate OWL verification failed')
        files = {'context.owlpack': archive.read_bytes()}
        if source_kind != 'owlpack':
            files['source.original'] = source_bytes
        if payload is not None:
            files['target.json'] = payload
        report = {
            'schema': 'owl-route-loss-1', 'source_adapter': source_kind,
            'target_adapter': target_kind,
            'source_loss_receipt': source_loss,
            'target_loss_receipt': target_loss,
            'loss_policy': loss_policy,
            'source_messages': len(env['messages']),
            'original_archived': source_kind == 'owlpack',
            'source_evidence_preserved': True,
            'source_bytes_sha256': digest(source_bytes),
            'intermediate_verified': True,
            'native_destination_resume_verified': False,
            'live_inference_performed': False,
            'network_permitted': False,
        }
        files['loss-report.json'] = canonical(report)
        _publish(target_dir, files)
    return {
        'status': 'staged_verified_offline', 'source': source_kind,
        'destination': target_kind, 'messages': len(env['messages']),
        'target_artifact': 'target.json' if payload is not None else 'context.owlpack',
        'runtime_resumed': False, 'network_permitted': False,
        'acknowledged_losses': loss_policy['required_acknowledgements'],
    }


def _publish(output, files):
    """Write a private new directory and marker last; never overwrite."""
    path = Path(output)
    if path.exists() or path.is_symlink():
        raise FileExistsError('target already exists')
    if path.parent.is_symlink():
        raise ValueError('symlink output parent rejected')
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-route-stage-', dir=path.parent) as d:
        stage = Path(d)
        for name, data in files.items():
            (stage / name).write_bytes(data)
            os.chmod(stage / name, 0o600)
        ready = canonical({
            'schema': 'owl-route-ready-1', 'files': {
                n: digest(data) for n, data in files.items()},
            'network_permitted': False,
        })
        (stage / 'READY.json').write_bytes(ready)
        os.chmod(stage / 'READY.json', 0o600)
        path.mkdir(mode=0o700)
        moved = []
        try:
            for name in files:
                os.replace(stage / name, path / name)
                moved.append(path / name)
            os.replace(stage / 'READY.json', path / 'READY.json')
        except BaseException:
            for item in moved:
                item.unlink(missing_ok=True)
            path.rmdir()
            raise


def verify(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('invalid route output directory')
    names = {p.name for p in root.iterdir()}
    if names not in (
        {'context.owlpack', 'loss-report.json', 'READY.json'},
        {'context.owlpack', 'target.json', 'loss-report.json', 'READY.json'},
        {'context.owlpack', 'source.original', 'loss-report.json', 'READY.json'},
        {'context.owlpack', 'source.original', 'target.json', 'loss-report.json', 'READY.json'}
    ):
        raise ValueError('unexpected files in route output')
    contents = {}
    for name in names:
        contents[name] = _source(root / name, MAX_SOURCE)
    ready = _decode(contents['READY.json'])
    if not isinstance(ready, dict) or set(ready) != {
            'schema', 'files', 'network_permitted'} or (
            ready['schema'] != 'owl-route-ready-1' or
            ready['network_permitted'] is not False or
            set(ready['files']) != names - {'READY.json'}):
        raise ValueError('invalid route manifest')
    if any(digest(contents[name]) != expected for name, expected in ready['files'].items()):
        raise ValueError('route payload integrity mismatch')
    env, assets, _ = unpack_bundle(root / 'context.owlpack')
    if assets:
        raise ValueError('unexpected route binary evidence')
    loss = _decode(contents['loss-report.json'])
    if not isinstance(loss, dict) or set(loss) != {
            'schema', 'source_adapter', 'target_adapter', 'source_loss_receipt',
            'target_loss_receipt', 'loss_policy', 'source_messages', 'original_archived',
            'source_evidence_preserved', 'source_bytes_sha256',
            'intermediate_verified', 'native_destination_resume_verified',
            'live_inference_performed', 'network_permitted'} or (
            loss['schema'] != 'owl-route-loss-1' or
            loss['source_messages'] != len(env['messages']) or
            loss['source_evidence_preserved'] is not True or
            not isinstance(loss['source_bytes_sha256'], str) or
            loss['intermediate_verified'] is not True or
            loss['native_destination_resume_verified'] is not False or
            loss['live_inference_performed'] is not False or
            loss['network_permitted'] is not False):
        raise ValueError('invalid route loss receipt')
    src_kind = loss['source_adapter']
    if src_kind not in SOURCES or (loss['original_archived'] is not (src_kind == 'owlpack')):
        raise ValueError('source evidence origin mismatch')
    if src_kind == 'owlpack':
        if 'source.original' in contents or digest(contents['context.owlpack']) != loss['source_bytes_sha256']:
            raise ValueError('OWL source archive evidence mismatch')
        expected_src_loss = _parse(src_kind, root / 'context.owlpack', env['goal'])[1]
    else:
        if 'source.original' not in contents or digest(contents['source.original']) != loss['source_bytes_sha256']:
            raise ValueError('missing or altered original source evidence')
        check_env, expected_src_loss, _, _ = _parse(src_kind, root / 'source.original', env['goal'])
        if check_env != env:
            raise ValueError('source evidence does not reproduce OWL context')
    if expected_src_loss != loss['source_loss_receipt']:
        raise ValueError('source evidence receipt mismatch')
    kind = loss['target_adapter']
    target_receipt = loss['target_loss_receipt']
    policy = loss['loss_policy']
    if not isinstance(policy, dict):
        raise ValueError('invalid loss policy')
    expected_policy = negotiate(loss['source_adapter'], loss['source_loss_receipt'],
                                kind, target_receipt,
                                policy.get('allowed_acknowledgements', []))
    if policy != expected_policy:
        raise ValueError('loss policy receipt mismatch')
    if (loss['source_adapter'] not in SOURCES or kind not in TARGETS or
            not isinstance(target_receipt, dict) or
            target_receipt.get('native_session_imported') is not False or
            target_receipt.get('runtime_resume_verified') is not False or
            target_receipt.get('network_permitted') is not False):
        raise ValueError('unsupported capability claims in route receipt')
    if kind == 'owlpack':
        if 'target.json' in contents:
            raise ValueError('unexpected target file')
        _, expected_receipt = _project(env, 'owlpack', None, False)
        if target_receipt != expected_receipt:
            raise ValueError('OWL route target receipt mismatch')
    elif kind == 'moirai-chat':
        if 'target.json' not in contents:
            raise ValueError('missing chat target')
        expected, expected_loss = owl_to_generic(
            env, target_receipt['target_model'],
            include_goal=target_receipt['goal_injected_as_new_user_turn'])
        if contents['target.json'] != canonical(expected) or (
                target_receipt != dict(expected_loss, native_session_imported=False,
                                       runtime_resume_verified=False,
                                       network_permitted=False)):
            raise ValueError('route chat projection mismatch')
    elif kind.startswith('request-'):
        if 'target.json' not in contents:
            raise ValueError('missing request target')
        request = _decode(contents['target.json'])
        if request.get('provider') != kind.removeprefix('request-'):
            raise ValueError('provider mismatch')
        # Recalculate target from the declared model; never trust the receipt
        model = request.get('body', {}).get('model')
        if not isinstance(model, str):
            if request['provider'] == 'gemini':
                model = request['body']['contents'] and request['endpoint'].split('/models/')[1].split(':')[0]
            else:
                raise ValueError('missing model in request')
        recomputed = build_request(env, request['provider'], model)
        if canonical(request) != canonical(recomputed):
            raise ValueError('route provider request mismatch')
        _, expected_receipt = _project(env, kind, model, False)
        if target_receipt != expected_receipt:
            raise ValueError('route provider receipt mismatch')
    else:
        raise ValueError('invalid route destination')
    return {'status': 'verified', 'messages': len(env['messages']),
            'source': loss['source_adapter'], 'destination': kind,
            'runtime_resumed': False, 'network_permitted': False}
