"""One-command, entirely offline Claude Code -> OWL -> Codex FILE handoff.

Combines already independently verified, explicit-loss primitives. No
Codex/Claude agent is started, no user stores modified, no model API called,
no tools replayed. The final file is NOT a proven resumable Codex session.

Real native source JSONL and full OWL artifacts remain private PLAINTEXT.
"""
import os
from pathlib import Path
import shutil
import stat
import tempfile

from .assets import unpack_bundle
from .claude_visible_projection import export_claude_visible, verify_claude_visible
from .codex_history_candidate import stage_candidate, verify_candidate
from .native_export import export_native, verify_native
from .portable import _decode, canonical, digest
from .router import _source, route, verify as verify_route
from .route_bundle import unpack_route, verify_bundle
from .text_handoff import export_text_handoff, verify_text_handoff

SCHEMA = 'owl-claude-to-codex-offline-handoff-1'
DIRS = {
    'claude-visible', 'text-projection', 'generic-route',
    'codex-native', 'codex-candidate'
}
FILES = DIRS | {'handoff-receipt.json'}
MAX_REPORT = 65536
MAX_ARTIFACT = 32 * 1024 * 1024


def _regular_directory(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir() or not stat.S_ISDIR(path.stat().st_mode):
        raise ValueError('expected private regular output directory')
    return path


def _derive(folder):
    root = _regular_directory(folder)
    if {item.name for item in root.iterdir()} not in (DIRS, FILES):
        raise ValueError('incomplete or unexpected handoff stages')
    for name in DIRS:
        _regular_directory(root / name)

    claude = verify_claude_visible(root / 'claude-visible')
    text = verify_text_handoff(root / 'text-projection')
    generic = verify_route(root / 'generic-route')
    native = verify_native(root / 'codex-native')
    candidate = verify_candidate(root / 'codex-candidate')

    claude_archive = _source(root/'claude-visible'/'context.owlpack', MAX_ARTIFACT)
    projected_source = _source(root/'text-projection'/'source.owlpack', MAX_ARTIFACT)
    if claude_archive != projected_source:
        raise ValueError('original imported Claude OWL evidence changed before text projection')
    text_bytes = _source(root/'text-projection'/'text.owlpack', MAX_ARTIFACT)
    generic_owl = _source(root/'generic-route'/'context.owlpack', MAX_ARTIFACT)
    if text_bytes != generic_owl:
        raise ValueError('generic route source does not match verified text projection')

    with tempfile.TemporaryDirectory(prefix='.owl-handoff-link-') as d:
        temp = Path(d)
        archive = temp / 'codex-source.owlroute'
        native_route = _source(root/'codex-native'/'source.owlroute', MAX_ARTIFACT)
        archive.write_bytes(native_route)
        archive.chmod(0o600)
        verify_bundle(archive)
        snapshot = temp / 'source-route'
        unpack_route(archive, snapshot)
        if (_source(snapshot/'context.owlpack', MAX_ARTIFACT) != text_bytes or
                _source(snapshot/'target.json', MAX_ARTIFACT) !=
                _source(root/'generic-route'/'target.json', MAX_ARTIFACT)):
            raise ValueError('native conversion did not preserve generic text route')

    if (_source(root/'codex-native'/'native-session.jsonl', MAX_ARTIFACT) !=
            _source(root/'codex-candidate'/'original-native.jsonl', MAX_ARTIFACT) or
            _source(root/'codex-native'/'source.owlroute', MAX_ARTIFACT) !=
            _source(root/'codex-candidate'/'source.owlroute', MAX_ARTIFACT)):
        raise ValueError('Codex candidate source evidence differs from verified native package')

    claude_env, _, _ = unpack_bundle(root/'claude-visible'/'context.owlpack')
    text_env, _, _ = unpack_bundle(root/'text-projection'/'text.owlpack')
    if (claude_env['messages'] != text_env['messages'] or
            claude_env['goal'] != text_env['goal'] or
            claude['source_prefix_verified'] <= 0 or
            text['tool_evidence_not_transferred'] <= 0 or
            generic['source'] != 'owlpack' or
            generic['destination'] != 'moirai-chat' or
            native['format'] != 'codex' or
            candidate['messages'] != native['messages'] or
            native['messages'] != len(text_env['messages']) + 1):
        raise ValueError('cross-stage source, message or loss provenance mismatch')

    return {
        'schema': SCHEMA,
        'source': 'selected-claude-code-native-jsonl',
        'destination': 'codex-native-file-only',
        'source_visible_messages': len(claude_env['messages']),
        'original_route_prefix_verified': claude['source_prefix_verified'],
        'text_messages_preserved': len(text_env['messages']),
        'source_tool_records_not_transferred':text['tool_evidence_not_transferred'],
        'codex_native_messages': native['messages'],
        'codex_candidate_events_verified': candidate['event_msg_visible_messages'],
        'claude_archive_sha256':digest(claude_archive),
        'text_archive_sha256':digest(text_bytes),
        'codex_native_jsonl_sha256':digest(
            _source(root/'codex-native'/'native-session.jsonl', MAX_ARTIFACT)),
        'codex_candidate_jsonl_sha256':digest(
            _source(root/'codex-candidate'/'candidate-session.jsonl', MAX_ARTIFACT)),
        'explicit_metadata_loss_acknowledged': True,
        'explicit_plaintext_evidence_acknowledged': True,
        'explicit_tool_loss_acknowledged': True,
        'raw_native_source_stored_unencrypted': True,
        'tool_executions_replayed': False,
        'destination_native_store_modified': False,
        'codex_runtime_resumed': False,
        'real_model_inference_performed': False,
        'tool_effects_or_filesystem_state_migrated': False,
        'sender_cryptographically_authenticated': False,
        'network_permitted': False,
    }


def create_handoff(native_jsonl, source_route, goal, moirai_binary,
                   new_output, *, model='gpt-5',
                   acknowledge_loss=False, acknowledge_plaintext=False,
                   acknowledge_tool_loss=False):
    if (acknowledge_loss is not True or acknowledge_plaintext is not True or
            acknowledge_tool_loss is not True):
        raise ValueError('require --acknowledge-loss, --acknowledge-plaintext, '
                         'and --acknowledge-tool-loss')
    if not isinstance(model,str) or not model.strip() or len(model)>128:
        raise ValueError('invalid offline Codex model label')
    target = Path(new_output)
    if target.exists() or target.is_symlink():
        raise FileExistsError('refuse existing handoff directory')
    if not target.is_absolute():
        raise ValueError('explicit absolute handoff path required')
    if target.parent.is_symlink():
        raise ValueError('output parent symlink refused')
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.parent.is_dir():
        raise ValueError('output parent invalid')

    temp = Path(tempfile.mkdtemp(prefix='.owl-claude-codex-', dir=target.parent))
    os.chmod(temp, 0o700)
    published = False
    try:
        export_claude_visible(
            native_jsonl, goal, temp/'claude-visible',
            acknowledge_loss=True, acknowledge_plaintext=True,
            verified_route_directory=source_route)
        verify_claude_visible(temp/'claude-visible')
        export_text_handoff(
            temp/'claude-visible'/'context.owlpack',temp/'text-projection',
            acknowledge_tool_loss=True)
        verify_text_handoff(temp/'text-projection')
        route('owlpack',temp/'text-projection'/'text.owlpack',goal,'moirai-chat',
              temp/'generic-route',model=model,include_goal=True)
        verify_route(temp/'generic-route')
        export_native(temp/'generic-route','codex',moirai_binary,temp/'codex-native')
        verify_native(temp/'codex-native')
        stage_candidate(temp/'codex-native',temp/'codex-candidate')
        verify_candidate(temp/'codex-candidate')

        report = _derive(temp)
        receipt = temp / 'handoff-receipt.json'
        with receipt.open('xb') as file:
            file.write(canonical(report))
        receipt.chmod(0o600)
        # Validate the complete staged package, including its final receipt,
        # before publishing a directory that other processes may consume.
        verify_handoff(temp)
        if target.exists() or target.is_symlink():
            raise FileExistsError('handoff destination appeared during creation')
        # One filesystem rename: no half-populated target visible to readers.
        os.rename(temp,target)
        published = True
        verified = verify_handoff(target)
        return {'status':verified['status'],
                'source_visible_messages':report['source_visible_messages'],
                'source_tool_records_not_transferred':report['source_tool_records_not_transferred'],
                'codex_native_messages':report['codex_native_messages'],
                'codex_runtime_resumed':False,
                'network_permitted':False}
    finally:
        if not published and temp.exists():
            shutil.rmtree(temp)


def verify_handoff(directory):
    root = _regular_directory(directory)
    if {item.name for item in root.iterdir()} != FILES:
        raise ValueError('unexpected handoff inventory')
    for name in DIRS:
        _regular_directory(root/name)
    report = _decode(_source(root/'handoff-receipt.json',MAX_REPORT))
    if not isinstance(report,dict) or report.get('schema') != SCHEMA:
        raise ValueError('invalid handoff receipt')
    expected = _derive(root)
    if report != expected:
        raise ValueError('handoff receipt does not match independently verified stages')
    return {'status':'verified_offline_handoff',
            'source_visible_messages':expected['source_visible_messages'],
            'source_tool_records_not_transferred':expected['source_tool_records_not_transferred'],
            'codex_native_messages':expected['codex_native_messages'],
            'codex_runtime_resumed':False,
            'network_permitted':False}
