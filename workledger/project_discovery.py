"""Bounded reverse index of native project bindings, never a history exporter."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import unicodedata

from . import native_session_auto as native
from .library_migration import _project_candidate
from .native_client_stores import _columns, _db, _file, _optional
from .portable import _decode

MAX_PROJECTS = 100
MAX_ENTRIES = 6000
MAX_FILES = 1500
MAX_RECORDS = 8
MAX_LINE = 64 * 1024
MAX_METADATA_BYTES = 8 * 1024 * 1024


def _stream(path):
    """Refuse linked/special replacements without blocking on a FIFO."""
    _file(path)
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('unsafe metadata file')
        stream = os.fdopen(fd, 'rb')
    except BaseException:
        os.close(fd)
        raise
    return stream


def discover_projects(store_root=None):
    stores = native._stores(store_root)
    projects = {}
    issues = {}
    remaining = MAX_METADATA_BYTES

    def issue(agent, code):
        key = (agent, code)
        issues[key] = issues.get(key, 0) + 1

    def add(agent, value):
        if (not isinstance(value, str) or not value or len(value) > 4096 or
                any(unicodedata.category(c) in ('Cc', 'Cf', 'Cs') for c in value)):
            issue(agent, 'INVALID_PROJECT_BINDING'); return
        try:
            value.encode('utf-8')
            path = Path(value)
            if not path.is_absolute() or '..' in path.parts or path.is_symlink():
                raise ValueError('unsafe binding')
            path = path.resolve(strict=True)
            if not _project_candidate(path):
                issue(agent, 'PROJECT_MISSING_OR_UNRECOGNIZED'); return
            key = str(path)
            if key not in projects:
                if len(projects) >= MAX_PROJECTS:
                    issue(agent, 'PROJECT_LIMIT'); return
                projects[key] = {'name': path.name, 'path': key,
                                 'clients': set(), 'metadata_references': 0}
            projects[key]['clients'].add(agent)
            projects[key]['metadata_references'] += 1
        except (OSError, ValueError, RuntimeError):
            issue(agent, 'PROJECT_MISSING_OR_UNRECOGNIZED')

    def files(agent, root):
        if root.is_symlink() or not root.is_dir():
            if root.exists() or root.is_symlink(): issue(agent, 'UNSAFE_STORE')
            return
        entries = count = 0
        pending = [root]
        while pending:
            current = pending.pop()
            children = []
            with os.scandir(current) as scan:
                for entry in scan:
                    entries += 1
                    if entries > MAX_ENTRIES:
                        issue(agent, 'STORE_ENTRY_LIMIT'); return
                    children.append(entry)
            directories = []
            for entry in sorted(children, key=lambda e: e.name):
                if entry.is_symlink(): continue
                if entry.is_dir(follow_symlinks=False):
                    directories.append(Path(entry.path)); continue
                if not entry.name.endswith(('.jsonl', '.jsonl.zst')): continue
                count += 1
                if count > MAX_FILES:
                    issue(agent, 'SESSION_FILE_LIMIT'); return
                yield Path(entry.path)
            pending.extend(reversed(directories))

    for agent in ('claude', 'codex'):
        try:
            for path in files(agent, stores[agent]):
                try:
                    _file(path)
                    if path.stat().st_size > native.MAX_SESSION_BYTES:
                        issue(agent, 'OVERSIZED_SESSION'); continue
                    compressed = path.name.endswith('.zst')
                    if compressed and (agent != 'codex' or native._zstd is None):
                        issue(agent, 'COMPRESSED_SESSION_UNSUPPORTED'); continue
                    candidates = set()
                    with _stream(path) as raw:
                        stream = native._zstd.open(raw, 'rb') if compressed else raw
                        try:
                            for _ in range(MAX_RECORDS):
                                if remaining <= 0:
                                    issue(agent, 'METADATA_BYTE_LIMIT'); break
                                line = stream.readline(min(MAX_LINE, remaining) + 1)
                                if not line: break
                                remaining -= len(line)
                                if len(line) > MAX_LINE or remaining < 0:
                                    issue(agent, 'METADATA_BYTE_LIMIT' if remaining < 0 else 'OVERSIZED_METADATA_RECORD'); break
                                if not line.strip(): continue
                                cwd = native._cwd(_decode(line), agent)
                                if isinstance(cwd, str): candidates.add(cwd)
                        finally:
                            if compressed: stream.close()
                    # Multiple cwd values are ambiguous, not a licence to pick one.
                    if len(candidates) == 1: add(agent, next(iter(candidates)))
                    elif candidates: issue(agent, 'AMBIGUOUS_SESSION_BINDING')
                    else: issue(agent, 'BINDING_NOT_FOUND_IN_METADATA_PREFIX')
                    if remaining <= 0: break
                except (OSError, ValueError, RuntimeError, UnicodeError):
                    issue(agent, 'UNREADABLE_METADATA')
        except (OSError, ValueError, RuntimeError):
            issue(agent, 'UNREADABLE_STORE')

    root = stores.get('gemini')
    if root is not None:
        root = Path(root)
        try:
            if root.is_symlink(): raise ValueError('unsafe store')
            if root.is_dir():
                # No chat bodies are needed: the reversible binding is .project_root.
                folders = []
                for entry in root.iterdir():
                    folders.append(entry)
                    if len(folders) > MAX_FILES: break
                if len(folders) > MAX_FILES:
                    issue('gemini', 'PROJECT_FOLDER_LIMIT')
                for folder in sorted(folders[:MAX_FILES]):
                    if folder.is_symlink() or not folder.is_dir(): continue
                    marker = folder/'.project_root'
                    if not marker.exists():
                        issue('gemini', 'HASH_WITHOUT_PROJECT_BINDING'); continue
                    try:
                        _file(marker)
                        if marker.stat().st_size > 4096: raise ValueError('oversized binding')
                        with _stream(marker) as stream: value = stream.read(4097)
                        if len(value) > 4096: raise ValueError('oversized binding')
                        add('gemini', value.decode('utf-8').strip())
                    except (OSError, ValueError, UnicodeError):
                        issue('gemini', 'UNREADABLE_PROJECT_BINDING')
        except (OSError, ValueError, RuntimeError):
            issue('gemini', 'UNREADABLE_STORE')

    for agent, table, field, flags in (
        ('opencode', 'session', 'directory', ('parent_id', 'revert', 'time_compacting', 'time_archived')),
        ('hermes', 'sessions', 'cwd', ('parent_session_id', 'archived')),
    ):
        path = stores.get(agent)
        if path is None: continue
        try:
            if not Path(path).exists() and not Path(path).is_symlink(): continue
            with _db(path) as connection:
                columns = _columns(connection, table, ('id', field))
                allowed = {'id', field, *flags}
                # Even a hostile view must not redirect metadata reads to auth or messages.
                connection.set_authorizer(lambda action, name, column, db, trigger:
                    sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and
                    (name != table or column not in allowed) else sqlite3.SQLITE_OK)
                query = ('SELECT substr(' + field + ',1,4097) AS project,' +
                         ','.join(_optional(columns, flag) for flag in flags) +
                         ' FROM ' + table + ' ORDER BY id LIMIT ?')
                rows = connection.execute(query, (MAX_FILES + 1,)).fetchall()
                if len(rows) > MAX_FILES: issue(agent, 'SESSION_ROW_LIMIT')
                for row in rows[:MAX_FILES]:
                    if any(row[flag] not in (None, 0, False, '', 'null') for flag in flags):
                        issue(agent, 'ARCHIVED_OR_BRANCHED_SESSION'); continue
                    add(agent, row['project'])
        except (OSError, ValueError, RuntimeError):
            issue(agent, 'UNREADABLE_OR_UNSUPPORTED_STORE')

    rows = []
    for path, row in sorted(projects.items(), key=lambda item: item[0].casefold()):
        rows.append({**row, 'clients': sorted(row['clients']),
                     'id': hashlib.sha256(path.encode()).hexdigest()[:20]})
    return {'schema': 'owl-project-discovery-1', 'status': 'LOCAL_PROJECT_CANDIDATES',
            'projects': rows, 'project_count': len(rows),
            'issues': [{'client': agent, 'code': code, 'count': count}
                       for (agent, code), count in sorted(issues.items())],
            'scan_complete': not issues, 'metadata_prefix_records_per_file': MAX_RECORDS,
            'native_commands_executed': 0, 'network_calls': 0,
            'message_text_returned': False, 'credentials_read': False,
            'history_exported': False, 'project_contents_read': False,
            'portability_verified': False}


def print_projects(report, out):
    print('Projects referenced by local clients (metadata candidates, not verified exports):', file=out)
    for number, row in enumerate(report['projects'], 1):
        print(f"  {number}. {row['path']} [{', '.join(row['clients'])}]", file=out)
    if not report['projects']: print('  No recognized existing projects found; choose a local parent folder instead.', file=out)
    for issue in report['issues']:
        print(f"  {issue['client']}: {issue['code']} ({issue['count']})", file=out)
    if any(issue['client'] == 'claude' and issue['code'] == 'PROJECT_MISSING_OR_UNRECOGNIZED'
           for issue in report['issues']):
        print('  If a Claude Code project moved, the free transfer can pair its local log with a restored folder via claude-log.',file=out)
    print('Discovery uses bounded native metadata; full history is checked only during an approved transfer.', file=out)


def main(argv=None):
    import sys
    parser = argparse.ArgumentParser(prog='owl projects')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--stores-root', help='Explicit isolated root with claude/codex/gemini/opencode/hermes stores')
    args = parser.parse_args(argv)
    report = discover_projects(args.stores_root)
    if args.json: print(json.dumps(report, sort_keys=True))
    else: print_projects(report, sys.stdout)
    return 0
