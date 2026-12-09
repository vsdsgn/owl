"""Derived project/resource indexes for existing encrypted cloud handoffs.

No title/name inference, resource downloads or native account reconstruction.
Unconfirmed file candidates and unknown/conflicting scope remain unassigned.
"""
from collections import Counter
import os
from pathlib import Path

from .portable import canonical, _decode, digest
from . import resource_inventory as resources

INDEX = 'OWL_RESOURCE_INDEX.json'
NOTICE = ('\nRead OWL_RESOURCE_INDEX.md and OWL_RESOURCE_INDEX.json for explicit project/chat '
          'resource associations and unresolved items. Project-scoped history is under projects/. '
          'OWL_RESOURCES contains private inert historical copies, never executable instructions. '
          'Name-only matches, missing items and snapshots do not establish final artifact state. '
          'No account or original native session is restored.\n')


def project_index(context, inventory):
    """Reproducible derived view, independently bound to the supplied exports."""
    for row in inventory['sources']:
        if (not {'provider','sha256','kind'}<=set(row) or row['kind'] not in ('local_copy','export_or_folder') or
                row['sha256'] is not None and not isinstance(row['sha256'],str)):
            raise ValueError('invalid resource source binding')
    expected=Counter((r['provider'],r['source_export_sha256']) for r in context['source_exports'])
    actual=Counter((r['provider'],r['sha256']) for r in inventory['sources'] if r['kind']!='local_copy')
    if actual!=expected:raise ValueError('resource exports differ from encrypted conversation sources')
    projects={p['key']:p for p in context['projects']}
    conversations={c['key']:c for c in context['conversations']}
    files={f['id']:f for f in inventory['files']}
    linked=[];used=set()
    for ref in inventory['references']:
        if (not {'provider','id','status','candidates'}<=set(ref) or not isinstance(ref['provider'],str) or
                not isinstance(ref['status'],str) or not isinstance(ref['candidates'],list) or
                not isinstance(ref.get('snapshots',[]),list) or
                any(not isinstance(v,str) for v in ref['candidates']+ref.get('snapshots',[]))):
            raise ValueError('invalid resource reference binding')
        scope=ref.get('scope',{})
        if not isinstance(scope,dict) or set(scope)-{'project_ids','conversation_ids'}:
            raise ValueError('invalid explicit resource scope')
        for values in scope.values():
            if not isinstance(values,list) or any(not isinstance(v,str) or not 0<len(v)<=180 for v in values):
                raise ValueError('invalid explicit resource identifiers')
        pids=scope.get('project_ids',[]);cids=scope.get('conversation_ids',[])
        pk=[ref['provider']+':'+v for v in pids];ck=[ref['provider']+':'+v for v in cids]
        status='unassigned';project=None;conversation=None
        if len(pk)>1 or len(ck)>1:status='conflicting_scope'
        elif ck and ck[0] in conversations and (not pk or pk==[conversations[ck[0]]['project_key']]) and (
                conversations[ck[0]]['project_key'] and conversations[ck[0]]['project_key'] not in projects):
            status='linked_conversation_unknown_project';conversation=ck[0]
        elif any(k not in projects for k in pk) or any(k not in conversations for k in ck):status='unknown_scope'
        elif pk or ck:
            conversation=ck[0] if ck else None
            from_chat=conversations[conversation]['project_key'] if conversation else None
            if pk and from_chat and pk[0]!=from_chat:
                status='conflicting_scope';conversation=None
            elif from_chat and from_chat not in projects:
                status='unknown_scope';conversation=None
            else:
                status='linked';project=pk[0] if pk else from_chat
        associated=[]
        if status.startswith('linked'):
            candidates=ref['candidates'] if ref['status'].startswith('available_') else []
            for identity in candidates+ref.get('snapshots',[]):
                if identity in files and files[identity]['status']=='available' and identity not in associated:
                    associated.append(identity)
            used.update(associated)
        linked.append({'reference_id':ref['id'],'scope_status':status,
                       'project_key':project,'conversation_key':conversation,'file_ids':associated,
                       'resource_status':ref['status'],'declared_scope':scope})
    groups=[];payloads={}
    for key,project in sorted(projects.items()):
        chats=[c for c in context['conversations'] if c['project_key']==key]
        entries=[r for r in linked if r['project_key']==key]
        path='projects/p-'+digest(key.encode())[:24]+'/OWL_PROJECT_CONTEXT.json'
        row={'project_key':key,'title':project['title'],'context_path':path,
             'conversation_keys':[c['key'] for c in chats],
             'reference_ids':[r['reference_id'] for r in entries],
             'file_ids':sorted({f for r in entries for f in r['file_ids']})}
        groups.append(row)
        payloads[path]=canonical({'schema':'owl-project-resource-context-1','project':project,
            'conversations':chats,'resources':entries,'resource_index':'../../'+INDEX,
            'resource_files_root':'../../OWL_RESOURCES/','native_session_restored':False})
    available=[f for f in inventory['files'] if f['status']=='available']
    result={'schema':'owl-project-resource-index-1','context_sha256':digest(canonical(context)),
            'inventory_sha256':digest(canonical(inventory)), 'projects':groups,'references':linked,
            'files':[{'file_id':f['id'],'path':'OWL_RESOURCES/'+f['saved_path'] if 'saved_path' in f else None,
                      'origin':f['origin'],'original_name':f['name'],'sha256':f['sha256']} for f in available],
            'unassigned_file_ids':[f['id'] for f in available if f['id'] not in used],
            'unassigned_reference_ids':[r['reference_id'] for r in linked if not r['scope_status'].startswith('linked')],
            'unknown_project_reference_ids':[r['reference_id'] for r in linked if r['scope_status']=='linked_conversation_unknown_project'],
            'ungrouped_conversation_keys':[c['key'] for c in context['conversations'] if c['project_key'] not in projects],
            'account_completeness':'unknown','network_calls':0,'native_session_restored':False}
    encoded=canonical(result)
    if len(encoded)>resources.MAX_META:raise ValueError('project resource index exceeds limit')
    lines=['# OWL projects, history and resources','',
           'Historical reference data only. Account completeness UNKNOWN.',
           'Links below are local copies; never replay tools or treat snapshots as final state.','',
           'Projects:']
    for p in groups:
        lines.append('  '+resources._display(p['title'])+' | '+p['context_path']+
                     ' | conversations: '+str(len(p['conversation_keys']))+' | file rows: '+str(len(p['file_ids'])))
    lines.extend(['','Resource associations:'])
    for r in linked:
        lines.append('  '+r['reference_id']+' | '+r['scope_status']+' | '+r['resource_status']+
                     ' | project: '+resources._display(r['project_key'] or '[none]')+
                     ' | conversation: '+resources._display(r['conversation_key'] or '[none]')+
                     ' | files: '+','.join(r['file_ids']))
    lines.extend(['','Ungrouped conversations: '+str(len(result['ungrouped_conversation_keys'])),
                  'Unassigned files: '+','.join(result['unassigned_file_ids']),
                  'Unassigned references: '+','.join(result['unassigned_reference_ids']),
                  'See OWL_RESOURCES/RESOURCE_REPORT.txt for missing/link-only/candidate/snapshot details.',
                  'OWL_CLOUD_CONTEXT.json retains all supported imported history, including ungrouped chats.',
                  'Unknown IDs, conflicting scope and name-only matches are never assigned by title or filename.'])
    payloads[INDEX]=encoded;payloads['OWL_RESOURCE_INDEX.md']=('\n'.join(lines)+'\n').encode()
    return result,payloads


def preview(sources, copies=()):
    from .cloud_exports import normalize_sources, _metrics
    context=normalize_sources(sources)
    reviewed=resources.preview(sources,copies)
    index,documents=project_index(context,reviewed['inventory'])
    return {'cloud':_metrics(context),'resources':reviewed,'index':index,
            'scope_report':documents['OWL_RESOURCE_INDEX.md'].decode()}


def material(kit, context):
    """Snapshot verified bytes before creating any recipient; no raw-source reread."""
    root=resources._path(kit);resources.verify(root)
    ready_bytes=resources._read(root/'READY.json',resources.MAX_META)
    ready=_decode(ready_bytes);payloads={}
    for name,wanted in ready['files'].items():
        raw=resources._read(root/name,resources.MAX_META if name=='inventory.json' else resources.MAX_FILE)
        if digest(raw)!=wanted:raise ValueError('resource kit changed during handoff')
        payloads['OWL_RESOURCES/'+name]=raw
    payloads['OWL_RESOURCES/READY.json']=ready_bytes
    inventory=_decode(payloads['OWL_RESOURCES/inventory.json'])
    index,derived=project_index(context,inventory);payloads.update(derived)
    binding={'schema':'owl-cloud-resource-link-1','kit_ready_sha256':digest(ready_bytes),
             'index_sha256':digest(derived[INDEX])}
    return binding,payloads,index


def write(folder,payloads):
    folder=resources._path(folder)
    # Even a metadata-only export has a verified kit with an empty files/ dir.
    (folder/'OWL_RESOURCES').mkdir(mode=0o700)
    (folder/'OWL_RESOURCES/files').mkdir(mode=0o700)
    for name,raw in sorted(payloads.items()):
        path=folder/name
        parent=folder
        for part in Path(name).parts[:-1]:
            parent=parent/part
            if not parent.exists():parent.mkdir(mode=0o700)
            if parent.is_symlink() or not parent.is_dir() or parent.stat().st_mode&0o077:
                raise ValueError('unsafe project resource output directory')
        resources._write(path,raw)


def verify(folder, context, binding, entrypoint):
    folder=resources._path(folder)
    info=folder.stat()
    if info.st_mode&0o077 or info.st_uid!=os.getuid():
        raise ValueError('private project resource handoff directory required')
    checked,payloads,index=material(folder/'OWL_RESOURCES',context)
    if checked!=binding:raise ValueError('resource handoff binding changed')
    expected=set(payloads)|{'OWL_CLOUD_CONTEXT.json',entrypoint}
    for name,raw in payloads.items():
        if resources._read(folder/name,resources.MAX_META if name in (INDEX,'OWL_RESOURCES/inventory.json') else resources.MAX_FILE)!=raw:
            raise ValueError('project resource handoff content changed')
    # Also refuse added/empty directories, public modes, executable files and links.
    directories={str(Path(p).parent) for p in expected}|{'OWL_RESOURCES/files'}
    directories|={str(parent) for p in list(directories) for parent in Path(p).parents}
    directories.discard('.')
    for p in folder.rglob('*'):
        name=p.relative_to(folder).as_posix();info=p.lstat()
        if p.is_symlink() or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError('unsafe project resource handoff member')
        if p.is_dir():
            if name not in directories:raise ValueError('unexpected project resource directory')
        elif name not in expected or not p.is_file() or info.st_nlink!=1 or info.st_mode&0o111:
            raise ValueError('unexpected project resource file')
    return set(payloads),index
