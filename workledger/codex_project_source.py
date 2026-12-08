"""Read only Codex thread metadata for one explicit project, never other chats.

The index is an optional local binding aid, not proof of session content: every
selected JSONL is rechecked against the project during export. No auth tables.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat


def project_files(project):
    project = Path(project).resolve()
    home = Path.home()/'.codex'; index = home/'state_5.sqlite'
    if not index.is_file() or any(p.is_symlink() for p in (index,*index.parents)):
        raise ValueError('Codex project index unavailable; explicit indexed source required')
    if index.stat().st_size > 128*1024*1024 or index.stat().st_nlink != 1:
        raise ValueError('unsafe or oversized Codex project index')
    # Immutable main snapshot avoids creating/writing SQLite sidecars. Active
    # WAL-only entries are not claimed: the returned scope states this boundary.
    try:
        with closing(sqlite3.connect(index.as_uri()+'?mode=ro&immutable=1',uri=True)) as c:
            c.execute('PRAGMA query_only=ON')
            if c.execute("SELECT type FROM sqlite_master WHERE name='threads'").fetchone() != ('table',):
                raise ValueError('Codex thread binding must be a real table')
            columns = {r[1] for r in c.execute('PRAGMA table_info(threads)')}
            if not {'id','rollout_path','cwd','archived'} <= columns:
                raise ValueError('Unsupported Codex thread index schema')
            c.set_authorizer(lambda action,table,column,db,trigger:
                sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and
                (table != 'threads' or column not in {'id','rollout_path','cwd','archived'}) else sqlite3.SQLITE_OK)
            rows = c.execute('SELECT id,rollout_path,cwd FROM threads WHERE archived=0 AND '
                '(cwd=? OR substr(cwd,1,?)=?) ORDER BY id LIMIT 1501',
                (str(project),len(str(project))+1,str(project)+'/')).fetchall()
    except sqlite3.Error:
        raise ValueError('Codex project index could not be read. Open Codex to check its local '
                         'history, then retry. OWL has not repaired or modified the index; '
                         'no fallback source was selected.') from None
    if len(rows) > 1500: raise ValueError('Codex project index exceeds session bound')
    files = []
    for identity, value, cwd in rows:
        if not isinstance(value,str) or not isinstance(cwd,str) or len(value)>4096 or len(cwd)>4096:
            raise ValueError('invalid indexed Codex project binding')
        path = Path(value)
        if (not path.is_absolute() or '..' in path.parts or not path.is_relative_to(home/'sessions') or
                any(p.is_symlink() for p in (path,*path.parents)) or
                not Path(cwd).resolve().is_relative_to(project)):
            raise ValueError('unsafe indexed Codex project binding')
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('unsafe indexed Codex source')
        if not path.name.endswith('.jsonl'):
            raise ValueError('unsupported indexed Codex source format')
        files.append(path)
    if len(set(files)) != len(files): raise ValueError('duplicated Codex source binding')
    return files
