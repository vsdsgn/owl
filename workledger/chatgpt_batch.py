"""Conservative batch import from an official ChatGPT conversations.json export.

Never calls network providers. One conversation is parsed at a time, with an
explicit loss register. The READY marker is written only after a valid source
array has been fully read and the new destination has been populated.
"""
import os
import hashlib
import re
import stat
import tempfile
from pathlib import Path

from .chatgpt_stream import iter_conversations
from .chatgpt_import import _id, audit_conversation, import_conversation
from .handoff_cli import write_new
from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .portable import canonical, digest, _decode

MAX_CONVERSATIONS = 10000
MAX_BATCH_BYTES = 1024 * 1024 * 1024
ARCHIVE_PATTERN = re.compile(r"[0-9]{6}\.owlpack\Z")
SHARD_PATTERN = re.compile(r"conversations-([0-9]+)\.json\Z")


def _source_files(source):
    """Select only official-style conversation files in a local export folder."""
    source = Path(source)
    if source.is_symlink():
        raise ValueError('source symlinks are not accepted')
    if source.is_file():
        return [source]
    if not source.is_dir():
        raise ValueError('source must be a file or export directory')
    whole = source / 'conversations.json'
    shards = []
    for path in source.iterdir():
        match = SHARD_PATTERN.fullmatch(path.name)
        if match:
            if path.is_symlink() or not path.is_file():
                raise ValueError('nonregular conversation shard')
            shards.append((int(match.group(1)), path))
    if whole.exists() or whole.is_symlink():
        if whole.is_symlink() or not whole.is_file():
            raise ValueError('nonregular conversations.json')
        if shards:
            raise ValueError('ambiguous export: both single and sharded conversations')
        return [whole]
    if not shards:
        raise ValueError('no recognized conversations JSON files in export folder')
    shards.sort(key=lambda item: item[0])
    if len({number for number, _ in shards}) != len(shards):
        raise ValueError('duplicate numbered conversation shard')
    # A missing interior shard would otherwise quietly produce an incomplete
    # archive with a valid READY marker, implying false completeness.
    for previous, current in zip(shards, shards[1:]):
        if current[0] != previous[0] + 1:
            raise ValueError('missing numbered conversation shard')
    return [path for _, path in shards]


def _read_conversations(paths):
    for source_index, path in enumerate(paths, start=1):
        for conversation in iter_conversations(path):
            yield source_index, conversation




def _file_sha256(path):
    result = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def import_batch(source, destination, goal='Continue this imported conversation', *, include_titles=False, include_ids=False):
    source_files = _source_files(source)
    target = Path(destination)
    if not target.name or not isinstance(goal, str) or not goal.strip() or len(goal) > 10000:
        raise ValueError('invalid batch target or goal')
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = {
        'schema': 'owl-chatgpt-batch-report-1',
        'scope': 'selected text ancestry paths only, not account or memory import',
        'source_file_count': len(source_files),
        'conversation_count': 0, 'imported_count': 0, 'skipped_count': 0,
        'items': [], 'message_bodies_included': False, 'titles_included': bool(include_titles),
        'source_ids_included': bool(include_ids), 'entire_source_lossless': False,
        'network_permitted': False,
    }
    seen_ids = set()
    with tempfile.TemporaryDirectory(prefix='.owl-chatgpt-batch-', dir=target.parent) as staging:
        stage = Path(staging)
        output_bytes = 0
        for index, (source_index, conversation) in enumerate(_read_conversations(source_files), start=1):
            if index > MAX_CONVERSATIONS:
                raise ValueError('export exceeds 10,000 conversations; split explicitly')
            summary['conversation_count'] += 1
            entry = {'index': index, 'source_file_index': source_index,
                     'status': 'skipped', 'archive': None,
                     'reason': 'invalid_or_unsupported_source'}
            try:
                identifier = _id(conversation)
            except ValueError:
                identifier = None
            if include_titles:
                title = conversation.get('title')
                entry['title'] = title if isinstance(title, str) else None
            if include_ids:
                entry['source_id'] = identifier if isinstance(identifier, str) else None
            if not isinstance(identifier, str) or not identifier or identifier in seen_ids:
                entry['reason'] = 'missing_or_duplicate_id'
            else:
                seen_ids.add(identifier)
                try:
                    report = audit_conversation([conversation], identifier)
                except ValueError:
                    pass
                else:
                    entry['selected_messages'] = report['selected_messages']
                    entry['rejected_selected_messages'] = report['rejected_selected_messages']
                    entry['unselected_message_nodes'] = report['unselected_message_nodes']
                    entry['warnings'] = report['warnings']
                    if not report['selected_text_importable']:
                        entry['reason'] = (
                            'unrepresentable_or_oversized_context'
                            if report['oversized_selected_messages']
                            else 'selected_text_not_importable'
                        )
                    else:
                        path = None
                        try:
                            envelope, _ = import_conversation([conversation], identifier, goal)
                            name = f'{index:06d}.owlpack'
                            path = stage / name
                            pack_bundle(envelope, {}, path)
                        except ValueError:
                            entry['reason'] = 'unrepresentable_or_oversized_context'
                            if path is not None:
                                path.unlink(missing_ok=True)
                        else:
                            checked, assets, _ = unpack_bundle(path)
                            if checked != envelope or assets:
                                raise ValueError('batch archive integrity verification failed')
                            output_bytes += path.stat().st_size
                            if output_bytes > MAX_BATCH_BYTES:
                                raise ValueError('batch archive output exceeds 1 GiB; split explicitly')
                            entry.update(status='imported', archive=name,
                                         archive_sha256=_file_sha256(path), reason=None)
            if entry['status'] == 'imported':
                summary['imported_count'] += 1
            else:
                summary['skipped_count'] += 1
            summary['items'].append(entry)
        # Validate entire source array before publishing any result.
        if not summary['conversation_count']:
            raise ValueError('empty conversation export')
        report_bytes = canonical(summary)
        if len(report_bytes) > 4 * 1024 * 1024:
            raise ValueError('batch loss report too large')
        write_new(stage / 'loss-report.json', report_bytes)
        ready = canonical({
            'schema': 'owl-chatgpt-batch-ready-1',
            'report_sha256': digest(report_bytes),
            'conversation_count': summary['conversation_count'],
            'imported_count': summary['imported_count'],
            'skipped_count': summary['skipped_count'],
            'network_permitted': False,
        })
        # mkdir is an atomic exclusive destination claim (including symlinks).
        target.mkdir(mode=0o700)
        moved = []
        try:
            for item in stage.iterdir():
                os.replace(item, target / item.name)
                moved.append(target / item.name)
            # READY.json is the last artifact; its absence signals interruption.
            write_new(target / 'READY.json', ready)
        except BaseException:
            for item in moved:
                item.unlink(missing_ok=True)
            target.rmdir()
            raise
    return {key: summary[key] for key in (
        'source_file_count', 'conversation_count', 'imported_count', 'skipped_count', 'network_permitted')}


def _read_bounded(path, limit, label):
    with Path(path).open('rb') as stream:
        content = stream.read(limit + 1)
    if len(content) > limit:
        raise ValueError(label + ' too large')
    return content


def verify_batch(directory):
    """Verify complete private batch inventory and all OWL v2 contents offline."""
    root = Path(directory)
    if not root.is_dir() or root.is_symlink():
        raise ValueError('batch directory missing or not regular directory')
    expected_fixed = {'READY.json', 'loss-report.json'}
    for name in expected_fixed:
        entry = root / name
        if not entry.is_file() or entry.is_symlink():
            raise ValueError('missing or unsafe batch metadata file')
    ready_raw = _read_bounded(root / 'READY.json', 4096, 'batch ready marker')
    ready = _decode(ready_raw)
    report_bytes = _read_bounded(root / 'loss-report.json', 4 * 1024 * 1024, 'batch report')
    report = _decode(report_bytes)
    if (not isinstance(ready, dict) or set(ready) != {
            'schema', 'report_sha256', 'conversation_count',
            'imported_count', 'skipped_count', 'network_permitted'} or
            ready.get('schema') != 'owl-chatgpt-batch-ready-1' or
            ready.get('network_permitted') is not False):
        raise ValueError('invalid batch ready marker')
    if not isinstance(report, dict) or report.get('schema') != 'owl-chatgpt-batch-report-1':
        raise ValueError('invalid batch report')
    if ready.get('report_sha256') != digest(report_bytes):
        raise ValueError('batch report digest mismatch')
    items = report.get('items')
    if not isinstance(items, list) or len(items) < 1 or len(items) > MAX_CONVERSATIONS:
        raise ValueError('invalid batch inventory')
    expected_archives = set()
    imported = skipped = 0
    cumulative_archive_bytes = 0
    for index, item in enumerate(items, start=1):
        if not isinstance(item, dict) or item.get('index') != index:
            raise ValueError('invalid batch item index')
        status = item.get('status')
        if status == 'skipped':
            skipped += 1
            if item.get('archive') is not None or item.get('archive_sha256') is not None:
                raise ValueError('skipped conversation references an archive')
        elif status == 'imported':
            imported += 1
            filename = item.get('archive')
            if not isinstance(filename, str) or not ARCHIVE_PATTERN.fullmatch(filename):
                raise ValueError('unsafe archive name')
            if filename != f'{index:06d}.owlpack' or filename in expected_archives:
                raise ValueError('invalid or duplicate archive position')
            expected_archives.add(filename)
            path = root / filename
            if not path.is_file() or path.is_symlink():
                raise ValueError('missing or unsafe batch archive')
            # Bound I/O before hashing; a corrupted 1 GiB file must not
            # force an unbounded verification scan of an invalid transfer.
            file_stat = path.stat()
            if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_size > MAX_ZIP_BYTES:
                raise ValueError('batch archive size or type invalid')
            cumulative_archive_bytes += file_stat.st_size
            if cumulative_archive_bytes > MAX_BATCH_BYTES:
                raise ValueError('batch archive aggregate budget exceeded')
            if _file_sha256(path) != item.get('archive_sha256'):
                raise ValueError('batch archive digest mismatch')
            unpack_bundle(path)
        else:
            raise ValueError('invalid batch item status')
    if not imported and not skipped:
        raise ValueError('empty batch inventory')
    for label, value in (('conversation_count', len(items)),
                         ('imported_count', imported), ('skipped_count', skipped)):
        if type(ready.get(label)) is not int or ready[label] != value:
            raise ValueError('batch ready count mismatch: ' + label)
        if type(report.get(label)) is not int or report[label] != value:
            raise ValueError('batch report count mismatch: ' + label)
    actual = {x.name for x in root.iterdir()}
    if actual != expected_fixed | expected_archives:
        raise ValueError('unexpected or missing batch files')
    return {'status': 'verified', 'conversation_count': len(items),
            'imported_count': imported, 'skipped_count': skipped,
            'message_bodies_included': False, 'network_permitted': False,
            'authenticity_verified': False}
