"""Offline, bounded resource inventory and byte-preserving recovery kits.

Explicit JSON/JSONL/ZIP/folder inputs only. No account access, URL fetch, tool
replay, database discovery or native-session restoration. References are claims
in source data, not permission to read arbitrary paths. Historical tool payloads
are snapshots, never replayed updates or proof of the final artifact version.
"""
import argparse
import io
from html.parser import HTMLParser
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from urllib.parse import unquote, urlsplit, urlunsplit
import zipfile

from .portable import canonical, digest, _decode
from .native_session_auto import _redact

SCHEMA = 'owl-resource-inventory-1'
KIT = 'owl-resource-kit-1'
MAX_FILE = 64 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_META = 16 * 1024 * 1024
MAX_JSON = 32 * 1024 * 1024
MAX_FILES = 2500
MAX_ENTRIES = 10000
MAX_REFS = 12000
MAX_NODES = 150000
PROVIDERS = ('claude', 'chatgpt', 'codex', 'cursor', 'gemini', 'opencode', 'hermes', 'generic')
DENIED_DIRS = {'.git', '.ssh', '.aws', '.azure', '.config', '.codex', '.claude', '.cursor',
               '.gemini', '.hermes', '.venv', 'node_modules', '__pycache__', 'secrets'}
DENIED_NAMES = {'auth.json', 'credentials.json', 'secrets.json', 'id_rsa', 'id_ed25519',
                '.netrc', '.npmrc', '.pypirc', 'cookies', 'cookies.sqlite', 'keychain'}
DENIED_SUFFIXES = ('.pem', '.key', '.p12', '.pfx', '.kdbx', '.keychain-db', '.sqlite', '.sqlite3', '.db', '.vscdb', '.vscdb.backup')
META_NAMES = {'conversations.json', 'projects.json', 'artifacts.json', 'attachments.json',
              'resources.json', 'myactivity.json', 'messages.json', 'chat.json', 'export.json'}
GROUPS = {'attachments', 'files', 'artifacts', 'resources', 'documents', 'assets', 'filerefs', 'references',
          'attachment', 'file', 'artifact', 'resource', 'document', 'asset', 'filedata', 'uploadedfiles'}
PATH_KEYS = ('filepath', 'localpath', 'relativepath', 'downloadpath', 'path')
URI_KEYS = ('assetpointer', 'fileuri', 'downloadurl', 'artifacturl', 'exporturl', 'uri', 'url')
ID_KEYS = ('fileid', 'artifactid', 'artifactuuid', 'fileuuid', 'resourceid', 'documentid', 'textdocid', 'id', 'uuid')
NAME_KEYS = ('filename', 'name', 'title')
LIMITATIONS = [
    'Only explicitly supplied inputs are inspected; absent/unlisted export resources cannot be inferred.',
    'No URLs are fetched, accounts accessed, clients started, databases decoded or tool commands replayed.',
    'Cursor/Codex/etc labels identify supplied data; generic field reading is not acceptance of every native export schema.',
    'Name-only candidates and ambiguous matches remain unresolved; their files can still be preserved independently.',
    'Inline historical content is a snapshot, not proof of a current file, applied update or artifact runtime.',
    'Files are inert owner-only copies. Binary/archive contents are not semantically validated; secret detection is heuristic.',
    'Only metadata reference URLs lose queries/fragments; byte-preserved files may themselves contain private data.',
    'Original exports remain necessary. This kit is not native cloud-account or agent-session restoration.',
]


def _counts(files, refs):
    return {'available_files':sum(f['status']=='available' for f in files),
                'metadata_files':sum(f['status']=='metadata_only' for f in files),
                'blocked_files':sum(f['status'].startswith('blocked_') for f in files),
                'inline_snapshots':sum(f['origin'] in ('inline_artifact_snapshot','historical_tool_payload','historical_patch_payload','derived_text_snapshot') for f in files),
                'available_references':sum(r['status'].startswith('available_') for r in refs),
                'unresolved_references':sum(not r['status'].startswith('available_') for r in refs),
                'missing_references':sum(r['status'] in ('missing','unsafe_reference','hash_mismatch','invalid_hash') for r in refs),
                'link_only_references':sum(r['status']=='link_only' for r in refs),
                'ambiguous_references':sum(r['status']=='ambiguous' for r in refs),
                'name_candidates':sum(r['status']=='candidate_by_name' for r in refs),
                'snapshot_only_references':sum(r['status']=='snapshot_only' for r in refs)}


def _safe_metadata(value):
    if isinstance(value,str):return _redact(value)[0]
    if isinstance(value,list):return [_safe_metadata(v) for v in value]
    if isinstance(value,dict):return {k:_safe_metadata(v) for k,v in value.items()}
    return value


def _key(value):
    return re.sub(r'[_-]', '', value).lower()


def _scope(fields, group, inherited):
    """Explicit identifiers only; conflicting nested declarations stay visible."""
    result={k:list(v) for k,v in (inherited or {}).items()}
    for category,keys in (('project_ids',('projectid','projectuuid')),
                          ('conversation_ids',('conversationid','conversationuuid','chatid','chatuuid'))):
        values=[fields[k] for k in keys if isinstance(fields.get(k),str)]
        identity_record=(category=='conversation_ids' and any(k in fields for k in ('mapping','chatmessages')) or
                         category=='project_ids' and group=='projects')
        if identity_record and not values:
            identity=next((fields[k] for k in ('uuid','id') if isinstance(fields.get(k),str)),None)
            if identity:values=[identity]
        for value in values:
            if 0<len(value)<=180:
                target=result.setdefault(category,[])
                if value not in target:target.append(value)
        if len(result.get(category,[]))>12:raise ValueError('too many conflicting resource scope identifiers')
    return result


def _blocked(name):
    parts = name.replace('\\', '/').split('/')
    return any(p.lower() in DENIED_DIRS or p.lower() in DENIED_NAMES or
               p.lower().startswith('.env') and p.lower() != '.env.example' or
               p.lower().endswith(DENIED_SUFFIXES) for p in parts)


def _path(value, *, exists=True):
    if not str(value).strip():raise ValueError('explicit resource path required')
    if _redact(str(value))[1]:raise ValueError('secret-like input/output path refused')
    path = Path(value).expanduser().absolute()
    # Permit only the standard macOS filesystem aliases, not arbitrary user links.
    for item in [*reversed(path.parents), path]:
        if item.is_symlink() and str(item) not in ('/tmp', '/var', '/etc'):
            raise ValueError('symlinked source/output path is not supported')
    return path.resolve(strict=exists)


def _open_dir(path):
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd); fd = child
        return fd
    except BaseException:
        os.close(fd); raise


def _read_at(fd, name, limit=MAX_FILE):
    handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(handle)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
            raise ValueError('unsafe, linked or oversized input file')
        with os.fdopen(handle, 'rb', closefd=False) as stream:
            raw = stream.read(limit + 1)
        after = os.fstat(handle)
        if (len(raw) > limit or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise ValueError('input file changed while reading')
        return raw
    finally:
        os.close(handle)


def _read(path, limit=MAX_FILE):
    fd = _open_dir(path.parent)
    try: return _read_at(fd, path.name, limit)
    finally: os.close(fd)


def _relative(name):
    if (not isinstance(name, str) or not name or len(name) > 1500 or
            any(ord(c) < 32 or 127 <= ord(c) < 160 for c in name)):
        return None
    name = name.replace('\\', '/')
    if name.startswith('/') or re.match(r'^[A-Za-z]:', name): return None
    parts = name.split('/')
    if any(p in ('', '.', '..') for p in parts): return None
    return '/'.join(parts)


def _reference_paths(value, declared_in):
    """Lexical within-input alternatives, never filesystem resolution of a reference."""
    value=unquote(value).replace('\\','/')
    if not value or value.startswith('/') or re.match(r'^[A-Za-z]:',value) or any(ord(c)<32 for c in value):return []
    result=[]
    direct=_relative(value)
    if direct:result.append(direct)
    parts=list(PurePosixPath(declared_in).parent.parts)
    for part in value.split('/'):
        if part in ('','.'):continue
        if part=='..':
            if not parts:return result
            parts.pop()
        else:parts.append(part)
    relative=_relative('/'.join(parts))
    if relative and relative not in result:result.append(relative)
    return result


def _display(value):
    text = str(value)
    return ''.join(c if ord(c) >= 32 and not 127 <= ord(c) < 160 and
                   not 0x202a <= ord(c) <= 0x202e and not 0x2066 <= ord(c) <= 0x2069
                   else '\\u'+format(ord(c), '04x') for c in text)


def _uri(value):
    if not isinstance(value, str) or len(value) > 2000: return None
    try:
        u = urlsplit(value)
        if u.scheme in ('http', 'https') and u.hostname and not u.username and not u.password:
            # Query/fragment may contain signed access tokens; never copy them.
            return urlunsplit((u.scheme, u.netloc, u.path, '', ''))
    except ValueError: pass
    return None


class _Collector:
    def __init__(self):
        self.sources=[]; self.files=[]; self.refs=[]; self.warnings=[]; self.payload={}
        self.bytes=0; self.entries=0; self.nodes=0; self.current_file=''

    def count(self, amount):
        self.bytes += amount
        if self.bytes > MAX_TOTAL: raise ValueError('resource inputs exceed 256 MiB; use explicit smaller batches')

    def row(self, source, name, raw=None, status='available', origin='local_file', detail=None):
        if len(self.files) >= MAX_FILES: raise ValueError('resource inventory exceeds 2500 entries')
        if _blocked(name):status='blocked_sensitive_path'
        if _redact(name)[1]: name=_redact(name)[0];status='blocked_secret_pattern'
        row={'id':'f'+str(len(self.files)+1), 'source':source['id'], 'provider':source['provider'],
             'name':name, 'origin':origin, 'status':status, 'size':None, 'sha256':None}
        if raw is not None:
            row.update(size=len(raw), sha256=digest(raw))
            if _redact(raw.decode('utf-8', errors='ignore'))[1]: row['status']='blocked_secret_pattern'
            if row['status']=='available': self.payload[row['id']]=raw
        if detail: row['detail']=detail
        self.files.append(row)
        return row

    def ref(self, source, pointer, *, name=None, identity=None, location=None, sha=None, kind='declared_resource', scope=None):
        def small(v): return v if isinstance(v,str) and 0 < len(v) <= 2000 else None
        name,identity,location=small(name),small(identity),small(location)
        if not any((name,identity,location)): return
        if len(self.refs)>=MAX_REFS: raise ValueError('too many resource references')
        raw_location=location
        safe_location=_uri(location) if location else None
        if safe_location is not None: safe_location=_redact(safe_location)[0]
        if location and safe_location is None:
            try:
                parsed=urlsplit(location)
                if parsed.scheme in ('file-service','sandbox','file'):
                    safe_location=urlunsplit((parsed.scheme,parsed.netloc,parsed.path,'',''))
            except ValueError: pass
        if location and safe_location is None:
            # Keep inert path/opaque URI text, but strip known secret patterns.
            safe_location=_redact(location)[0]
            if '://' in location and not location.startswith(('file-service://','file://')):
                safe_location='[unsupported or credential-bearing URI]'
        if safe_location is not None:safe_location=_redact(safe_location)[0]
        self.refs.append({'id':'r'+str(len(self.refs)+1),'source':source['id'],'provider':source['provider'],
                          'pointer':pointer,'declared_in':self.current_file,'kind':kind,'name':_redact(name)[0] if name else None,
                          'resource_id':_redact(identity)[0] if identity else None,
                          'location':safe_location,
                          'location_redacted':bool(raw_location and raw_location!=safe_location),
                          'expected_sha256':sha.lower() if isinstance(sha,str) and re.fullmatch('[0-9a-fA-F]{64}',sha) else None,
                          'invalid_expected_hash':sha is not None and not (isinstance(sha,str) and re.fullmatch('[0-9a-fA-F]{64}',sha))})
        if scope:self.refs[-1]['scope']=scope

    def metadata(self, source, name, raw):
        """Read common explicit fields; never interpret free text as shell/actions."""
        ext=Path(name).suffix.lower()
        if ext not in ('.json','.jsonl'): return False
        known=Path(name).name.lower() in META_NAMES or ext=='.jsonl'
        if len(raw)>MAX_JSON:
            if known: raise ValueError('resource metadata exceeds 32 MiB')
            return False
        try:
            if ext=='.jsonl':
                lines=raw.splitlines()
                if len(lines)>60000: raise ValueError('too many metadata lines')
                objects=[_decode(line) for line in lines if line.strip()]
            else: objects=[_decode(raw)]
        except (ValueError, UnicodeError, RecursionError):
            if known: self.warnings.append({'source':source['id'],'name':name,'kind':'unreadable_metadata_references_unknown'})
            return known
        references_before=len(self.refs)
        for obj in objects:
            if isinstance(obj,dict) and any(k in obj for k in ('messages','chat_messages','mapping','history')): known=True
            group=Path(name).name.lower().removesuffix('.json')
            self.visit(source,obj,name,group if group in GROUPS or group=='projects' else '',0)
        if known and len(self.refs)==references_before:
            self.warnings.append({'source':source['id'],'name':name,'kind':'no_recognized_resource_declarations'})
        return known

    def text_references(self,source,name,raw):
        if Path(name).suffix.lower() not in ('.md','.markdown','.txt','.html','.htm'):return
        text=raw.decode('utf-8',errors='replace')
        def add(location,kind):
            if not location or location.startswith(('#','mailto:','javascript:','data:')):return
            self.ref(source,name,location=location,kind=kind)
        if Path(name).suffix.lower() in ('.html','.htm'):
            class Links(HTMLParser):
                def handle_starttag(self,tag,attrs):
                    for key,value in attrs:
                        if key in ('src','href') and isinstance(value,str):add(value,'html_resource_link')
            Links().feed(text)
        else:
            for match in re.finditer(r'!?\[[^\]\n]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)',text):
                add(match.group(1),'markdown_resource_link')
            for match in re.finditer(r'(?:sandbox:/mnt/data/|file-service://)[^\s<>"\]\)]+',text):
                add(match.group(),'text_resource_uri')

    def visit(self, source, obj, pointer, group, depth, scope=None):
        self.nodes+=1
        if self.nodes>MAX_NODES or depth>40: raise ValueError('resource metadata nesting/node limit exceeded')
        if isinstance(obj,list):
            for i,v in enumerate(obj): self.visit(source,v,pointer+'/'+str(i),group,depth+1,scope)
        elif isinstance(obj,dict):
            fields={_key(k):v for k,v in obj.items() if isinstance(k,str)}
            scope=_scope(fields,group,scope)
            if source['provider']=='gemini':
                # Reuse the existing explicit Takeout conversation-URL reader;
                # a title or an arbitrary URL never establishes an identity.
                from .cloud_exports import _gemini_id
                identity=_gemini_id(obj)
                if identity:scope=_scope({'conversationid':identity},'',scope)
            def first(keys): return next((fields[k] for k in keys if isinstance(fields.get(k),str)),None)
            resource=(group in GROUPS or fields.get('type') in ('artifact','file','image','attachment','resource') or
                      any(k in fields for k in ('assetpointer','filepath','localpath','filename','fileuri','artifacturl','downloadurl')))
            if resource:
                self.ref(source,pointer,name=first(NAME_KEYS),identity=first(ID_KEYS),
                         location=first(PATH_KEYS) or first(URI_KEYS),sha=fields.get('sha256'),scope=scope)
            # Explicit artifact content snapshots, not arbitrary message text.
            inline=first(('content','code','text')) if group=='artifacts' or fields.get('type')=='artifact' else None
            if inline is not None:
                label=first(('filename','name','title')) or 'artifact-snapshot.txt'
                if len(inline.encode())>MAX_FILE: raise ValueError('inline artifact too large')
                self.count(len(inline.encode()));row=self.row(source,label,inline.encode(),origin='inline_artifact_snapshot',
                                                        detail='Historical supplied content; latest version/runtime unverified')
                row['metadata_pointer']=pointer;row['declared_resource_id']=_redact(first(ID_KEYS) or '')[0]
            extracted=first(('extractedcontent','extractedtext')) if resource else None
            if extracted is not None:
                encoded=extracted.encode();self.count(len(encoded))
                if len(encoded)>MAX_FILE:raise ValueError('extracted resource text too large')
                label=(first(NAME_KEYS) or 'attachment')+'-extracted.txt'
                row=self.row(source,label,encoded,origin='derived_text_snapshot',
                             detail='Extracted text only; original attachment bytes are not reconstructed')
                row['metadata_pointer']=pointer;row['declared_resource_id']=_redact(first(ID_KEYS) or '')[0]
            tool=fields.get('name') or fields.get('recipient')
            data=fields.get('input') or fields.get('arguments')
            if isinstance(data,str) and len(data.encode())<=MAX_JSON:
                try:data=_decode(data.encode())
                except (ValueError,UnicodeError,RecursionError):data=None
            if fields.get('recipient') in ('canmore.create_textdoc','canmore.update_textdoc'):
                content=fields.get('content')
                parts=content.get('parts') if isinstance(content,dict) else None
                if isinstance(parts,list) and len(parts)==1 and isinstance(parts[0],str):
                    try:data=_decode(parts[0].encode())
                    except (ValueError,UnicodeError,RecursionError):data=None
            if isinstance(tool,str) and isinstance(data,dict):
                short=tool.rsplit('.',1)[-1]
                command=data.get('command') if short=='artifacts' else short
                if command in ('create','rewrite','create_textdoc','create_artifact','write_file','create_file'):
                    content=data.get('content')
                    if isinstance(content,str):self.snapshot(source,pointer,data,content.encode(),False,scope)
                elif command in ('update','patch','update_textdoc','update_artifact'):
                    self.snapshot(source,pointer,data,canonical(data),True,scope)
            for k,v in obj.items():
                token=str(k).replace('~','~0').replace('/','~1')
                key=_key(k) if isinstance(k,str) else ''
                if key in GROUPS and isinstance(v,str):
                    self.ref(source,pointer+'/'+token,location=v,kind='listed_resource',scope=scope)
                if key in GROUPS and isinstance(v,list):
                    for i,item in enumerate(v):
                        if isinstance(item,str): self.ref(source,pointer+'/'+token+'/'+str(i),location=item,kind='listed_resource',scope=scope)
                # Stringified function arguments are data, never executed.
                if key=='arguments' and isinstance(v,str) and len(v)<200000:
                    try: nested=_decode(v.encode())
                    except (ValueError, UnicodeError, RecursionError): pass
                    else: self.visit(source,nested,pointer+'/'+token,'files',depth+1,scope)
                elif isinstance(v,(dict,list)):
                    self.visit(source,v,pointer+'/'+token,key,depth+1,scope)
                elif isinstance(v,str) and key in ('text','content'):
                    for match in re.finditer(r'(?:sandbox:/mnt/data/|file-service://)[^\s<>"\]\)]+',v):
                        self.ref(source,pointer+'/'+token,location=match.group(),kind='text_resource_uri',scope=scope)

    def snapshot(self,source,pointer,data,encoded,patch,scope=None):
        self.count(len(encoded))
        if len(encoded)>MAX_FILE:raise ValueError('historical artifact payload too large')
        identity=str(data.get('id') or data.get('textdoc_id') or '')
        original=data.get('path') or data.get('file_path') or data.get('filename') or data.get('name') or identity or 'artifact'
        label=str(original)+('-unapplied-update.json' if patch else '-snapshot.txt')
        row=self.row(source,label,encoded,origin='historical_patch_payload' if patch else 'historical_tool_payload',
                     status='blocked_sensitive_path' if _blocked(str(original)) else 'available',
                     detail='Unapplied historical payload; not proof of execution, current file or final artifact state')
        row['metadata_pointer']=pointer;row['declared_resource_id']=_redact(identity)[0]
        self.ref(source,pointer,identity=identity or label,kind='historical_artifact',scope=scope)
        if patch:self.warnings.append({'source':source['id'],'name':pointer,'kind':'historical_artifact_update_not_replayed'})

    def consume(self, source, name, raw, origin):
        if _blocked(name):self.row(source,name,status='blocked_sensitive_path',origin=origin);return
        self.count(len(raw));self.current_file=name
        metadata=self.metadata(source,name,raw)
        self.text_references(source,name,raw)
        resource_folder=any(_key(p) in GROUPS for p in PurePosixPath(name).parts[:-1])
        metadata=metadata and source['kind']!='local_copy' and not resource_folder
        self.row(source,name,raw,status='metadata_only' if metadata else 'available',origin=origin,
                 detail='Keep original export; this kit inventories resources, not chat restoration' if metadata else None)

    def walk(self, source, directory, fd, prefix='', depth=0):
        if depth>20:raise ValueError('local folder nesting exceeds resource limit')
        with os.scandir(fd) as entries: names=sorted(e.name for e in entries)
        for name in names:
            self.entries+=1
            if self.entries>MAX_ENTRIES:raise ValueError('too many local resource entries')
            rel=prefix+name;info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            if _blocked(rel):self.row(source,rel,status='blocked_sensitive_path');continue
            if stat.S_ISDIR(info.st_mode):
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                try:self.walk(source,directory,child,rel+'/',depth+1)
                finally:os.close(child)
            elif not stat.S_ISREG(info.st_mode) or info.st_nlink!=1:
                self.row(source,rel,status='blocked_link_or_special')
            elif info.st_size>MAX_FILE:self.row(source,rel,status='blocked_size_limit')['size']=info.st_size
            else:
                try:raw=_read_at(fd,name)
                except PermissionError:self.row(source,rel,status='blocked_unreadable')
                else:self.consume(source,rel,raw,'local_file')

    def source(self, provider, value, copies=False):
        provider='chatgpt' if provider=='gpt' else provider
        if provider not in PROVIDERS:raise ValueError('unsupported label; use generic for other local exports')
        path=_path(value,exists=False)
        try:info=path.lstat()
        except FileNotFoundError:info=None
        if _redact(str(path))[1]:raise ValueError('secret-like value in input path; rename safely before collection')
        source={'id':'s'+str(len(self.sources)+1),'provider':provider,'path':str(path),
                'kind':'local_copy' if copies else 'export_or_folder','is_directory':bool(info and stat.S_ISDIR(info.st_mode)),'sha256':None}
        self.sources.append(source)
        if info is None:
            self.row(source,path.name,status='blocked_missing_input')
            self.warnings.append({'source':source['id'],'name':path.name,'kind':'explicit_input_not_found'})
            return
        if stat.S_ISDIR(info.st_mode):
            fd=_open_dir(path)
            try:self.walk(source,path,fd)
            finally:os.close(fd)
        elif stat.S_ISREG(info.st_mode):
            if _blocked(path.name):self.row(source,path.name,status='blocked_sensitive_path');return
            limit=MAX_TOTAL if path.suffix.lower()=='.zip' and not copies else MAX_FILE
            if info.st_size>limit:
                self.row(source,path.name,status='blocked_size_limit')['size']=info.st_size;return
            raw=_read(path,limit)
            source['sha256']=digest(raw)
            if path.suffix.lower()=='.zip' and not copies:
                self.count(len(raw))
                try:
                    with zipfile.ZipFile(io.BytesIO(raw)) as z:
                        names=set();total=0;infos=z.infolist()
                        if len(infos)>MAX_ENTRIES:raise ValueError('too many resource ZIP entries')
                        for item in infos:
                            name=item.filename.rstrip('/') if item.is_dir() else item.filename
                            if not _relative(name) or name in names:raise ValueError('unsafe or duplicate ZIP path')
                            names.add(name);mode=(item.external_attr>>16)&0o170000
                            if mode not in (0,stat.S_IFREG,stat.S_IFDIR) or item.flag_bits&1:
                                raise ValueError('linked/special/encrypted resource ZIP entry')
                            if item.is_dir():continue
                            if _blocked(name):self.row(source,name,status='blocked_sensitive_path',origin='export_member');continue
                            if item.file_size>MAX_FILE:
                                self.row(source,name,status='blocked_size_limit',origin='export_member')['size']=item.file_size;continue
                            if item.file_size>max(1,item.compress_size)*200:raise ValueError('highly compressed resource ZIP member')
                            total+=item.file_size
                            if total>MAX_TOTAL:raise ValueError('unpacked resource ZIP exceeds limit')
                            self.consume(source,name,z.read(item),'export_member')
                except (zipfile.BadZipFile,RuntimeError,EOFError,NotImplementedError):
                    raise ValueError('unreadable resource ZIP') from None
            else:self.consume(source,path.name,raw,'local_copy' if copies else 'local_file')
        else:raise ValueError('resource input must be a regular file or directory')

    def resolve(self):
        available=[f for f in self.files if f['status']=='available' and f['origin'] not in
                   ('inline_artifact_snapshot','historical_tool_payload','historical_patch_payload','derived_text_snapshot')]
        for ref in self.refs:
            pool=[f for f in available if f['provider'] in (ref['provider'],'generic') or ref['provider']=='generic']
            location=ref['location'] or '';path=None;identity=ref['resource_id'];unsafe=False;absolute=[];paths=[]
            if location.startswith('file-service://'):identity=location[len('file-service://'):]
            elif location.startswith('sandbox:/mnt/data/'):
                paths=_reference_paths(location[len('sandbox:/mnt/data/'):],ref['declared_in']);path=paths[0] if paths else None;unsafe=not paths
            elif location and not _uri(location):
                if location.startswith('file://'):
                    parsed=urlsplit(location)
                    if parsed.netloc not in ('','localhost'):unsafe=True
                    location=unquote(parsed.path)
                if location.startswith('/'):
                    for source in self.sources:
                        root=source['path'];prefix=root.rstrip('/')+'/'
                        if source['is_directory'] and location.startswith(prefix):
                            relative=_relative(location[len(prefix):])
                            absolute.extend(f for f in pool if f['source']==source['id'] and f['name']==relative)
                            if relative is not None: path=relative
                        elif not source['is_directory'] and location==root:
                            absolute.extend(f for f in pool if f['source']==source['id'] and f['name']==Path(root).name)
                            path=Path(root).name
                    unsafe=unsafe or path is None
                else:
                    paths=_reference_paths(location,ref['declared_in']);path=paths[0] if paths else None;unsafe=not paths
            exact=absolute or [f for f in pool if f['source']==ref['source'] and f['name'] in paths]
            by_id=[f for f in pool if identity and (identity in PurePosixPath(f['name']).parts or
                    PurePosixPath(f['name']).name.startswith(identity+'-'))]
            name=ref['name'] or (PurePosixPath(path).name if path else None)
            by_name=[f for f in pool if name and PurePosixPath(f['name']).name==PurePosixPath(name).name]
            matches=exact or by_id or by_name
            by_hash=[f for f in pool if ref['expected_sha256'] and f['sha256']==ref['expected_sha256']]
            if ref['invalid_expected_hash']:state='invalid_hash';matches=[]
            elif unsafe:state='unsafe_reference';matches=[]
            elif ref['expected_sha256']:
                matches=by_hash;state='available_hash' if by_hash else 'hash_mismatch'
            elif matches and len({f['sha256'] for f in matches})>1:state='ambiguous'
            elif exact:state='available_path'
            elif by_id:state='available_id'
            elif by_name:state='candidate_by_name'
            elif _uri(ref['location'] or ''):state='link_only'
            else:state='missing'
            snapshots=[f for f in self.files if f['source']==ref['source'] and f['status']=='available' and
                       f['origin'] in ('inline_artifact_snapshot','historical_tool_payload','historical_patch_payload','derived_text_snapshot') and
                       (f.get('metadata_pointer')==ref['pointer'] or identity and f.get('declared_resource_id')==identity)]
            if state=='missing' and snapshots:state='snapshot_only';matches=snapshots
            ref.update(status=state,candidates=[f['id'] for f in matches],snapshots=[f['id'] for f in snapshots])


    def finish(self):
        self.resolve()
        counts=_counts(self.files,self.refs)
        result={'schema':SCHEMA,'sources':self.sources,'files':self.files,'references':self.refs,
                'warnings':self.warnings,'counts':counts,'limitations':LIMITATIONS,
                'account_completeness':'unknown','network_calls':0,'native_session_restored':False}
        result=_safe_metadata(result)
        if len(canonical(result))>MAX_META:raise ValueError('resource inventory metadata exceeds limit')
        return result


def _collect(sources, copies):
    if not 1<=len(sources)+len(copies)<=12:raise ValueError('provide 1..12 explicit exports/folders/local copies')
    collector=_Collector()
    for provider,path in sources:collector.source(provider,path)
    for path in copies:collector.source('generic',path,copies=True)
    return collector.finish(),collector.payload


def preview(sources, copies=()):
    result,_=_collect(sources,copies)
    return {'inventory':result,'review_sha256':digest(canonical(result)),'model_calls':0}


def report(inventory):
    lines=['OWL local resource report','', 'Account completeness: UNKNOWN; missing declarations cannot be reconstructed.', '', 'Counts: '+json.dumps(inventory['counts'],sort_keys=True),'',
           'Available/blocked files (original names; inert copies only):']
    for f in inventory['files']:
        lines.append('  '+f['status']+' | '+_display(f['name'])+' | '+str(f.get('saved_path') or '[not saved]')+' | '+f['origin']+' | '+_display(f.get('detail','')))
    lines.extend(['','Declared references:',
                  '  available_path/id/hash = local association only, not native restoration.',
                  '  candidate_by_name / ambiguous remain unresolved; snapshot_only is historical content.'])
    for ref in inventory['references']:
        lines.append('  '+ref['status']+' | '+_display(ref['name'] or ref['location'] or ref['resource_id'])+
                     ' | candidates: '+','.join(ref['candidates'])+' | historical/derived snapshots: '+','.join(ref.get('snapshots',[])))
    lines.extend(['','Coverage warnings:']+['  '+_display(w['kind'])+' | '+_display(w['name']) for w in inventory['warnings']])
    lines.extend(['','Limits:']+['  '+x for x in inventory['limitations']])
    return '\n'.join(lines)+'\n'


def _write(path,raw):
    parent=_open_dir(path.parent)
    try:
        fd=os.open(path.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=parent)
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
    finally:os.close(parent)


def _sync(path):
    fd=_open_dir(path)
    try:os.fsync(fd)
    finally:os.close(fd)


def save(sources, output, *, copies=(), approve_private_resources=False, review_sha256=None):
    if not approve_private_resources or not review_sha256:
        raise ValueError('review inventory and explicitly approve private resource copies')
    data,payload=_collect(sources,copies)
    if review_sha256!=digest(canonical(data)):raise ValueError('resource sources changed since review; preview again')
    output=_path(output,exists=False)
    for source in data['sources']:
        root=Path(source['path'])
        if output==root or root.is_dir() and output.is_relative_to(root):
            raise ValueError('resource output must be outside supplied input folders/files')
    if not output.parent.is_dir():raise ValueError('resource output parent must already exist')
    output.mkdir(mode=0o700)  # exclusive; failed writes remain incomplete, never delete caller data
    try:
        handle=_open_dir(output)
        try:os.mkdir('files',mode=0o700,dir_fd=handle)
        finally:os.close(handle)
        saved={}
        for row in data['files']:
            if row['status']!='available':continue
            sha=row['sha256']
            if sha not in saved:
                base=re.sub('[^A-Za-z0-9._-]','_',PurePosixPath(row['name']).name)[:80] or 'resource'
                saved[sha]='files/'+sha+'-'+base
                _write(output/saved[sha],payload[row['id']])
            row['saved_path']=saved[sha]
        _write(output/'inventory.json',canonical(data));_write(output/'RESOURCE_REPORT.txt',report(data).encode())
        hashes={p.relative_to(output).as_posix():digest(_read(p,MAX_META if p.name=='inventory.json' else MAX_FILE))
                for p in output.rglob('*') if p.is_file()}
        _sync(output/'files');_sync(output)
        _write(output/'READY.json',canonical({'schema':KIT,'files':hashes,'review_sha256':review_sha256}))
        _sync(output)
        checked=verify(output)
    except BaseException:
        # No rmtree/overwrite: a partial private output cannot pass verify.
        raise
    return dict(checked,output=str(output))


def verify(output):
    root=_path(output)
    if not root.is_dir() or (root.stat().st_mode&0o077 or root.stat().st_uid!=os.getuid()):raise ValueError('private resource kit directory required')
    ready=_decode(_read(root/'READY.json',MAX_META))
    if not isinstance(ready,dict) or set(ready)!={'schema','files','review_sha256'} or ready['schema']!=KIT:
        raise ValueError('resource kit READY invalid')
    hashes=ready['files']
    if not isinstance(hashes,dict) or len(hashes)>MAX_FILES+2 or not {'inventory.json','RESOURCE_REPORT.txt'}<=set(hashes):
        raise ValueError('resource kit inventory missing or oversized')
    expected=set(hashes)|{'READY.json'};actual=set();directories=set();total=0
    for path in root.rglob('*'):
        info=path.lstat()
        name=path.relative_to(root).as_posix()
        if stat.S_ISDIR(info.st_mode):
            if name!='files' or info.st_mode&0o077 or info.st_uid!=os.getuid():raise ValueError('unexpected or public resource directory')
            directories.add(name);continue
        actual.add(name)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_mode&0o077 or info.st_uid!=os.getuid():
            raise ValueError('unsafe resource kit member')
    if directories!={'files'} or actual!=expected:raise ValueError('unexpected or missing resource kit members')
    for name,sha in hashes.items():
        if not _relative(name) or name not in actual:raise ValueError('invalid resource kit path')
        raw=_read(root/name,MAX_META if name=='inventory.json' else MAX_FILE);total+=len(raw)
        if total>MAX_TOTAL+2*MAX_META or digest(raw)!=sha:raise ValueError('resource kit integrity failure')
    data=_decode(_read(root/'inventory.json',MAX_META))
    if not isinstance(data,dict) or data.get('schema')!=SCHEMA:raise ValueError('resource inventory schema invalid')
    if (data.get('network_calls')!=0 or data.get('native_session_restored') is not False or
            data.get('account_completeness')!='unknown' or
            not isinstance(data.get('files'),list) or len(data['files'])>MAX_FILES or
            not isinstance(data.get('references'),list) or len(data['references'])>MAX_REFS or
            not isinstance(data.get('sources'),list) or not 1<=len(data['sources'])<=12 or
            not isinstance(data.get('warnings'),list) or not isinstance(data.get('limitations'),list)):
        raise ValueError('invalid resource inventory structure/claims')
    file_ids=set();source_ids=set()
    for source in data['sources']:
        if (not isinstance(source,dict) or not isinstance(source.get('id'),str) or source['id'] in source_ids or
                not isinstance(source.get('provider'),str) or source.get('provider') not in PROVIDERS or not isinstance(source.get('path'),str)):
            raise ValueError('invalid resource source metadata')
        source_ids.add(source['id'])
    states={'available','metadata_only','blocked_sensitive_path','blocked_secret_pattern',
            'blocked_link_or_special','blocked_size_limit','blocked_unreadable','blocked_missing_input'}
    for row in data['files']:
        if (not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in file_ids or
                not isinstance(row.get('source'),str) or row.get('source') not in source_ids or
                not isinstance(row.get('status'),str) or row.get('status') not in states or
                not isinstance(row.get('name'),str) or not isinstance(row.get('origin'),str)):
            raise ValueError('invalid resource file metadata')
        if row['status']=='available' and (type(row.get('size')) is not int or not 0<=row['size']<=MAX_FILE or
                not isinstance(row.get('sha256'),str) or not re.fullmatch('[0-9a-f]{64}',row['sha256'])):
            raise ValueError('invalid available resource size/hash')
        file_ids.add(row['id'])
    ref_states={'available_hash','available_path','available_id','candidate_by_name','ambiguous',
                'unsafe_reference','hash_mismatch','invalid_hash','link_only','missing','snapshot_only'}
    for ref in data['references']:
        if (not isinstance(ref,dict) or not isinstance(ref.get('status'),str) or ref.get('status') not in ref_states or
                not {'name','location','resource_id','candidates'}<=set(ref) or
                not isinstance(ref['candidates'],list) or any(not isinstance(v,str) or v not in file_ids for v in ref['candidates'])):
            raise ValueError('invalid resource reference metadata')
        if ref['status'].startswith('available_'):
            selected=[f for f in data['files'] if f['id'] in ref['candidates']]
            if not selected or any(f['status']!='available' or f['origin'] in ('inline_artifact_snapshot','historical_tool_payload','historical_patch_payload','derived_text_snapshot') for f in selected):
                raise ValueError('invalid available resource association')
            if ref['status']=='available_hash' and any(f['sha256']!=ref.get('expected_sha256') for f in selected):
                raise ValueError('invalid expected resource hash association')
    if data.get('counts')!=_counts(data['files'],data['references']):raise ValueError('resource counts changed')
    if _safe_metadata(data)!=data:raise ValueError('secret-like resource metadata refused')
    clean=_decode(canonical(data))
    for row in clean['files']:row.pop('saved_path',None)
    if digest(canonical(clean))!=ready['review_sha256']:raise ValueError('resource review binding changed')
    available=[r for r in data['files'] if r['status']=='available']
    wanted={'inventory.json','RESOURCE_REPORT.txt'}
    for row in available:
        path=row.get('saved_path')
        if not isinstance(path,str) or not path.startswith('files/') or hashes.get(path)!=row['sha256']:
            raise ValueError('resource payload does not match reviewed inventory')
        raw=_read(root/path)
        if len(raw)!=row['size']:raise ValueError('resource size mismatch')
        if _redact(raw.decode('utf-8',errors='ignore'))[1]:raise ValueError('secret-like resource payload refused')
        wanted.add(path)
    if wanted!=set(hashes) or _read(root/'RESOURCE_REPORT.txt')!=report(data).encode():
        raise ValueError('resource report or payload membership changed')
    return {'status':'VERIFIED_LOCAL_RESOURCE_KIT','counts':data['counts'],'saved_unique_files':len(wanted)-2,
            'network_calls':0,'native_session_restored':False,'model_calls':0}


def _source(value):
    if '=' in value:
        provider,path=value.split('=',1)
        if provider in PROVIDERS or provider=='gpt':return provider,path
    return 'generic',value


def main(argv=None):
    cli=argparse.ArgumentParser(prog='owl resources',description='Inventory and preserve available local resource bytes; never fetch links')
    subs=cli.add_subparsers(dest='action',required=True)
    for action in ('preview','save'):
        p=subs.add_parser(action);p.add_argument('--source',action='append',default=[],help='[claude|gpt|codex|cursor|gemini|generic=]JSON/JSONL/ZIP/folder')
        p.add_argument('--local-copy',action='append',default=[],help='Explicit downloaded file/folder, never an inferred path')
        if action=='save':
            p.add_argument('--output',required=True);p.add_argument('--review-sha256',required=True)
            p.add_argument('--approve-private-resources',action='store_true')
    p=subs.add_parser('verify');p.add_argument('directory')
    args=cli.parse_args(argv)
    if args.action=='verify':result=verify(args.directory)
    else:
        sources=[_source(v) for v in args.source]
        result=(preview(sources,args.local_copy) if args.action=='preview' else
                save(sources,args.output,copies=args.local_copy,approve_private_resources=args.approve_private_resources,
                     review_sha256=args.review_sha256))
    print(json.dumps(result,ensure_ascii=True,sort_keys=True,indent=2));return 0
