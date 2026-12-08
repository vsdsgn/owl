"""Read-only, project-scoped visible text from current Gemini/OpenCode/Hermes stores.

These are deliberately lossy projections, not the strict text-only interop codecs.
No vendor runtime, auth helper, tool replay, credential column or database write.
"""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from .portable import _decode, canonical, digest

AGENTS=('gemini','opencode','hermes')
MAX_FILES=1500
MAX_ROWS=150000
MAX_BYTES=64*1024*1024
MAX_CELL=2*1024*1024


def _file(path):
    path=Path(path).absolute()
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1:
        raise ValueError('native store must be an ordinary unlinked file')
    return path


def _inside(value,project):
    if not isinstance(value,str) or len(value)>4096 or not Path(value).is_absolute():return False
    try:actual=Path(value).resolve()
    except (OSError,RuntimeError,ValueError):return False
    return actual==project or actual.is_relative_to(project)


def _bounded_rows(rows):
    result=[];total=0
    for number,row in enumerate(rows,1):
        if number>MAX_ROWS:raise ValueError('native row count exceeds bounds')
        total+=sum(len(v.encode()) if isinstance(v,str) else 32 for v in row)
        if total>MAX_BYTES:raise ValueError('selected native rows exceed byte budget')
        result.append(row)
    return result


def _candidate(agent,path,native_id):
    path=_file(path)
    if not isinstance(native_id,str) or not 1<=len(native_id)<=128:
        raise ValueError('invalid native session identifier')
    return {'id':digest((agent+':'+str(path.resolve())+':'+native_id).encode())[:20],
            'agent':agent,'path':path,'native_id':native_id,'bytes':path.stat().st_size}


@contextmanager
def _db(path):
    path=_file(path)
    connection=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)
    connection.row_factory=sqlite3.Row
    if hasattr(connection,'setlimit'):connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,MAX_CELL)
    deadline=time.monotonic()+5
    connection.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
    try:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        yield connection
    except sqlite3.Error as error:
        raise ValueError('unsupported or unreadable native SQLite store') from error
    finally:connection.close()


def _columns(connection,table,required):
    # table and column names here are code constants, never store-provided SQL.
    names={row['name'] for row in connection.execute('PRAGMA table_info('+table+')')}
    if not set(required)<=names:raise ValueError('unsupported native '+table+' schema')
    return names


def _optional(names,name,default='NULL'):
    return name if name in names else default+' AS '+name


def _scoped_sql(field,project):
    prefix=str(project)+'/'
    return '('+field+'=? OR substr('+field+',1,?)=?)',(str(project),len(prefix),prefix)


def discover(project,stores):
    found=[];omitted={}
    gemini=stores.get('gemini')
    if gemini and Path(gemini).exists():
        root=Path(gemini)
        if root.is_symlink() or not root.is_dir():raise ValueError('unsafe Gemini history directory')
        folders=list(root.iterdir())
        if len(folders)>MAX_FILES:raise ValueError('too many Gemini project histories')
        count=0
        for folder in sorted(folders):
            if folder.is_symlink() or not folder.is_dir():continue
            marker=folder/'.project_root'
            if marker.exists():
                _file(marker)
                if marker.stat().st_size>4096:raise ValueError('oversized Gemini project binding')
                bound=marker.read_text().strip()
                if not _inside(bound,project):continue
            elif folder.name==hashlib.sha256(str(project).encode()).hexdigest():bound=str(project)
            else:continue
            chats=folder/'chats'
            if chats.is_symlink():raise ValueError('symlinked Gemini chats denied')
            for path in sorted(chats.glob('*')):
                if path.suffix not in ('.jsonl','.json'):continue
                count+=1
                if count>MAX_FILES:raise ValueError('too many Gemini source sessions')
                path=_file(path)
                if path.stat().st_size>MAX_BYTES:raise ValueError('Gemini source session exceeds bounds')
                if path.suffix=='.jsonl':
                    with path.open('rb') as stream:head=_decode(stream.readline(MAX_CELL+1))
                else:
                    if path.stat().st_size>4*1024*1024:raise ValueError('legacy Gemini JSON exceeds bounds')
                    head=_decode(path.read_bytes())
                if (not isinstance(head,dict) or head.get('projectHash')!=hashlib.sha256(str(Path(bound).resolve()).encode()).hexdigest()):
                    raise ValueError('Gemini session project binding mismatch')
                if head.get('kind','main')!='main':
                    omitted['gemini_nonmain_sessions']=omitted.get('gemini_nonmain_sessions',0)+1;continue
                found.append({**_candidate('gemini',path,head.get('sessionId')),'project_hash':head['projectHash']})
    for agent,table,field in (('opencode','session','directory'),('hermes','sessions','cwd')):
        path=stores.get(agent)
        if not path or not Path(path).exists():continue
        with _db(path) as connection:
            names=_columns(connection,table,('id',field))
            extra=('parent_id','revert','time_compacting','time_archived') if agent=='opencode' else ('parent_session_id','archived')
            where,parameters=_scoped_sql(field,project)
            query='SELECT id,'+field+','+','.join(_optional(names,n) for n in extra)+' FROM '+table+' WHERE '+where+' LIMIT ?'
            rows=connection.execute(query,(*parameters,MAX_FILES+1)).fetchall()
            if len(rows)>MAX_FILES:raise ValueError('too many scoped native SQLite sessions')
            for row in rows:
                if not _inside(row[field],project):continue
                if any(row[n] not in (None,0,False,'','null') for n in extra):
                    key=agent+'_forked_archived_or_rewound_sessions';omitted[key]=omitted.get(key,0)+1;continue
                found.append(_candidate(agent,path,row['id']))
    return found,omitted


def _text(value,omitted):
    if isinstance(value,str):return value
    if not isinstance(value,list):
        omitted['non_text_content']=omitted.get('non_text_content',0)+1;return ''
    parts=[]
    for part in value:
        if (isinstance(part,dict) and set(part)<={'text','thought'} and
                isinstance(part.get('text'),str) and not part.get('thought')):
            parts.append(part['text'])
        else:omitted['non_text_blocks']=omitted.get('non_text_blocks',0)+1
    return '\n'.join(parts)


def _gemini(candidate):
    path=candidate['path'];data=path.read_bytes()
    if len(data)>MAX_BYTES:raise ValueError('Gemini history exceeds bounds')
    if path.suffix=='.jsonl':
        lines=data.splitlines()
        if len(lines)>MAX_ROWS or any(len(x)>MAX_CELL for x in lines):raise ValueError('Gemini journal exceeds bounds')
        records=[_decode(x) for x in lines if x.strip()];head=records.pop(0)
    else:
        head=_decode(data);records=head.get('messages',[])
    if not isinstance(records,list) or len(records)>MAX_ROWS:raise ValueError('Gemini message count exceeds bounds')
    if head.get('sessionId')!=candidate['native_id'] or head.get('projectHash')!=candidate['project_hash']:
        raise ValueError('Gemini session changed identity or project')
    folded={};omitted={'native_session_metadata':1}
    for row in records:
        if not isinstance(row,dict):raise ValueError('malformed Gemini journal record')
        if '$set' in row:
            if set(row)!= {'$set'} or not isinstance(row['$set'],dict) or set(row['$set'])-{'lastUpdated','tokens','model'}:
                raise ValueError('unsupported semantic Gemini journal patch')
            omitted['journal_metadata_updates']=omitted.get('journal_metadata_updates',0)+1;continue
        if row.get('type') in ('summary','compression','chat_compression'):
            raise ValueError('compacted Gemini history unsupported')
        mid=row.get('id')
        if not isinstance(mid,str) or not 1<=len(mid)<=128:raise ValueError('Gemini message ID missing or oversized')
        if mid in folded:
            if folded[mid].get('type')!=row.get('type'):raise ValueError('Gemini message role changed')
            omitted['superseded_message_revisions']=omitted.get('superseded_message_revisions',0)+1
        folded[mid]=row
    messages=[]
    for row in folded.values():
        role={'user':'user','gemini':'assistant'}.get(row.get('type'))
        if row.get('thoughts'):omitted['reasoning_records']=omitted.get('reasoning_records',0)+1
        if not role or row.get('toolCalls'):
            omitted['tools_or_nonpublic_records']=omitted.get('tools_or_nonpublic_records',0)+1;continue
        text=_text(row.get('content'),omitted)
        if text.strip():messages.append({'role':role,'content':text})
    return messages,omitted,digest(data),'native-file-bytes'


def _validate_selected_scope(connection,candidate,project):
    agent=candidate['agent'];table,field=('session','directory') if agent=='opencode' else ('sessions','cwd')
    names=_columns(connection,table,('id',field))
    flags=('parent_id','revert','time_compacting','time_archived') if agent=='opencode' else ('parent_session_id','archived')
    row=connection.execute('SELECT '+field+','+','.join(_optional(names,n) for n in flags)+
                           ' FROM '+table+' WHERE id=?',(candidate['native_id'],)).fetchone()
    if row is None or not _inside(row[field],project) or any(row[n] not in (None,0,False,'','null') for n in flags):
        raise ValueError('native session scope or lineage changed before reading')


def _opencode(candidate,project):
    sid=candidate['native_id'];messages=[];omitted={'native_session_metadata':1}
    with _db(candidate['path']) as connection:
        _validate_selected_scope(connection,candidate,project)
        _columns(connection,'message',('id','session_id','time_created','data'))
        _columns(connection,'part',('id','session_id','message_id','time_created','data'))
        rows=_bounded_rows(connection.execute("SELECT id,json_extract(data,'$.role') AS role,json_extract(data,'$.finish') AS finish,"
            "json_extract(data,'$.parentID') AS parent,json_extract(data,'$.path.cwd') AS cwd,"
            "json_type(data,'$.error') AS error,json_type(data,'$.summary') AS summary "
            "FROM message WHERE session_id=? ORDER BY time_created,id LIMIT ?",(sid,MAX_ROWS+1)))
        parts={};seen_parts=0;part_bytes=0
        for part in connection.execute("SELECT id AS part_id,message_id,json_extract(data,'$.type') AS kind,"
                "CASE WHEN json_extract(data,'$.type')='text' THEN data ELSE NULL END AS text_data "
                "FROM part WHERE session_id=? ORDER BY time_created,id LIMIT ?",(sid,MAX_ROWS+1)):
            seen_parts+=1
            if seen_parts>MAX_ROWS:raise ValueError('OpenCode part count exceeds bounds')
            part_bytes+=sum(len(v.encode()) if isinstance(v,str) else 32 for v in part)
            if part_bytes>MAX_BYTES:raise ValueError('OpenCode parts exceed byte budget')
            parts.setdefault(part['message_id'],[]).append(dict(part))
        last_user=None
        for row in rows:
            if len(messages)>1000:raise ValueError('too many visible native messages')
            if row['cwd'] is not None and not _inside(row['cwd'],project):raise ValueError('OpenCode message escaped project scope')
            if row['summary']=='true':raise ValueError('compacted OpenCode history unsupported')
            text=[]
            for part in parts.pop(row['id'],[]):
                if part['kind']=='text':
                    value=_decode(part['text_data'].encode())
                    if (value.get('sessionID',sid)!=sid or value.get('messageID',row['id'])!=row['id'] or
                            value.get('id',part['part_id'])!=part['part_id']):raise ValueError('OpenCode part link mismatch')
                    if not value.get('synthetic') and not value.get('ignored') and isinstance(value.get('text'),str):text.append(value['text'])
                    else:omitted['synthetic_or_ignored_text']=omitted.get('synthetic_or_ignored_text',0)+1
                else:omitted['non_text_parts']=omitted.get('non_text_parts',0)+1
            role=row['role']
            if role=='user':last_user=row['id']
            if role=='assistant' and row['parent'] not in (None,last_user):raise ValueError('OpenCode assistant lineage mismatch')
            if role not in ('user','assistant') or (role=='assistant' and (row['finish'] not in ('stop','end_turn') or row['error'] not in (None,'null'))):
                omitted['nonfinal_or_nonpublic_messages']=omitted.get('nonfinal_or_nonpublic_messages',0)+1;continue
            content='\n'.join(text)
            if content.strip():messages.append({'role':role,'content':content})
        if parts:raise ValueError('OpenCode parts refer to missing messages')
    return messages,omitted,digest(canonical({'id':sid,'messages':messages,'omitted':omitted})),'selected-visible-session'


def _hermes(candidate,project):
    messages=[];omitted={'native_session_metadata':1};sid=candidate['native_id']
    with _db(candidate['path']) as connection:
        _validate_selected_scope(connection,candidate,project)
        names=_columns(connection,'messages',('id','session_id','role','content'))
        fields=['role',"CASE WHEN role IN ('user','assistant') THEN content ELSE NULL END AS content"]
        fields += [_optional(names,n) for n in ('active','compacted','_compressed_summary','finish_reason')]
        for output,columns in [('has_tools',('tool_calls','tool_call_id')),('has_reasoning',('reasoning','reasoning_content','reasoning_details'))]:
            tests=[n+" IS NOT NULL AND "+n+" NOT IN ('','[]','{}','null')" for n in columns if n in names]
            fields.append('CASE WHEN '+(' OR '.join('('+t+')' for t in tests) or '0')+' THEN 1 ELSE 0 END AS '+output)
        rows=connection.execute('SELECT '+','.join(fields)+' FROM messages WHERE session_id=? ORDER BY id LIMIT ?',(sid,MAX_ROWS+1))
        total=0
        for number,row in enumerate(rows,1):
            if number>MAX_ROWS:raise ValueError('Hermes message count exceeds bounds')
            if row['active']==0:
                omitted['inactive_messages']=omitted.get('inactive_messages',0)+1;continue
            if row['compacted'] or row['_compressed_summary']:raise ValueError('active compacted Hermes history unsupported')
            if row['has_reasoning']:omitted['reasoning_records']=omitted.get('reasoning_records',0)+1
            if row['role'] not in ('user','assistant') or row['has_tools'] or row['finish_reason'] not in (None,'stop','end_turn'):
                omitted['tools_or_nonpublic_records']=omitted.get('tools_or_nonpublic_records',0)+1;continue
            text=row['content']
            if isinstance(text,str) and text.strip():
                total+=len(text.encode())
                if total>MAX_BYTES or len(messages)>=1000:raise ValueError('Hermes visible text exceeds bounds')
                messages.append({'role':row['role'],'content':text})
    return messages,omitted,digest(canonical({'id':sid,'messages':messages,'omitted':omitted})),'selected-visible-session'


def read_session(project,session_id,stores):
    candidates,_=discover(project,stores)
    match=next((c for c in candidates if c['id']==session_id),None)
    if match is None:raise ValueError('native source changed or is outside selected project')
    if match['agent']=='gemini':result=_gemini(match)
    elif match['agent']=='opencode':result=_opencode(match,project)
    else:result=_hermes(match,project)
    messages,omitted,fingerprint,kind=result
    if len(canonical(messages))>MAX_BYTES:raise ValueError('native visible source exceeds bounds')
    return match['agent'],messages,omitted,fingerprint,kind
