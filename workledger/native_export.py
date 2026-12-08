"""Pinned Moirai native file handoff; no native agent runtime/credentials invoked.

Accepts an already verified, text-only OWL -> Moirai chat route. Produces a
portable native JSONL *file*, NOT an installed/resumed Codex or Claude session.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from .agent_jsonl import import_agent_session
from .assets import unpack_bundle
from .moirai_chat import parse_generic_chat
from .portable import _decode, canonical, digest
from .route_bundle import ARCHIVE_LIMIT, pack_route, unpack_route, verify_bundle
from .router import _publish, _source, verify as verify_route

FORMAT_TO_MOIRAI = {'codex': 'codex', 'claude-code': 'claude_code'}
PINNED_MOIRAI_SHA256 = '7932f5bf7d21558ce7286f938b3d5d6d3b27ed7b4443daace3feb782f83f939a'
MAX_EXE_BYTES = 24 * 1024 * 1024
MAX_NATIVE_BYTES = 12 * 1024 * 1024
SCHEMA = 'owl-native-file-evidence-1'
OUTPUT_FILES = {'native-session.jsonl', 'source.owlroute',
                'native-report.json', 'READY.json'}


def _pinned_binary(binary):
    path = Path(binary)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError('explicit regular absolute pinned Moirai binary required')
    mode = path.stat().st_mode
    if not stat.S_ISREG(mode) or not (mode & stat.S_IXUSR):
        raise ValueError('Moirai binary must be a regular executable')
    raw = _source(path, MAX_EXE_BYTES)
    if digest(raw) != PINNED_MOIRAI_SHA256:
        raise ValueError('Moirai binary SHA256 mismatch: unsigned/unreviewed release')
    # Return the exact verified bytes, not a mutable executable pathname.
    # The caller must execute a private copy of this snapshot.
    return raw


def _expected_chat(route_dir):
    state = verify_route(route_dir)
    if state['destination'] != 'moirai-chat':
        raise ValueError('native export requires already verified moirai-chat route')
    root = Path(route_dir)
    report = _decode(_source(root / 'loss-report.json', 100000))
    target_receipt = report['target_loss_receipt']
    if target_receipt['goal_injected_as_new_user_turn'] is not True:
        raise ValueError('native handoff requires explicitly injected OWL continuation goal')
    selected = _source(root / 'target.json', MAX_NATIVE_BYTES)
    _, messages = parse_generic_chat(selected)
    if not messages or any(m['role'] not in ('user', 'assistant') for m in messages):
        raise ValueError('native agent file supports user/assistant plain text only')
    if not messages[-1]['role'] == 'user':
        raise ValueError('continuation objective must be a final user turn')
    envelope, assets, _ = unpack_bundle(root / 'context.owlpack')
    if assets or len(messages) != len(envelope['messages']) + 1:
        raise ValueError('native goal injection message count mismatch')
    return messages, state


def _execute_moirai(binary, input_chat, fmt, output, isolated_home):
    # No direct execution fallback: the pinned converter must run without
    # network access, host home directories, or write access outside /work.
    bwrap = shutil.which('bwrap')
    if not bwrap:
        raise RuntimeError('bubblewrap is required for offline native export')
    tmp = input_chat.parent
    if output.parent != tmp or isolated_home.parent != tmp:
        raise ValueError('native converter paths must share isolated workspace')
    env = {'HOME': '/work/isolated-home', 'XDG_CONFIG_HOME': '/work/isolated-home',
           'XDG_DATA_HOME': '/work/isolated-home', 'XDG_CACHE_HOME': '/work/isolated-home',
           'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8'}
    command = [bwrap, '--unshare-net', '--unshare-pid', '--die-with-parent',
               '--ro-bind', '/usr', '/usr', '--ro-bind', '/bin', '/bin',
               '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
               '--proc', '/proc', '--dev-bind', '/dev', '/dev', '--tmpfs', '/tmp',
               '--bind', str(tmp), '/work', '--ro-bind', str(binary), '/moirai',
               '--chdir', '/work/isolated-home', '/moirai', 'convert',
               '/work/input.json', '--from', 'simple',
               '--to', FORMAT_TO_MOIRAI[fmt], '--out', '/work/native-session.jsonl']
    try:
        subprocess.run(command, cwd=str(isolated_home), env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=20, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        raise ValueError('sandboxed pinned Moirai native conversion failed') from None


def _compare_native(native_file, messages, fmt, goal):
    converted, assets = import_agent_session(fmt, native_file, goal)
    if assets is None:
        raise ValueError('invalid imported agent receipt')
    if converted['tool_events'] or converted['attachments'] or converted['messages'] != messages:
        raise ValueError('independent OWL reimport differs from source chat')
    return len(converted['messages'])


def export_native(route_dir, native_format, moirai_binary, destination):
    if native_format not in FORMAT_TO_MOIRAI:
        raise ValueError('unsupported experimental native format')
    target = Path(destination)
    if target.exists() or target.is_symlink():
        raise FileExistsError('native export destination already exists')
    with tempfile.TemporaryDirectory(prefix='.owl-native-convert-') as folder:
        tmp = Path(folder)
        # One bounded, verified archive snapshot supplies ALL subsequent
        # reads. Never re-open the caller's potentially mutable route.
        bundle = tmp / 'source.owlroute'
        pack_route(route_dir, bundle)
        route_snapshot = tmp / 'verified-route'
        unpack_route(bundle, route_snapshot)
        messages, route_state = _expected_chat(route_snapshot)

        # Hash the exact executable bytes and stage them in a private
        # directory separate from the converter's writable /work mount.
        verified_binary = _pinned_binary(moirai_binary)
        binary = tmp / 'pinned-moirai'
        with binary.open('xb') as stream:
            stream.write(verified_binary)
        binary.chmod(0o500)
        converter_work = tmp / 'converter-work'
        converter_work.mkdir(mode=0o700)
        home = converter_work / 'isolated-home'
        home.mkdir(mode=0o700)
        input_copy = converter_work / 'input.json'
        input_copy.write_bytes(_source(route_snapshot / 'target.json', MAX_NATIVE_BYTES))
        input_copy.chmod(0o600)
        native = converter_work / 'native-session.jsonl'
        _execute_moirai(binary, input_copy, native_format, native, home)
        native_bytes = _source(native, MAX_NATIVE_BYTES)
        goal = unpack_bundle(route_snapshot / 'context.owlpack')[0]['goal']
        count = _compare_native(native, messages, native_format, goal)
        receipt = {
            'schema': SCHEMA,
            'format': native_format, 'engine': 'moirai-v0.1.2-test-only',
            'engine_sha256': PINNED_MOIRAI_SHA256,
            'source_bundle_sha256': digest(_source(bundle, ARCHIVE_LIMIT)),
            'native_file_sha256': digest(native_bytes),
            'messages_independently_verified': count,
            'continuation_goal_injected': True,
            'target_native_store_modified': False,
            'official_native_runtime_acceptance_verified': False,
            'model_inference_performed': False,
            'tool_calls_replayed': False,
            'network_permitted': False,
        }
        _publish(target, {'native-session.jsonl': native_bytes,
                          'source.owlroute': _source(bundle, ARCHIVE_LIMIT),
                          'native-report.json': canonical(receipt)})
    return {'status': 'native_file_staged_verified', 'format': native_format,
            'messages': count, 'source': route_state['source'],
            'native_runtime_resumed': False, 'network_permitted': False}


def verify_native(directory):
    root = Path(directory)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('native evidence directory invalid')
    if {f.name for f in root.iterdir()} != OUTPUT_FILES:
        raise ValueError('unexpected native package inventory')
    ready = _decode(_source(root / 'READY.json', 4096))
    if (not isinstance(ready, dict) or set(ready) != {'schema', 'files', 'network_permitted'} or
            ready['schema'] != 'owl-route-ready-1' or
            ready['network_permitted'] is not False or
            set(ready['files']) != OUTPUT_FILES - {'READY.json'}):
        raise ValueError('invalid native READY marker')
    files = {
        'native-session.jsonl': _source(root / 'native-session.jsonl', MAX_NATIVE_BYTES),
        'source.owlroute': _source(root / 'source.owlroute', ARCHIVE_LIMIT),
        'native-report.json': _source(root / 'native-report.json', 100000),
    }
    if any(digest(data) != ready['files'][name] for name, data in files.items()):
        raise ValueError('native package integrity mismatch')
    report = _decode(files['native-report.json'])
    if (not isinstance(report, dict) or set(report) != {
            'schema', 'format', 'engine', 'engine_sha256', 'source_bundle_sha256',
            'native_file_sha256', 'messages_independently_verified',
            'continuation_goal_injected', 'target_native_store_modified',
            'official_native_runtime_acceptance_verified', 'model_inference_performed',
            'tool_calls_replayed', 'network_permitted'} or
            report['schema'] != SCHEMA or
            report['engine'] != 'moirai-v0.1.2-test-only' or
            report['engine_sha256'] != PINNED_MOIRAI_SHA256 or
            report['format'] not in FORMAT_TO_MOIRAI or
            report['source_bundle_sha256'] != digest(files['source.owlroute']) or
            report['native_file_sha256'] != digest(files['native-session.jsonl']) or
            report['continuation_goal_injected'] is not True or
            any(report[key] is not False for key in (
                'target_native_store_modified', 'official_native_runtime_acceptance_verified',
                'model_inference_performed', 'tool_calls_replayed', 'network_permitted'))):
        raise ValueError('invalid native capability or provenance receipt')
    with tempfile.TemporaryDirectory(prefix='.owl-native-inspect-') as folder:
        archive = Path(folder) / 'source.owlroute'
        archive.write_bytes(files['source.owlroute'])
        verify_bundle(archive)
        restored = Path(folder) / 'restored'
        unpack_route(archive, restored)
        expected, _ = _expected_chat(restored)
        native = root / 'native-session.jsonl'
        goal = unpack_bundle(restored / 'context.owlpack')[0]['goal']
        count = _compare_native(native, expected, report['format'], goal)
    if count != report['messages_independently_verified']:
        raise ValueError('native chat count mismatch')
    return {'status': 'verified', 'format': report['format'],
            'messages': count, 'native_runtime_resumed': False,
            'network_permitted': False}
