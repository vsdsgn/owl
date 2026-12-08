"""Read-only, bounded discovery of OWL-managed reusable preparations.

Reuse the existing verifier, never a receipt or cached ready flag. This is not
a migration journal and does not search native client stores or arbitrary paths.
"""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import stat
import sys

from .connect_manager import config_dir

MAX_ENTRIES = 500
MAX_CANDIDATES = 20
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_VERIFY_ENTRIES = 20000
MAX_VERIFY_BYTES = 256 * 1024 * 1024
RUN_NAME = re.compile(r'run-[0-9a-f]{12}\Z')
LAYOUTS = (
    ('continuation/source.owltransfer', 'continuation/run', 'migration'),
    ('source.owltransfer', 'continuation', 'recovery'),
    ('source.owltransfer', 'run', 'direct'),
)


class CatalogLimit(ValueError):
    pass


def _unlinked(path):
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise ValueError('symlinked saved task location denied')


def _directory(path):
    _unlinked(path)
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError('saved task store must be a normal directory')


def _layout(root):
    matches = []
    for source, destination, kind in LAYOUTS:
        path = root/destination
        _unlinked(path)
        marker = path/'OWL_CONTINUATION.json'
        if marker.exists() or marker.is_symlink():
            _unlinked(marker)
            _unlinked(root/source)
            info = marker.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('unsafe manifest')
            if info.st_size > MAX_MANIFEST_BYTES:
                raise CatalogLimit('manifest too large for discovery')
            matches.append((path, kind))
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError('ambiguous saved preparation')
    return matches[0]


def _verification_budget(destination):
    """Bound automatic tree walks before the existing explicit-path verifier."""
    count = total = 0
    pending = [destination/'workspace', destination/'verified-import']
    while pending:
        directory = pending.pop()
        _directory(directory)
        with os.scandir(directory) as entries:
            for entry in entries:
                count += 1
                if count > MAX_VERIFY_ENTRIES:
                    raise CatalogLimit('verification entry limit')
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    pending.append(Path(entry.path))
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    total += info.st_size
                    if total > MAX_VERIFY_BYTES:
                        raise CatalogLimit('verification byte limit')
                else:
                    raise ValueError('unsafe preparation entry')


def list_prepared(base=None):
    """Fully verify at most 20 recent run-* directories, without any mutations."""
    from .native_continuation import inspect_pending
    from .unified_transfer import MAX_SESSIONS
    root = config_dir(base)/'transfers'
    _unlinked(root)
    report = {'schema':'owl-saved-tasks-1', 'tasks':[], 'issues':[],
              'directory':str(root), 'scan_complete':True,
              'max_entries':MAX_ENTRIES, 'max_candidates':MAX_CANDIDATES,
              'max_verify_entries_per_task':MAX_VERIFY_ENTRIES,
              'max_verify_bytes_per_task':MAX_VERIFY_BYTES,
              'model_calls':0, 'network_calls':0, 'native_commands_executed':0,
              'source_stores_scanned':False, 'message_text_returned':False,
              'native_session_resumed':False}
    if not root.exists():
        return report
    _directory(root)
    candidates = []
    with os.scandir(root) as entries:
        for index, entry in enumerate(entries):
            if index >= MAX_ENTRIES:
                report['scan_complete'] = False
                report['issues'].append({'code':'STORE_ENTRY_LIMIT'})
                break
            if not RUN_NAME.fullmatch(entry.name):
                continue
            try:
                info = entry.stat(follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    raise ValueError('unsafe candidate')
                candidates.append((info.st_mtime, entry.name))
            except (OSError, ValueError):
                report['issues'].append({'name':entry.name, 'code':'UNSAFE_PREPARATION'})
    # A directory's mtime is a sorting hint, not an authenticated creation date.
    candidates.sort(reverse=True)
    if len(candidates) > MAX_CANDIDATES:
        report['scan_complete'] = False
        report['issues'].append({'code':'TASK_SCAN_LIMIT'})
    for modified, name in candidates[:MAX_CANDIDATES]:
        path = root/name
        try:
            _directory(path)
            layout = _layout(path)
            if layout is None:  # A bulk transfer with no selected continuation.
                continue
            destination, kind = layout
            _verification_budget(destination)
            info = inspect_pending(path)
            if (Path(info['destination']) != destination or
                    type(info['history_sessions']) is not int or
                    not 0 <= info['history_sessions'] <= MAX_SESSIONS):
                raise ValueError('invalid verified summary')
            report['tasks'].append({
                'name':name, 'directory':str(path), 'destination':info['destination'],
                'workspace':str(destination/'workspace'), 'target':info['target'],
                'status':info['status'], 'history_sessions':info['history_sessions'],
                'kind':kind, 'directory_modified_utc':datetime.fromtimestamp(
                    modified, timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
            })
        except CatalogLimit:
            report['scan_complete'] = False
            report['issues'].append({'name':name, 'code':'PREPARATION_SCAN_LIMIT'})
        except (OSError, ValueError, RuntimeError, OverflowError):
            # Do not echo parser errors, goals, history, filenames or receipts.
            report['issues'].append({'name':name, 'code':'PREPARATION_NOT_REUSABLE'})
    return report


def print_catalog(report, out=None):
    out = sys.stdout if out is None else out
    print('Saved OWL tasks (verified now; no model call):', file=out)
    for number, task in enumerate(report['tasks'], 1):
        print(f"  {number}. {task['name']} | {task['target']} | {task['kind']} | "
              f"{task['directory_modified_utc']}", file=out)
        print('     Workspace: '+task['workspace'], file=out)
    if not report['tasks']:
        print('No verified reusable tasks found in '+report['directory'], file=out)
    if report['issues']:
        print('Some entries are unavailable or outside scan limits; use an exact folder '
              'with owl continue pending for diagnosis.', file=out)
    if not report['scan_complete']:
        print('This list is partial; older tasks may require an exact folder.', file=out)
    print('Only OWL-managed transfers are listed; external preparations still accept an exact folder.', file=out)
    print('Sorted by directory modification time; this is not a creation journal. '
          'Model calls and edits still need fresh approval.', file=out)
