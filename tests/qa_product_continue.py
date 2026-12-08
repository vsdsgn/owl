"""Public owl continue start acceptance; --live opts into native provider usage."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import runpy
import secrets
import tempfile
from unittest.mock import patch
from workledger.public_cli import main as owl
from workledger.unified_transfer import export_transfer


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--agent',choices=('gemini','opencode','hermes'),required=True)
    cli.add_argument('--live',action='store_true')
    cli.add_argument('--new-file', action='store_true', help='Create src/tickets.py via explicit path approval')
    args=cli.parse_args()
    root=Path(tempfile.mkdtemp(prefix='owl-product-continue-')).resolve()
    root.chmod(0o700)
    source=root/'project';source.mkdir()
    (source/'README.md').write_text('Synthetic ticket formatter\n')
    (source/'tickets.py').write_text('def ticket(n):\n    raise NotImplementedError\n')
    stores={a:root/a for a in ('claude','codex')}
    for p in stores.values():p.mkdir()
    prefix='OWL-'+secrets.token_hex(4).upper()
    rows=[{'type':'session_meta','payload':{'cwd':str(source)}},
          {'type':'response_item','payload':{'type':'message','role':'user','content':[
              {'type':'input_text','text':f'Agreed ticket format: prefix {prefix}, colon, n+37 with five zero-padded digits.'}]}}]
    (stores['codex']/'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows)+'\n')
    archive=root/'source.owltransfer'
    with patch('workledger.native_session_auto._stores',return_value=stores):
        export_transfer(source,archive,'Implement ticket',acknowledge_private_history=True)
    task_file = 'src/tickets.py' if args.new_file else 'tickets.py'
    command=['continue','start',str(archive),'--to',args.agent,'--destination',str(root/'run'),
             '--goal',f'Implement ticket(n) in {task_file} using the previously agreed format. Change only {task_file}.',
             '--acknowledge-private-history']
    if args.live:
        command+=['--approve-model-call','--approve-workspace-write']
        if args.new_file:command+=['--create-file',task_file]
    output=io.StringIO()
    with contextlib.redirect_stdout(output):code=owl(command)
    result=json.loads(output.getvalue()) if output.getvalue().strip() else {}
    summary={'agent':args.agent,'public_cli_exit':code,'native_session_resumed':False,'live':args.live,'new_file':args.new_file,
             'evidence_directory':str(root),'result':result}
    if args.live:
        assert code==0 and result.get('run',{}).get('status')=='NATIVE_AGENT_RESPONDED',summary
        workspace=root/'run/workspace'
        fn=runpy.run_path(str(workspace/task_file))['ticket']
        assert [fn(n) for n in (0,2,17)]==[f'{prefix}:{n+37:05d}' for n in (0,2,17)]
        assert result['run']['changed_files']==(0 if args.new_file else 1) and result['run']['added_files']==(1 if args.new_file else 0)
        summary['independent_cases_passed']=3
    assert (source/'tickets.py').read_text()=='def ticket(n):\n    raise NotImplementedError\n'
    summary['source_preserved']=True
    (root/'result.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary))


if __name__=='__main__':main()
