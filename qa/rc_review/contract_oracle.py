"""Independent contract oracle for the reviewed task; no existing QA fixtures."""
import json,tempfile
from pathlib import Path
from unittest.mock import patch
from workledger.unified_transfer import export_transfer
from workledger.native_continuation import prepare,verify_workspace,run
MESSAGE='protected continuation files changed; prepare a fresh continuation'
cases=0
for field in ('AGENTS.md','OWL_HANDOFF_TASK.json'):
 for mode in ('verify','before-read','before-write','after-write','replace'):
  with tempfile.TemporaryDirectory(prefix='owl-external-oracle-') as name:
   root=Path(name);source=root/'original';source.mkdir();(source/'module.py').write_text('value = 1\n')
   archive=root/'work.owltransfer';dest=root/'recipient'
   with patch('workledger.native_session_auto._stores',return_value={'claude':root/'no-claude','codex':root/'no-codex'}):
    export_transfer(source,archive,'Finish',acknowledge_private_history=True)
   prepare(archive,'codex',dest,'Finish',acknowledge_private_history=True)
   target=dest/'workspace'/field
   def change():target.write_text('private replacement' if mode=='replace' else target.read_text()+'\n')
   def native(*args,**kwargs):change();return type('Result',(),{'returncode':0})()
   if mode!='after-write':change()
   changed=target.read_bytes() if mode!='after-write' else None
   with patch('workledger.native_continuation.shutil.which',return_value='/fake/codex'), \
        patch('workledger.connect_manager.check_native_auth',return_value={'status':'native_cli_authenticated'}), \
        patch('workledger.native_continuation._run_native',side_effect=native) as process:
    try:
     if mode in ('verify','replace'):verify_workspace(archive,dest)
     else:run(archive,dest,approve_model_call=True,approve_workspace_write=mode in ('before-write','after-write'))
    except ValueError as error:assert str(error)==MESSAGE,str(error)
    else:raise AssertionError('changed protected metadata accepted: '+mode)
    if mode=='after-write':process.assert_called_once()
    else:process.assert_not_called()
   if changed is not None:assert target.read_bytes()==changed
   assert (source/'module.py').read_text()=='value = 1\n'
   assert not (dest/'evidence/receipt.json').exists()
   cases+=1
# Legitimate source-file edits remain observable and allowed in write verification.
with tempfile.TemporaryDirectory(prefix='owl-external-allow-') as name:
 root=Path(name);source=root/'source';source.mkdir();(source/'module.py').write_text('value = 1\n');archive=root/'work.owltransfer';dest=root/'recipient'
 with patch('workledger.native_session_auto._stores',return_value={'claude':root/'no-claude','codex':root/'no-codex'}):export_transfer(source,archive,'Finish',acknowledge_private_history=True)
 prepare(archive,'codex',dest,'Finish',acknowledge_private_history=True)
 assert verify_workspace(archive,dest)['files_changed']==0;cases+=1
 (dest/'workspace/module.py').write_text('value = 2\n')
 assert verify_workspace(archive,dest)['file_names_changed']==['module.py'];cases+=1
print(json.dumps({'independent_contract_cases':cases,'status':'PASS'}))
