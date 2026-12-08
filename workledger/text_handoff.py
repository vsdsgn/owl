"""Explicit, evidence-preserving loss of OWL tool records for text destinations.

Never replays tools or claims the target has any source filesystem effects.
Keep complete original OWL archive alongside a separately verified pure
message projection. Users must opt into losing tool evidence at the target.
"""
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .portable import canonical, _decode, digest
from .router import _publish, _source

SCHEMA = 'owl-text-handoff-loss-v1'
FILES = frozenset(('source.owlpack', 'text.owlpack', 'loss-report.json', 'READY.json'))
TEXT_SOURCE = 'owl-explicit-loss-text-only-handoff'


def _read_bundle_bytes(raw, temp, name):
    file = temp / name
    file.write_bytes(raw)
    file.chmod(0o600)
    envelope, assets, _ = unpack_bundle(file)
    if assets or envelope['attachments']:
        raise ValueError('text projection refuses attachments or embedded assets')
    return envelope


def _project(envelope, source_sha256, text_sha256):
    tool_records = envelope['tool_events']
    if any(record['status'] not in ('completed', 'failed') for record in tool_records):
        raise ValueError('unfinished tool state cannot be acknowledged as complete')
    if not tool_records:
        raise ValueError('source has no tool evidence to project away')
    projected = dict(envelope,
        source=TEXT_SOURCE,
        tool_events=[],
        attachments=[])
    receipt = {
        'schema': SCHEMA,
        'source_owlpack_sha256':source_sha256,
        'text_owlpack_sha256':text_sha256,
        'source_messages':len(envelope['messages']),
        'text_messages':len(projected['messages']),
        'tool_events_not_transferred':len(tool_records),
        'source_goal_sha256':digest(envelope['goal'].encode('utf-8')),
        'source_adapter':envelope['source'],
        'text_only_source_adapter':TEXT_SOURCE,
        'explicit_tool_loss_acknowledged':True,
        'tool_arguments_replayed':False,
        'tool_results_replayed':False,
        'filesystem_effects_transferred':False,
        'native_agent_state_transferred':False,
        'sender_authenticated':False,
        'network_permitted':False,
    }
    return projected, receipt


def export_text_handoff(source_owlpack, new_directory, *,
                        acknowledge_tool_loss=False):
    if acknowledge_tool_loss is not True:
        raise ValueError('explicit --acknowledge-tool-loss required')
    target = Path(new_directory)
    if target.exists() or target.is_symlink():
        raise FileExistsError('text handoff output must be a new directory')
    original_bytes = _source(source_owlpack, MAX_ZIP_BYTES)
    with tempfile.TemporaryDirectory(prefix='.owl-text-handoff-') as tmp:
        workspace = Path(tmp)
        original = _read_bundle_bytes(original_bytes, workspace, 'original.owlpack')
        draft, _ = _project(original, digest(original_bytes), None)
        generated = workspace/'generated.owlpack'
        pack_bundle(draft, {}, generated)
        output_bytes = _source(generated, MAX_ZIP_BYTES)
        expected, receipt = _project(original, digest(original_bytes), digest(output_bytes))
        result = _read_bundle_bytes(output_bytes, workspace, 'projected.owlpack')
        if result != expected:
            raise ValueError('text handoff output is not a deterministic projection')
        _publish(target, {
            'source.owlpack':original_bytes,
            'text.owlpack':output_bytes,
            'loss-report.json':canonical(receipt),
        })
    return {'status':'verified_text_handoff_staged',
        'messages':len(original['messages']),
        'tool_evidence_not_transferred':len(original['tool_events']),
        'native_state_migrated':False,'network_permitted':False}


def verify_text_handoff(directory):
    folder=Path(directory)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('invalid text handoff directory')
    if {f.name for f in folder.iterdir()} != FILES:
        raise ValueError('unexpected text handoff file inventory')
    ready=_decode(_source(folder/'READY.json',8192))
    src=_source(folder/'source.owlpack',MAX_ZIP_BYTES)
    target=_source(folder/'text.owlpack',MAX_ZIP_BYTES)
    receipt=_decode(_source(folder/'loss-report.json',100000))
    files={'source.owlpack':src,'text.owlpack':target,
           'loss-report.json':canonical(receipt)}
    if (not isinstance(ready,dict) or
        set(ready) != {'schema','files','network_permitted'} or
        ready['schema'] != 'owl-route-ready-1' or
        ready['network_permitted'] is not False or
        ready['files'] != {n:digest(v) for n,v in files.items()}):
        raise ValueError('text handoff READY integrity mismatch')
    if not isinstance(receipt,dict) or receipt.get('schema') != SCHEMA:
        raise ValueError('text handoff loss receipt invalid')
    with tempfile.TemporaryDirectory(prefix='.owl-text-handoff-verify-') as tmp:
        workspace=Path(tmp)
        original=_read_bundle_bytes(src,workspace,'source.owlpack')
        actual=_read_bundle_bytes(target,workspace,'destination.owlpack')
        expected, expected_receipt = _project(original, digest(src), digest(target))
        if actual != expected:
            raise ValueError('text messages or source metadata mismatch')
        if receipt != expected_receipt:
            raise ValueError('text handoff loss receipt mismatch')
    return {'status':'verified','messages':len(original['messages']),
        'tool_evidence_not_transferred':len(original['tool_events']),
        'native_state_migrated':False,'network_permitted':False}
