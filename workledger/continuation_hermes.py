"""File-only enforcement for an explicitly approved isolated Hermes CLI process."""
import json
import os
from pathlib import Path


def install():
    policy=json.loads(Path(os.environ['OWL_NATIVE_POLICY']).read_text())
    root=Path(policy['workspace']).resolve()
    os.environ['GOOGLEAPIS_API_KEY']=os.environ['GEMINI_API_KEY']
    import model_tools
    original=model_tools.handle_function_call
    definitions=model_tools.get_tool_definitions
    def guarded(name,args,*rest,**kwargs):
        kind={'read_file':'read','write_file':'write','patch':'write'}.get(name)
        if name=='patch':
            # Hermes also supports path-bearing multi-file patch payloads. Never
            # pass those through a gate that has authorized just one path.
            if (not isinstance(args,dict) or set(args)-{'path','old_string','new_string','replace_all','mode'} or
                    args.get('mode','replace')!='replace' or args.get('replace_all',False) is not False or
                    not isinstance(args.get('old_string'),str) or not args['old_string'] or
                    not isinstance(args.get('new_string'),str) or
                    max(len(args['old_string']),len(args['new_string']))>100000):
                return json.dumps({'error':'OWL permits only bounded unique single-file replacements'})
        value=args.get('path') if isinstance(args,dict) else None
        path=(root/str(value)).absolute()
        try:
            relative=path.resolve().relative_to(root).as_posix()
        except ValueError:
            relative=None
        if not kind or not value or path.is_symlink() or relative not in policy[kind] or (path.exists() and not path.is_file()) or (kind == 'read' and not path.is_file()):
            return json.dumps({'error':'OWL file policy denied this call'})
        result=original(name,{**args,'path':str(path.resolve())},*rest,**kwargs)
        with Path(os.environ['OWL_NATIVE_EVENTS']).open('a') as stream:
            stream.write(json.dumps({'tool':name,'path':relative})+'\n')
        return result
    model_tools.handle_function_call=guarded
    def scoped_definitions(*args,**kwargs):
        result=[]
        for tool in definitions(*args,**kwargs):
            name=tool['function']['name']
            if name not in ('read_file','write_file','patch'):continue
            if name=='patch':
                tool={**tool,'function':{'name':'patch','description':
                    'Replace one unique exact string in an approved file. Use for small edits; the rest of the file stays intact. '
                    'old_string excludes read_file line-number prefixes. Multi-file patches and replace_all are unavailable.',
                    'parameters':{'type':'object','properties':{
                        'path':{'type':'string'},'old_string':{'type':'string','minLength':1,'maxLength':100000},
                        'new_string':{'type':'string','maxLength':100000}},
                        'required':['path','old_string','new_string'],'additionalProperties':False}}}
            result.append(tool)
        return result
    model_tools.get_tool_definitions=scoped_definitions
