"""Offline single-file portable OWL route receipt archive (.owlroute).

This is an inert, byte-preserving container for an already verified OWL route,
NOT a provider's native agent session or a cryptographic authenticity claim.
Explicit source evidence may be sensitive; there is no encryption.
"""
import os
import stat
import tempfile
import zipfile
from pathlib import Path

from .portable import _decode, canonical, digest
from .router import MAX_SOURCE, verify as verify_route

SCHEMA = 'owl-route-bundle-1'
ARCHIVE_LIMIT = 32 * 1024 * 1024
PAYLOAD_LIMIT = MAX_SOURCE
MANIFEST = 'bundle-manifest.json'
ROUTE_FILES = frozenset({
    'context.owlpack', 'source.original', 'target.json',
    'loss-report.json', 'READY.json',
})


def _regular_bytes(path, limit):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('not a regular source file')
    if path.stat().st_size > limit:
        raise ValueError('file exceeds archive limit')
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('file exceeds archive limit')
    return raw


def _allowed_inventory(names):
    if not isinstance(names, set):
        raise ValueError('invalid bundle file list')
    if not {'context.owlpack', 'loss-report.json', 'READY.json'} <= names:
        raise ValueError('missing required route files')
    if names - ROUTE_FILES:
        raise ValueError('unknown route file')
    if len(names) not in (3, 4, 5):
        raise ValueError('invalid route artifact count')


def _output_file(path):
    target = Path(path)
    if target.exists() or target.is_symlink():
        raise FileExistsError('refuse to replace existing bundle')
    if target.parent.is_symlink():
        raise ValueError('symlink parent refused')
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def pack_route(route_dir, target):
    """Pack only known verified route files in a deterministic ordered ZIP."""
    root = Path(route_dir)
    names = {item.name for item in root.iterdir()}
    _allowed_inventory(names)
    # Read each file exactly once; verify and publish only this snapshot.
    payload = {name: _regular_bytes(root / name, PAYLOAD_LIMIT)
               for name in sorted(names)}
    evidence = _stage_route(payload, None)
    manifest = {
        'schema': SCHEMA,
        'files': {name: {'sha256': digest(data), 'size': len(data)}
                  for name, data in payload.items()},
        'route_status': 'verified',
        'native_resume_verified': False,
        'network_permitted': False,
    }
    payload[MANIFEST] = canonical(manifest)
    target = _output_file(target)
    fd, stage_name = tempfile.mkstemp(prefix='.owl-route-bundle-', dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            with zipfile.ZipFile(file, 'w', compression=zipfile.ZIP_STORED,
                                 allowZip64=False) as archive:
                for name in sorted(payload):
                    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = (stat.S_IFREG | 0o600) << 16
                    info.compress_type = zipfile.ZIP_STORED
                    archive.writestr(info, payload[name])
        if os.path.getsize(stage_name) > ARCHIVE_LIMIT:
            raise ValueError('bundle exceeds allowed size')
        os.chmod(stage_name, 0o600)
        os.link(stage_name, target)  # exclusive, atomic: never clobber
    finally:
        os.unlink(stage_name)
    return {'status': 'packed', 'format': SCHEMA,
            'source_evidence_included': True,
            'files': len(payload)-1, 'route_source': evidence['source'],
            'route_target': evidence['destination'],
            'native_resume_verified': False, 'network_permitted': False}


def _read_bundle(path):
    path = Path(path)
    if path.stat().st_size > ARCHIVE_LIMIT or path.is_symlink() or not path.is_file():
        raise ValueError('invalid bundle path/size')
    payload = {}
    with zipfile.ZipFile(path, 'r') as archive:
        if archive.comment:
            raise ValueError('zip comment unsupported')
        items = archive.infolist()
        names = [item.filename for item in items]
        if len(names) != len(set(names)) or len(items) > 6:
            raise ValueError('duplicate or excess bundle entries')
        if MANIFEST not in names:
            raise ValueError('bundle manifest missing')
        _allowed_inventory(set(names)-{MANIFEST})
        if sum(item.file_size for item in items) > ARCHIVE_LIMIT:
            raise ValueError('excessive expanded bundle size')
        for info in items:
            if (info.file_size > PAYLOAD_LIMIT or
                    info.compress_type != zipfile.ZIP_STORED or
                    info.flag_bits & 0x1 or info.is_dir() or
                    info.filename not in ROUTE_FILES | {MANIFEST}):
                raise ValueError('unsafe bundle member')
            if info.create_system == 3 and stat.S_IFMT(info.external_attr >> 16) not in (
                    0, stat.S_IFREG):
                raise ValueError('nonregular bundle file')
            data = archive.read(info)
            if len(data) != info.file_size:
                raise ValueError('zip member size mismatch')
            payload[info.filename] = data
    manifest = _decode(payload.pop(MANIFEST))
    if (not isinstance(manifest, dict) or set(manifest) != {
            'schema', 'files', 'route_status', 'native_resume_verified',
            'network_permitted'} or manifest['schema'] != SCHEMA or
            manifest['route_status'] != 'verified' or
            manifest['native_resume_verified'] is not False or
            manifest['network_permitted'] is not False or
            set(manifest['files']) != set(payload)):
        raise ValueError('invalid archive manifest')
    for name, data in payload.items():
        descriptor = manifest['files'][name]
        if (not isinstance(descriptor, dict) or set(descriptor) != {'sha256', 'size'} or
                descriptor['size'] != len(data) or descriptor['sha256'] != digest(data)):
            raise ValueError('archive member digest or size mismatch')
    return payload


def _stage_route(payload, parent):
    with tempfile.TemporaryDirectory(prefix='.owl-route-verify-', dir=parent) as temp:
        folder = Path(temp) / 'route'
        folder.mkdir(mode=0o700)
        for name, data in payload.items():
            dest = folder / name
            with dest.open('xb') as stream:
                stream.write(data)
            dest.chmod(0o600)
        return verify_route(folder)


def verify_bundle(path):
    """Verify both outer package and existing inner route semantics."""
    payload = _read_bundle(path)
    with tempfile.TemporaryDirectory(prefix='.owl-route-audit-') as d:
        route_status = _stage_route(payload, d)
    return {'status': 'verified', 'format': SCHEMA,
            'route_source': route_status['source'],
            'route_target': route_status['destination'],
            'messages': route_status['messages'], 'native_resume_verified': False,
            'network_permitted': False, 'files': len(payload)}


def unpack_route(path, new_dir):
    """Verify before publishing; keep originals byte-identical and private."""
    payload = _read_bundle(path)
    target = Path(new_dir)
    if target.exists() or target.is_symlink():
        raise FileExistsError('destination already exists')
    if target.parent.is_symlink():
        raise ValueError('symlink output parent rejected')
    target.parent.mkdir(parents=True, exist_ok=True)
    _stage_route(payload, target.parent)  # independent validation first
    with tempfile.TemporaryDirectory(prefix='.owl-route-extract-', dir=target.parent) as tmp:
        stage = Path(tmp)
        for name, data in payload.items():
            f = stage / name
            with f.open('xb') as stream:
                stream.write(data)
            f.chmod(0o600)
        target.mkdir(mode=0o700)
        moved = []
        try:
            for name in sorted(payload):
                os.replace(stage / name, target / name)
                moved.append(target / name)
            result = verify_route(target)
        except BaseException:
            for file in moved:
                file.unlink(missing_ok=True)
            target.rmdir()
            raise
    return {'status': 'unpacked_verified', 'format': SCHEMA,
            'route_source': result['source'], 'route_target': result['destination'],
            'native_resume_verified': False, 'network_permitted': False}
