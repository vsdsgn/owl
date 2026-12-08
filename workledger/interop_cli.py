"""Offline, explicit, cross-provider message format exchange."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from .assets import pack_bundle, unpack_bundle
from .handoff_cli import write_new
from .portable import _decode, canonical, digest
from .vendor_requests import build_request
from .wire_interop import PROVIDERS, capabilities, import_wire


def import_to_directory(provider, source, goal, output):
    source = Path(source)
    with source.open('rb') as stream:
        content = stream.read(4 * 1024 * 1024 + 1)
    if len(content) > 4 * 1024 * 1024:
        raise ValueError('wire JSON exceeds 4 MiB')
    envelope, receipt = import_wire(provider, _decode(content), goal)
    destination = Path(output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.owl-interop-', dir=destination.parent) as staging:
        temp = Path(staging)
        archive = temp / 'context.owlpack'
        pack_bundle(envelope, {}, archive)
        confirmed, assets, _ = unpack_bundle(archive)
        if confirmed != envelope or assets:
            raise ValueError('interoperability archive verification failed')
        report = canonical(receipt)
        write_new(temp / 'loss-report.json', report)
        ready = canonical({'schema': 'owl-interop-ready-1',
                           'loss_report_sha256': digest(report),
                           'archive_sha256': digest(archive.read_bytes()),
                           'network_permitted': False})
        destination.mkdir(mode=0o700)
        moved = []
        try:
            for name in ('context.owlpack', 'loss-report.json'):
                os.replace(temp / name, destination / name)
                moved.append(destination / name)
            write_new(destination / 'READY.json', ready)
        except BaseException:
            for path in moved:
                path.unlink(missing_ok=True)
            destination.rmdir()
            raise
    return {'status': 'imported', 'provider': provider,
            'message_count': len(envelope['messages']),
            'network_permitted': False, 'account_migration': False}


def verify_directory(directory):
    """Confirm complete local wire import; SHA256 is integrity, not authenticity."""
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('invalid interop directory')
    expected = {'context.owlpack', 'loss-report.json', 'READY.json'}
    if {p.name for p in root.iterdir()} != expected:
        raise ValueError('missing or unexpected interop artifacts')
    for name in expected:
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise ValueError('missing or unsafe interop file')
    with (root / 'READY.json').open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError('interop READY marker exceeds limit')
    ready = _decode(raw)
    if not isinstance(ready, dict) or set(ready) != {
            'schema', 'loss_report_sha256', 'archive_sha256', 'network_permitted'
    } or ready['schema'] != 'owl-interop-ready-1' or ready['network_permitted'] is not False:
        raise ValueError('invalid interop READY metadata')
    with (root / 'loss-report.json').open('rb') as stream:
        loss_bytes = stream.read(1024 * 1024 + 1)
    if len(loss_bytes) > 1024 * 1024:
        raise ValueError('interop loss report exceeds limit')
    loss = _decode(loss_bytes)
    if not isinstance(loss, dict) or loss.get('schema') != 'owl-provider-wire-import-1':
        raise ValueError('invalid interop loss report')
    if digest(loss_bytes) != ready['loss_report_sha256']:
        raise ValueError('interop loss report digest mismatch')
    with (root / 'context.owlpack').open('rb') as stream:
        archive_bytes = stream.read(12 * 1024 * 1024 + 1)
    if len(archive_bytes) > 12 * 1024 * 1024:
        raise ValueError('interop archive exceeds limit')
    if digest(archive_bytes) != ready['archive_sha256']:
        raise ValueError('interop archive digest mismatch')
    envelope, assets, _ = unpack_bundle(root / 'context.owlpack')
    if assets:
        raise ValueError('unexpected interop binary assets')
    if len(envelope['messages']) != loss.get('message_count'):
        raise ValueError('interop message count mismatch')
    return {'status': 'verified', 'message_count': len(envelope['messages']),
            'network_permitted': False, 'authenticity_verified': False}


def main():
    parser = argparse.ArgumentParser(prog='owl-interop')
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('capabilities')
    verify = actions.add_parser('verify')
    verify.add_argument('import_directory')
    importer = actions.add_parser('import-wire')
    importer.add_argument('provider', choices=PROVIDERS)
    importer.add_argument('input_json')
    importer.add_argument('goal')
    importer.add_argument('new_output_directory')
    project = actions.add_parser('project')
    project.add_argument('provider', choices=PROVIDERS)
    project.add_argument('input_owlpack')
    project.add_argument('model')
    project.add_argument('output_json')
    args = parser.parse_args()
    if args.action == 'verify':
        output = verify_directory(args.import_directory)
    elif args.action == 'capabilities':
        output = capabilities()
    elif args.action == 'import-wire':
        output = import_to_directory(args.provider, args.input_json, args.goal,
                                     args.new_output_directory)
    else:
        envelope, assets, _ = unpack_bundle(args.input_owlpack)
        if assets:
            raise ValueError('binary assets cannot be projected as plain text')
        request = build_request(envelope, args.provider, args.model)
        write_new(args.output_json, canonical(request))
        output = {'status': 'projected', 'provider': args.provider,
                  'network_permitted': False, 'model_inference_performed': False}
    print(json.dumps(output, sort_keys=True))


if __name__ == '__main__':
    main()
