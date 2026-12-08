"""Standalone offline OpenCode JSON export text importer."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .opencode_native import MAX_TEXT, import_export, read_export
from .portable import canonical, digest, _decode


def import_to_directory(path, goal, output):
    envelope, receipt = import_export(read_export(path), goal)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-opencode-', dir=destination.parent) as d:
        stage = Path(d)
        archive = stage / 'context.owlpack'
        pack_bundle(envelope, {}, archive)
        confirmed, assets, _ = unpack_bundle(archive)
        if confirmed != envelope or assets:
            raise ValueError('OpenCode archive verification failed')
        report = canonical(receipt)
        write_new(stage / 'loss-report.json', report)
        ready = canonical({
            'schema': 'owl-opencode-ready-1',
            'archive_sha256': digest(archive.read_bytes()),
            'loss_report_sha256': digest(report),
            'network_permitted': False,
        })
        destination.mkdir(mode=0o700)
        moved = []
        try:
            for name in ('context.owlpack', 'loss-report.json'):
                os.replace(stage / name, destination / name)
                moved.append(destination / name)
            write_new(destination / 'READY.json', ready)
        except BaseException:
            for file in moved:
                file.unlink(missing_ok=True)
            destination.rmdir()
            raise
    return {
        'status': 'imported_text_only',
        'message_count': len(envelope['messages']),
        'tool_events_ported': False,
        'full_session_lossless': False,
        'network_permitted': False,
    }


def verify_directory(directory):
    """Validate a complete OpenCode projection without reading source sessions."""
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('invalid OpenCode import directory')
    expected = {'context.owlpack', 'loss-report.json', 'READY.json'}
    if {entry.name for entry in root.iterdir()} != expected:
        raise ValueError('missing or unexpected OpenCode output files')
    for name in expected:
        item = root / name
        if not item.is_file() or item.is_symlink():
            raise ValueError('missing or unsafe OpenCode output file')
    with (root / 'READY.json').open('rb') as stream:
        ready_raw = stream.read(4097)
    if len(ready_raw) > 4096:
        raise ValueError('oversized OpenCode READY metadata')
    ready = _decode(ready_raw)
    if (not isinstance(ready, dict) or set(ready) != {
            'schema', 'archive_sha256', 'loss_report_sha256', 'network_permitted'
        } or ready['schema'] != 'owl-opencode-ready-1'
          or ready['network_permitted'] is not False):
        raise ValueError('invalid OpenCode READY metadata')
    with (root / 'loss-report.json').open('rb') as stream:
        report_bytes = stream.read(32769)
    if len(report_bytes) > 32768:
        raise ValueError('oversized OpenCode loss report')
    report = _decode(report_bytes)
    if (not isinstance(report, dict) or
            report.get('schema') != 'owl-opencode-export-projection-1'):
        raise ValueError('invalid OpenCode loss report')
    if digest(report_bytes) != ready['loss_report_sha256']:
        raise ValueError('OpenCode report digest mismatch')
    archive = root / 'context.owlpack'
    # Reject an oversized transferred archive before hashing even one byte.
    # Recheck the streaming byte budget in case the file grows after stat().
    if archive.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError('oversized OpenCode archive')
    with archive.open('rb') as stream:
        from hashlib import sha256
        h = sha256()
        remaining = MAX_ZIP_BYTES
        while True:
            part = stream.read(min(1024 * 1024, remaining + 1))
            if not part:
                break
            remaining -= len(part)
            if remaining < 0:
                raise ValueError('oversized OpenCode archive')
            h.update(part)
    if h.hexdigest() != ready['archive_sha256']:
        raise ValueError('OpenCode archive digest mismatch')
    envelope, assets, _ = unpack_bundle(archive)
    if (assets or envelope['tool_events'] or envelope['attachments'] or
            envelope['source'] != 'opencode-export-text'):
        raise ValueError('OpenCode output contains non-text or unexpected content')
    # A valid generic OWL envelope is not necessarily a valid OpenCode
    # plain-text projection. Recheck the strict importer's public subset.
    messages = envelope['messages']
    if not messages:
        raise ValueError('invalid OpenCode text message sequence')
    for index, message in enumerate(messages):
        expected_role = 'user' if index % 2 == 0 else 'assistant'
        if (not isinstance(message, dict) or set(message) != {'role', 'content'}
                or message.get('role') != expected_role
                or not isinstance(message.get('content'), str)
                or not message['content'].strip()
                or len(message['content']) > MAX_TEXT):
            raise ValueError('invalid OpenCode text message sequence')
    fixed = {
        'session_metadata_not_ported': True,
        'message_metadata_not_ported': True,
        'tool_events_ported': False,
        'agent_state_ported': False,
        'subagent_sessions_ported': False,
        'full_session_lossless': False,
        'private_message_bodies_in_report': False,
        'network_permitted': False,
        'authenticity_verified': False,
    }
    if set(report) != {'schema', 'source_sha256', 'message_count', *fixed}:
        raise ValueError('unsupported OpenCode loss report semantics')
    for name, value in fixed.items():
        if report[name] is not value:
            raise ValueError('unsupported OpenCode loss report semantics')
    source_hash = report.get('source_sha256')
    if (not isinstance(source_hash, str) or len(source_hash) != 64
            or any(ch not in '0123456789abcdef' for ch in source_hash)):
        raise ValueError('invalid OpenCode source evidence digest')
    if (type(report.get('message_count')) is not int or
            report['message_count'] != len(messages)):
        raise ValueError('OpenCode message count mismatch')
    return {'status': 'verified', 'message_count': len(messages),
            'network_permitted': False, 'authenticity_verified': False,
            'complete_agent_state': False}


def main():
    parser = argparse.ArgumentParser(prog='owl-opencode')
    sub = parser.add_subparsers(dest='action', required=True)
    importer = sub.add_parser('import-export', help='convert local OpenCode export JSON to OWL v2 text')
    importer.add_argument('source_json')
    importer.add_argument('goal')
    importer.add_argument('new_output_directory')
    verifier = sub.add_parser('verify', help='validate complete OpenCode OWL import directory')
    verifier.add_argument('import_directory')
    args = parser.parse_args()
    if args.action == 'verify':
        result = verify_directory(args.import_directory)
    else:
        result = import_to_directory(args.source_json, args.goal, args.new_output_directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
