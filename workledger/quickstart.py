"""OWL text UI: no server/Paperclip, short guided bulk migration.

Deliberately does not ask for OAuth tokens, automate unsupported cloud account
imports, select individual messages, or claim local folders are native chats.
"""
import argparse
import getpass
import json
import os
import secrets
import shutil
import stat
import sys
from pathlib import Path

from .connect_manager import (
    CLOUD, LOCAL, GUIDES, add_export, available_sources, config_dir,
    print_status,
)
from .cloud_exports import collect, preview as cloud_preview, prepare_local, verify_prepared
from .library_migration import inventory, inventory_selected, migrate as migrate_library, verify_library

SCHEMA = "owl-quickstart-1"
TARGETS = ("claude", "codex", "gemini", "opencode", "hermes")


def _choose(options, prompt, read, out, *, multiple=False, default_all=False,
            default_items=None, shortcuts=None, show_options=True):
    if show_options:
        for number, value in enumerate(options, 1):
            print(f"  {number}. {value}", file=out)
    for key, value in (shortcuts or {}).items():
        print(f'  {key}. {value}', file=out)
    for _ in range(3):
        answer = read(prompt).strip().lower()
        if answer in ("q", "quit", "back"):
            raise ValueError("cancelled by user")
        if multiple and not answer and default_items is not None:
            return list(default_items)
        if multiple and not answer and default_all:
            return list(options)
        if multiple and answer == "all":
            return list(options)
        pieces = [item.strip() for item in answer.split(",")]
        try:
            selected = []
            for x in pieces:
                if shortcuts and x in shortcuts:
                    selected.append(shortcuts[x])
                elif x and 1 <= int(x) <= len(options):
                    selected.append(options[int(x)-1])
                else:
                    selected = []; break
        except (ValueError, IndexError):
            selected = []
        if selected and (multiple or len(selected) == 1) and len(selected) == len(set(selected)):
            return selected if multiple else selected[0]
        print("Selection rejected; enter only listed numbers.", file=out)
        if shortcuts:
            print('Or use a listed shortcut.', file=out)
    raise ValueError("invalid selection")


def _confirm(read, prompt, out):
    answer = read(prompt + " Type YES: ").strip()
    if answer != "YES":
        raise ValueError("cancelled: no explicit confirmation")
    return True


def _password(secret_read, out):
    first = secret_read("New local OWL backup passphrase (min 16 characters): ")
    if not isinstance(first, str) or len(first) < 16:
        raise ValueError("passphrase must be at least 16 characters")
    second = secret_read("Repeat local backup passphrase: ")
    if first != second:
        raise ValueError("passphrase confirmation does not match")
    return first


def _target_choices(out):
    from .auto_cli import detect
    detected = detect()["runtimes"]
    choices = list(TARGETS)
    for index, target in enumerate(choices, 1):
        installed = detected[target]["cli_installed"]
        print(f"  {index}. {target} ({'installed' if installed else 'creates local files only'})",
              file=out)
    return choices


def _select_targets(read, out, *, single=False):
    options = list(TARGETS)
    # Show actual runtime availability; allow a missing recipient because
    # preparing a folder is valid, but do not claim that agent is installed.
    print("Local agent destinations (NOT consumer cloud accounts):", file=out)
    _target_choices(out)
    for _ in range(3):
        prompt = "Recipient number: " if single else "Recipient numbers (1,2) or 'all' (all 5 local agents): "
        raw = read(prompt).strip().lower()
        if raw in ("all", "*") and not single:
            return list(options)
        if raw in ("q", "quit"):
            raise ValueError("cancelled by user")
        try:
            ids = [int(x.strip()) for x in raw.split(",")]
            if (ids and (not single or len(ids) == 1) and len(ids) == len(set(ids))
                    and all(1 <= x <= len(options) for x in ids)):
                return [options[i - 1] for i in ids]
        except ValueError:
            pass
        print("Enter one destination number." if single else
              "Enter one or more unique destination numbers.", file=out)
    raise ValueError("invalid destinations")


def _output_parent(out, root=None, *, kind='migration'):
    parent = config_dir(root, create=True) / "transfers"
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent.chmod(0o700)
    destination = parent / ("run-" + secrets.token_hex(6))
    if destination.exists():
        raise FileExistsError("random migration destination already exists")
    print("New " + kind + " output: " + str(destination), file=out)
    return destination


def run_cloud_migration(read=input, secret_read=getpass.getpass, out=sys.stdout,
                        *, base=None):
    sources = available_sources(base)
    if not sources:
        print("No official cloud exports registered. Run 'owl connect'.", file=out)
        return {"status": "NEEDS_CLOUD_EXPORTS", "network_calls": 0}
    labels = [f"{provider}-web (official local export)" for provider, _ in sources]
    print("\nSelect cloud export sources; all conversations from each are included:", file=out)
    chosen = _choose(labels, "Source numbers (Enter=all): ", read, out,
                     multiple=True, default_all=True)
    selected = [sources[labels.index(label)] for label in chosen]
    targets = _select_targets(read, out)
    check = cloud_preview(selected)
    print("\nBulk migration preview (no message text):", file=out)
    print(f"  Sources: {check['sources']} | Projects: {check['projects']} | "
          f"Conversations: {check['conversations']} | Messages: {check['messages']}",
          file=out)
    print(f"  Unconfirmed task candidates: {check['task_candidates_requires_review']} "
          "(NOT created as native tasks)", file=out)
    losses = {k: v for k, v in check["losses"].items() if v}
    if losses:
        print("  Unsupported/omitted data counts: " + json.dumps(losses, sort_keys=True),
              file=out)
    print("  Target: " + ", ".join(targets), file=out)
    print("  Result: local context folders only; cloud accounts unchanged.", file=out)
    _confirm(read, "Read/export all selected private history to these local targets?", out)
    password = _password(secret_read, out)
    destination = _output_parent(out, base)
    destination.mkdir(mode=0o700)
    finished = False
    try:
        encrypted = destination / "all.owlcloudsealed"
        collect(selected, encrypted, password, acknowledge_private_history=True)
        output = destination / "recipients"
        applied = prepare_local(
            encrypted, targets, output, password,
            acknowledge_multi_recipient_disclosure=True,
        )
        checked = verify_prepared(encrypted, output, password)
        finished = True
        print(f"\nVerified {checked['local_workspaces']} recipient context folders.", file=out)
        print("Open a recipient folder in its installed local agent, e.g.:", file=out)
        print("  cd " + str(output / checked["targets"][0]), file=out)
        print("  " + checked["targets"][0] + "  # requires installed CLI and its own sign-in", file=out)
        print("Context files are reference data, not a resumed original session.", file=out)
        return {"schema": SCHEMA,
                "status": "BULK_CLOUD_EXPORT_TO_LOCAL_TARGETS_VERIFIED",
                "destination": str(destination),
                "sources": len(selected),
                "conversations": check["conversations"],
                "task_candidates_unconfirmed": check["task_candidates_requires_review"],
                "targets": checked["targets"],
                "cloud_account_writes": 0,
                "native_task_objects_created": 0, "paperclip_required": False}
    finally:
        if not finished and destination.exists():
            shutil.rmtree(destination)


def run_local_migration(read=input, secret_read=getpass.getpass, out=sys.stdout,
                        *, base=None):
    root = Path(read("Parent folder containing projects: ").strip()).expanduser()
    listing = inventory(root)
    if not listing["project_count"]:
        print("No recognizable project folders in this directory.", file=out)
        return {"status": "NO_PROJECTS", "network_calls": 0}
    print(f"Found {listing['project_count']} projects; all recognized projects will transfer.",
          file=out)
    for row in listing["projects"]:
        print(f"  {row['name']}: {row['source_file_count']} supported files, "
              f"{row['task_documents_detected']} task docs", file=out)
    targets = _select_targets(read, out)
    print("No native agent sessions, cloud projects or active tasks will be resumed.",
          file=out)
    _confirm(read, "Transfer ALL identified projects to " + ", ".join(targets) + "?", out)
    password = _password(secret_read, out)
    destination = _output_parent(out, base)
    result = migrate_library(
        root, destination, targets, "Continue imported local projects safely",
        password, approve_destinations=True,
        acknowledge_private_history=True,
        acknowledge_multi_recipient_disclosure=True,
    )
    verified = verify_library(destination, password)
    print(f"\nVerified {verified['recipient_workspaces']} local project folders.", file=out)
    print("Open a recipient's project subfolder using its native CLI.", file=out)
    print("Original native session IDs and running automation state are not resumed.", file=out)
    return {"schema": SCHEMA, "status": "BULK_LOCAL_PROJECTS_VERIFIED",
            "destination": str(destination),
            "projects": result["project_count"],
            "targets": verified["targets"],
            "recipient_workspaces": verified["recipient_workspaces"],
            "cloud_account_writes": 0, "paperclip_required": False}


def _new_file_choices(target, write, read):
    if not write or target not in ('gemini', 'opencode', 'hermes'):
        return []
    value = read('New file paths to allow (comma-separated; Enter=none): ').strip()
    return [part.strip() for part in value.split(',')] if value else []


def continue_prompt(read=input, out=sys.stdout, *, base=None):
    """Minimal no-JSON/flags native continuation flow for local agent users."""
    from .unified_transfer import verify_transfer
    from .native_continuation import prepare, run, from_project
    from .auto_cli import plan_project
    from .native_session_auto import discover
    path = Path(read("Project folder OR OWL .owltransfer archive: ").strip()).expanduser()
    is_project = path.is_dir() and not path.is_symlink()
    if is_project:
        plan = plan_project(path)
        sessions = discover(path)
        print(f"Found {plan['selected_source_files']} supported files and "
              f"{sessions['total']} scoped native sessions.", file=out)
        print("Any omitted files or unsupported sessions will NOT transfer.", file=out)
    else:
        status = verify_transfer(path)
        print(f"Verified archive: {status['project_files']} files, "
              f"{status['redacted_sessions']} historical sessions.", file=out)
    target = _choose(["codex", "claude", "gemini", "opencode", "hermes"],
                     "Continue in which native agent? ", read, out)
    if target == "hermes":
        print("Hermes uses personal Gemini API-key auth in an isolated profile.", file=out)
    goal = read("What should the new agent do? ").strip()
    if not goal or len(goal) > 1000:
        raise ValueError("continuation goal must be 1-1000 characters")
    _confirm(read, "Disclose the project and available visible history to " + target + "?", out)
    output = _output_parent(out, base)
    if is_project:
        global_consent = read(
            "Also prepare inert user-global skills and sanitized MCP names? Type YES: "
        ).strip() == "YES"
        result = from_project(
            path, target, output, goal,
            acknowledge_private_history=True,
            include_global_definitions=global_consent,
            acknowledge_global_config=global_consent,
        )
        archive = output / "source.owltransfer"
        prepared_dir = output / "continuation"
        print("Plaintext project archive retained in private OWL output.", file=out)
    else:
        result = prepare(path, target, output, goal,
                         acknowledge_private_history=True)
        archive = path
        prepared_dir = output
    print("Verified fresh workspace prepared: " + str(prepared_dir / "workspace"), file=out)
    print("Static skills/workflows can be copied, but are not activated.", file=out)
    if is_project and global_consent:
        print("Global definitions are in a separate, inert review folder; "
              "none were installed or activated.", file=out)
    print("No native session ID, credentials, installed skills or automations transferred.", file=out)
    from .transfer_losses import lines as loss_summary_lines
    print('\n'.join(loss_summary_lines(result['loss_summary'])), file=out)
    answer = read("Run native " + target + " model now? (YES/no): ").strip()
    if answer != "YES":
        return result
    answer = read("Allow LOCAL changes in this fresh workspace? (YES/no): ").strip()
    if answer == "YES":
        _confirm(read, "Approve file edits only inside NEW workspace?", out)
    new_files = _new_file_choices(target, answer == 'YES', read)
    outcome = run(archive, prepared_dir, approve_model_call=True,
                  approve_workspace_write=(answer == "YES"), create_files=new_files)
    print("Native agent result: " + outcome["status"], file=out)
    _continuation_guidance(outcome, prepared_dir, out, archive=archive)
    return outcome


def _continuation_guidance(result, prepared_dir, out, *, archive=None):
    import shlex
    if result['status'] == 'NATIVE_AGENT_RESPONDED':
        print("The agent responded. Run your project's own checks in the fresh workspace before treating the task as complete.", file=out)
    if result['status'] in ('NEEDS_NATIVE_CLI_LOGIN', 'NATIVE_CLI_MISSING', 'NATIVE_CLIENT_SETUP_REQUIRED'):
        print('No model call started. The verified transfer is retained.', file=out)
        if result['status'] == 'NEEDS_NATIVE_CLI_LOGIN':
            command = 'claude auth login' if result['target'] == 'claude' else 'codex login'
            print('Complete personal native sign-in: ' + command, file=out)
        elif result['status'] == 'NATIVE_CLI_MISSING':
            print('Install the native ' + result['target'] + ' CLI first.', file=out)
        elif result.get('setup_failure') == 'native_process_not_started':
            print(result['reason'], file=out)
            print('Saved launch diagnostics: ' + result['setup_evidence'], file=out)
        if archive is None or Path(archive).absolute() == (prepared_dir.parent / 'source.owltransfer').absolute():
            print('After setup, choose 7. Run prepared task in owl and enter: ' + str(prepared_dir), file=out)
            print('CLI inspection: owl continue pending ' + shlex.quote(str(prepared_dir)), file=out)
        else:
            print('After setup, start read-only with fresh approval: owl continue run ' +
                  shlex.quote(str(archive)) + ' --destination ' + shlex.quote(str(prepared_dir)) +
                  ' --approve-model-call', file=out)
        print('Model calls and edits require fresh approval; no repeat migration or backup password is needed.', file=out)
    elif (prepared_dir / 'evidence').is_dir():
        print('Private evidence: ' + str(prepared_dir / 'evidence'), file=out)


def _pending_selection(read, out, base):
    from .native_continuation import inspect_pending
    print('Enter a folder, or press Enter to choose a saved OWL task.', file=out)
    path = read('Prepared continuation or migration folder: ').strip()
    if not path:
        from .saved_tasks import list_prepared, print_catalog
        catalog = list_prepared(base)
        print_catalog(catalog, out)
        if not catalog['tasks']:
            raise ValueError('no reusable saved task found; enter its exact folder or restore a backup')
        names = [task['name'] for task in catalog['tasks']]
        chosen = _choose(names, 'Saved task number (q=back): ', read, out, show_options=False)
        path = catalog['tasks'][names.index(chosen)]['directory']
    # Reverify after selection; no cached status can authorize a changed task.
    info = inspect_pending(path)
    return info


def pending_prompt(read=input, out=sys.stdout, *, base=None):
    from .native_continuation import run
    info = _pending_selection(read, out, base)
    destination = Path(info['destination'])
    print('Verified pending task for ' + info['target'] + ': ' + str(destination / 'workspace'), file=out)
    print('This starts a fresh agent call with transferred history, not a native session resume.', file=out)
    from .transfer_losses import lines as loss_summary_lines
    print('\n'.join(loss_summary_lines(info['loss_summary'])), file=out)
    if read('Run native ' + info['target'] + ' model now? (YES/no): ').strip() != 'YES':
        return info
    write = read('Allow LOCAL changes in this fresh workspace? (YES/no): ').strip() == 'YES'
    if write:
        _confirm(read, 'Approve file edits only inside NEW workspace?', out)
    new_files = _new_file_choices(info['target'], write, read)
    result = run(info['source_archive'], destination, approve_model_call=True,
                 approve_workspace_write=write, create_files=new_files)
    print('Continuation: ' + result['status'], file=out)
    _continuation_guidance(result, destination, out)
    return result


def openrouter_prompt(read=input, out=sys.stdout, *, base=None):
    from . import openrouter_continuation as provider
    info = _pending_selection(read,out,base)
    print('OpenRouter API: one Python function + a new test module, NOT a native session.',file=out)
    print('No shell or test execution. All transferred history stays local except the selected message.',file=out)
    output=Path(info['destination'])/'openrouter-proposal'
    if output.exists():
        result=provider.status(output)
        if result['workspace']!=str(Path(info['destination'])/'workspace'):
            raise ValueError('proposal belongs to another task')
        print('Retained proposal: '+result['status'],file=out)
    else:
        rows=provider.sessions(info['destination'])
        choices=[r['session']+' ('+str(r['messages'])+' messages)' for r in rows if r['user_messages']]
        if not choices:raise ValueError('no supported historical user message')
        chosen=_choose(choices,'Source context session: ',read,out)
        session=chosen.split(' ',1)[0]
        message=read('Original user message number (Enter=last user in this session): ').strip()
        file=read('Python source file (relative to prepared workspace): ').strip()
        function=read('Top-level function to change: ').strip()
        test_file=read('New tests/test_*.py module: ').strip()
        goal=read('What should the function do? ').strip()
        result=provider.prepare(info['destination'],output,file=file,function=function,test_file=test_file,
                                goal=goal,session=session,message=int(message) if message else None)
    from .transfer_losses import lines as loss_summary_lines
    print('\n'.join(loss_summary_lines(info['loss_summary'])),file=out)
    print(f"API sends 1 of {result['total_messages']} original visible messages from {result['total_sessions']} sessions, plus the selected function; other history remains local.",file=out)
    print('Proposal: '+str(output)+'. Up to $5 total / 3 POSTs per persistent budget; no automatic retry.',file=out)
    if result['status']=='OPENROUTER_ATTEMPTED_NO_REPLAY':
        raise ValueError('proposal already attempted without a reusable reply; inspect evidence, no automatic retry')
    if result['status']=='OPENROUTER_PREPARED_NO_CALL':
        if read('Send selected private context to OpenRouter for one paid proposal? (YES/no): ').strip()!='YES':return result
        key_file=read('Owner-only key FILE path (never paste the key): ').strip()
        budget_directory=read('Persistent budget directory (reuse the same directory): ').strip()
        result=provider.run(output,key_file=key_file,budget_directory=budget_directory,
                            approve_model_call=True,acknowledge_history_disclosure=True)
        print('Provider result: '+result['status'],file=out)
    checked=provider.review(output)
    print('Untrusted generated code. Review every change; tests have NOT run.',file=out)
    print(checked['diff'],file=out)
    if read('Apply this reviewed patch ONLY in the prepared copy? (YES/no): ').strip()!='YES':return result
    result=provider.apply(output,approve_reviewed_patch=True,review_sha256=checked['review_sha256'])
    print('Applied in '+result['workspace']+'. Run independent tests before continuing.',file=out)
    return result


def restore_prompt(read=input, secret_read=getpass.getpass, out=sys.stdout, *, base=None):
    """Recover one sealed project backup as a saved task, without inference."""
    from .secure_backup import inspect_encrypted, _cryptography
    from .native_continuation import from_backup, _goal
    archive = Path(read('Encrypted OWL backup (.owlsealed): ').strip()).expanduser()
    _cryptography()
    inspect_encrypted(archive)
    print('Backup header checked; the passphrase is required to authenticate its contents.', file=out)
    target = _choose(list(TARGETS), 'Prepare saved task for: ', read, out)
    goal = _goal(read('What should the recovered agent do? '))
    print('Recovery creates private plaintext project/history copies in a fresh folder.', file=out)
    print('Original omissions remain; native sessions, credentials and running tools are not restored.', file=out)
    _confirm(read, 'Restore the available project and visible history for ' + target + '?', out)
    passphrase = secret_read('OWL backup passphrase (hidden): ')
    output = _output_parent(out, base, kind='recovery')
    result = from_backup(archive, target, output, goal, passphrase,
                         acknowledge_private_history=True)
    print('Verified recovered task workspace: ' + str(Path(result['destination'])/'workspace'), file=out)
    print(f"Recovered {result['project_files']} supported files and {result['history_sessions']} history sessions "
          f"({result['visible_messages']} visible messages).", file=out)
    from .transfer_losses import lines as loss_summary_lines
    print('\n'.join(loss_summary_lines(result['loss_summary'])), file=out)
    print('Private recovery and loss report: ' + result['report'], file=out)
    print('No model call started. The encrypted backup is unchanged.', file=out)
    print('To continue later, choose 7. Run prepared task and enter: ' + str(output), file=out)
    return result


def connect_prompt(read=input, out=sys.stdout, *, base=None):
    print("\nChoose cloud service to register its OFFICIAL export:", file=out)
    provider = _choose(list(CLOUD), "Service number: ", read, out)
    print(GUIDES[provider], file=out)
    path = read("Full path to downloaded ZIP/JSON export: ").strip()
    result = add_export(provider, Path(path).expanduser(), base)
    print(provider + " export registered. No OAuth session or secrets stored.", file=out)
    return result


# ------------------------------------------------------------
# Single UX over existing export, encryption and verified fanout.
# No new persistence format or native-cloud adapter.
# ------------------------------------------------------------
def unified_routes():
    """Tell users what OWL actually does, not what a login might imply."""
    return {
        "status": "OWL_MIGRATION_ROUTE_CAPABILITIES",
        "source_kinds": {
            "registered_cloud_exports": {
                "sources": list(CLOUD),
                "mode": "official_user_supplied_file",
                "automatic_web_history_oauth": False,
            },
            "local_project_library": {
                "sources": list(LOCAL),
                "mode": "explicit_project_parent_directory",
                "native_agent_sessions_resumed": False,
            },
        },
        "recipients": {
            name: {"mode": "verified_local_context_files",
                   "native_session_resumed": False,
                   "requires_native_cli_installed_to_open": True}
            for name in TARGETS
        },
        "not_native_destinations": {
            name: {"mode": "manual_reference_only",
                   "native_account_import_implemented": False}
            for name in CLOUD
        },
        "supports_cloud_and_local_sources_in_one_batch": True,
        "native_cloud_accounts_modified": False,
        "native_task_objects_created": 0,
        "paperclip_required": False,
    }


def _loss_lines(local_summary, cloud_check, *, claude_export=False):
    lines = ['What will not transfer:']
    if cloud_check is not None:
        losses = {k: v for k, v in cloud_check['losses'].items() if v}
        for kind, count in sorted(losses.items()):
            lines.append('  Cloud export: ' + kind.replace('_', ' ') + ': ' + str(count))
        if claude_export:
            lines.extend([
                '  Claude export: supported chat text and project names/descriptions only.',
                '  Original attachments, artifact contents/catalogs, project knowledge and settings are not restored.',
                '  Keep the original export and separately downloaded files; missing data cannot be recovered here.',
                '  This prepares local reference folders, not chats/projects inside another Claude web account.',
            ])
    if local_summary is not None:
        for project in local_summary['projects']:
            count = sum(project['excluded'].values())
            lines.append('  ' + project['name'] + ': ' + str(count) + ' excluded entries')
            examples = project.get('exclusion_examples', [])
            for item in examples:
                lines.append('    ' + (item['path'] or '[private/generated path hidden]') +
                             ' — ' + item['kind'])
            if count > len(examples):
                lines.append('    ' + str(count - len(examples)) + ' more entries not listed')
        lines.append('  An excluded folder counts once; its contents are not scanned.')
    lines.extend([
        '  Native session IDs, provider logins, running tools and active automations are not restored.',
        '  Supported visible history is context for a fresh session; this is not a native session resume.',
        '  Review omitted resources in the original source before relying on the copy.',
    ])
    return lines


def _recipient_lines(destination, targets, local_summary, outcomes):
    lines = []
    for recipient in targets:
        if 'cloud' in outcomes:
            lines.append('  ' + recipient + ' cloud-history context: ' +
                         str(destination / 'cloud/recipients' / recipient))
            if 'resource_kit' in outcomes['cloud']:
                lines.append('    Project/history/resource index: '+str(destination/'cloud/recipients'/recipient/'OWL_RESOURCE_INDEX.md'))
                lines.append('    Saved files and losses: '+str(destination/'cloud/recipients'/recipient/'OWL_RESOURCES/RESOURCE_REPORT.txt'))
        if 'local_projects' in outcomes:
            for project in local_summary['projects']:
                lines.append('  ' + recipient + ' project ' + project['name'] + ': ' +
                             str(destination / 'projects/recipients' / project['name'] /
                                 recipient / 'project'))
    return lines


def _write_migration_report(destination, total, losses, recipients):
    path = destination / 'MIGRATION_REPORT.txt'
    lines = ['OWL migration report', '',
             f'Integrity verified for {total} recipient ' + ('context.' if total == 1 else 'contexts.'),
             'Verification checks copied data; it does not verify completion of your task.', '',
             'Source omissions previewed before transfer:', *losses, '',
             'Original sources are retained. Credentials require native sign-in.',
             'Backups are encrypted; prepared project/history copies are private plaintext.', '',
             'Recipient folders:', *recipients, '',
             'Task edits happen in a separate fresh workspace, not in these reference copies.',
             'If a task workspace is prepared, its path is recorded below.']
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    return path


def _record_task_workspace(report, workspace, *, loss_summary=None):
    fd = os.open(report, os.O_WRONLY | os.O_APPEND | getattr(os, 'O_NOFOLLOW', 0) |
                 getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_mode & 0o077:
            raise ValueError('migration report must be an ordinary private file')
        text = '\nTask workspace (agent edits appear here): ' + str(workspace) + '\n'
        if loss_summary is not None:
            from .transfer_losses import lines as loss_summary_lines
            text += '\nVerified selected-task losses:\n' + '\n'.join(loss_summary_lines(loss_summary)) + '\n'
        stream.write(text)


def run_unified_migration(read=input, secret_read=getpass.getpass, out=sys.stdout,
                          *, base=None, continue_after=False, offline_only=False):
    """Guided mixed-source fanout, one explicit consent and one passphrase.

    This function deliberately reuses existing cloud + project-library flows.
    It never translates a local folder into native consumer-SaaS objects and
    never tries a cloud-account login or tool invocation.
    """
    if offline_only:
        print('Free local transfer. No API keys, account sign-in or model calls.', file=out)
    registered = [] if offline_only else available_sources(base)
    options = [f"{provider}-web — registered export" for provider, _ in registered]
    options.append("local project directory")
    automatic = 'projects detected in local clients'
    single = 'one exact project folder'
    exported = 'local Claude account export'
    recovered_claude = 'Claude Code log from a moved or missing project folder'
    desktop_files = 'saved Claude Desktop or Cowork files'
    shortcuts = {'auto': automatic, 'project':single}
    if offline_only:
        shortcuts['export'] = exported
        shortcuts['claude-log'] = recovered_claude
        shortcuts['desktop-files'] = desktop_files
    print("\nChoose sources. All supported projects/conversations within each source are included.",
          file=out)
    chosen = _choose(options,
                     ("Source (Enter=auto, project=exact folder, export=Claude ZIP, 1=parent folder): " if offline_only else
                      "Source numbers (Enter=registered exports, or local folder), or auto: "),
                     read, out, multiple=True,
                     default_items=[automatic] if offline_only else options[:-1] if registered else options[-1:],
                     shortcuts=shortcuts)
    if desktop_files in chosen:
        if len(chosen) != 1:
            raise ValueError('choose saved Claude Desktop files separately from history sources')
        return desktop_files_prompt(read, out, base=base)
    cloud = [src for label, src in zip(options, registered)
             if label in chosen]
    # The trailing local directory option is not paired with an export.
    root = None
    project_paths = None
    source_agent = None
    claude_log = None
    resource_copies = []
    if recovered_claude in chosen:
        from .resource_inventory import _display, _path

        if len(chosen) != 1:
            raise ValueError('choose one recovered Claude Code log and project in this transfer')
        entry = read('Exact restored project folder: ').strip()
        logfile = read('Local Claude Code session JSONL file: ').strip()
        previous = read('Absolute previous project folder recorded in the log: ').strip()
        if not entry or not logfile or not previous or not Path(previous).expanduser().is_absolute():
            raise ValueError('project folder, local Claude Code JSONL and absolute previous project folder required')
        project_paths = [_path(entry)]
        log_path = _path(logfile)
        previous_path = _path(previous, exists=False)
        if not log_path.is_file() or log_path.suffix != '.jsonl' or log_path.is_relative_to(project_paths[0]):
            raise ValueError('choose a regular Claude Code JSONL file outside the restored project folder')
        claude_log = (log_path, previous_path)
        print('  Selected Claude Code log: ' + _display(log_path), file=out)
        print('  Previous project binding: ' + _display(previous_path), file=out)
    if exported in chosen:
        if len(chosen) != 1:
            raise ValueError('choose a Claude export or local project sources in the short workflow')
        entry = read('Claude export JSON/ZIP file (Enter=look in Downloads): ').strip()
        if entry:
            export_path = Path(entry).expanduser().absolute()
        else:
            from .cloud_exports import find_claude_downloads
            from .resource_inventory import _display

            candidates, manifest, truncated = find_claude_downloads(Path.home() / 'Downloads')
            if manifest:
                print('Found a member manifest. Select the downloaded ZIP or conversations.json that contains the history.', file=out)
            if truncated:
                print('Checked the most recent 30 ZIPs. Use an exact path for an older export.', file=out)
            if not candidates:
                raise ValueError('local Claude export file required; no history ZIP or conversations.json found in Downloads. Use the exact path if saved elsewhere.')
            print('Possible exports in Downloads. Select only a personal export that you intend to import.', file=out)
            labels = [f'{index}. {_display(path.name)}' for index, path in enumerate(candidates, 1)]
            # _choose already adds numbers; keep labels unique even when terminal
            # escaping makes two filenames display identically.
            for index, label in enumerate(labels, 1):
                print(f'  {label}', file=out)
            choice = _choose(labels, 'Personal export number (q=back): ', read, out, show_options=False)
            export_path = candidates[labels.index(choice)]
        cloud = [('claude', export_path)]
        extra = read('Additional downloaded resources folder/file (Enter=none): ').strip()
        if extra:
            resource_copies.append(Path(extra).expanduser().absolute())
    if single in chosen:
        if automatic in chosen or 'local project directory' in chosen:
            raise ValueError('choose one exact project, a parent folder or automatic discovery')
        entry = read('Exact project folder: ').strip()
        if not entry:
            raise ValueError('exact project folder required')
        project_paths = [Path(entry).expanduser().absolute()]
        source = '' if offline_only else read('History source (all/codex; Enter=all): ').strip().lower()
        if source not in ('','all','codex'):
            raise ValueError('unsupported history source')
        source_agent = 'codex' if source == 'codex' else None
        if source_agent:
            from .codex_project_source import project_files
            files = project_files(project_paths[0])
            print(f'Codex project index: {len(files)} selected sessions; all must export or the transfer stops.',file=out)
            print('Index scope: non-archived entries in the immutable local main database; WAL-only entries are not claimed.',file=out)
    if automatic in chosen:
        if 'local project directory' in chosen:
            raise ValueError('choose a parent folder or auto-detected projects, not both')
        from .project_discovery import discover_projects, print_projects
        detected = discover_projects()
        print_projects(detected, out)
        if not detected['projects']:
            if not offline_only:
                raise ValueError('no recognized projects found; choose the local project directory source instead')
            print('No projects detected. Enter the exact project folder to transfer.', file=out)
            entry = read('Exact project folder: ').strip()
            if not entry:
                raise ValueError('exact project folder required')
            project_paths = [Path(entry).expanduser().absolute()]
        else:
            labels = [p['path'] for p in detected['projects']]
            selected = _choose(labels, 'Detected project numbers (max 30; Enter=all, q=back): ',
                               read, out, multiple=True, default_all=True, show_options=False)
            project_paths = [Path(p) for p in selected]
        print('ALL supported local-client histories scoped to these selected projects will be included.', file=out)
    if "local project directory" in chosen:
        print('Use the parent folder of your projects. Check the listed project names before confirming.', file=out)
        entry = read("Parent directory containing local project folders: ").strip()
        if not entry:
            raise ValueError("local project source directory required")
        root = Path(entry).expanduser().absolute()
    local_summary = (inventory_selected(project_paths, explain_exclusions=True)
                     if project_paths is not None else
                     inventory(root, explain_exclusions=True) if root is not None else None)
    if local_summary is not None and not local_summary["project_count"]:
        raise ValueError("no supported local projects in selected directory")
    if not cloud and local_summary is None:
        raise ValueError("select at least one valid source")

    print("\nDestination support: local agent context folders only.", file=out)
    print("ChatGPT/Claude/Gemini web account imports are NOT available here.", file=out)
    targets = _select_targets(read, out, single=offline_only)
    resource_plan = None
    cloud_check = None
    if cloud:
        from .resource_handoff import preview as preview_resources
        resource_plan = preview_resources(cloud,resource_copies)
        cloud_check = resource_plan['cloud']
    from .setup_diagnostics import check_setup
    setup = check_setup(targets)
    if setup['common_issues']:
        from .setup_diagnostics import print_setup
        print_setup(setup, out)
        raise ValueError('Encrypted backup setup required; run owl doctor --setup before transferring.')
    for client in setup['clients']:
        if client['issues']:
            print('  ' + client['target'] + ': native continuation needs setup; files can still be prepared.', file=out)
            print('  Check: owl doctor --setup --to ' + client['target'], file=out)
    print("\nOne-batch preview:", file=out)
    if cloud_check is not None:
        print(f"  Cloud exports: {cloud_check['sources']}; "
              f"conversations: {cloud_check['conversations']}; "
              f"projects: {cloud_check['projects']}; "
              f"messages: {cloud_check['messages']}", file=out)
        print(f"  Cloud task candidates (NOT native tasks): "
              f"{cloud_check['task_candidates_requires_review']}", file=out)
    if local_summary is not None:
        print(f"  Local projects: {local_summary['project_count']}; "
              f"supported files: "
              f"{sum(p['source_file_count'] for p in local_summary['projects'])}",
              file=out)
        for project in local_summary['projects']:
            if 'source_path' in project:
                print('    ' + project['name'] + ': ' + project['source_path'], file=out)
    loss_lines = _loss_lines(local_summary, cloud_check,
                             claude_export=any(provider == 'claude' for provider, _ in cloud))
    if claude_log is not None:
        loss_lines.append('  History scope: only the selected Claude Code log. Other sessions are not scanned.')
    if resource_plan is not None:
        from .resource_inventory import report as resource_report
        detail=(resource_report(resource_plan['resources']['inventory'])+'\n'+resource_plan['scope_report']).splitlines()
        loss_lines.extend(['', 'Available resource copies and known omissions:', *detail,
                           'Resource copies are private PLAINTEXT, separate from the encrypted conversation backup.',
                           'Resource files and project/chat associations will be included in each listed recipient folder.'])
    print('\n' + '\n'.join(loss_lines), file=out)
    print("  Recipients: " + ", ".join(targets), file=out)
    print("  This creates verified local copies; no accounts, tasks or running agents "
          "will be recreated.", file=out)

    roots = list(project_paths) if project_paths is not None else [root] if root is not None else []
    config = config_dir(base).resolve()
    if resource_plan is not None:
        from .resource_inventory import _path
        _path(config_dir(base),exists=False)
        roots += [Path(s['path']) for s in resource_plan['resources']['inventory']['sources'] if s['is_directory']]
    if any(config == source.resolve() or config.is_relative_to(source.resolve()) for source in roots):
        raise ValueError("output root must be outside selected source directory")
    _confirm(read, "Transfer ALL supported private source data to ALL listed recipients?",
             out)
    password = _password(secret_read, out)
    destination = _output_parent(out, base)
    destination.mkdir(mode=0o700)
    completed = False
    try:
        outcomes = {}
        if cloud:
            cloud_dir = destination / "cloud"
            cloud_dir.mkdir(mode=0o700)
            sealed = cloud_dir / "all.owlcloudsealed"
            collect(cloud, sealed, password, acknowledge_private_history=True)
            kit = cloud_dir/'resource-kit'
            from .resource_inventory import save as save_resources
            saved_resources=save_resources(cloud,kit,copies=resource_copies,approve_private_resources=True,
                                           review_sha256=resource_plan['resources']['review_sha256'])
            prepared = cloud_dir / "recipients"
            prepare_local(sealed, targets, prepared, password,
                          acknowledge_multi_recipient_disclosure=True,resource_kit=kit)
            checked = verify_prepared(sealed, prepared, password)
            outcomes["cloud"] = {
                "status": checked["status"],
                "source_exports": len(cloud),
                "conversations": cloud_check["conversations"],
                "local_contexts": checked["local_workspaces"],
                "output": str(prepared),
                "resource_kit":str(kit),
                "resource_counts":resource_plan['resources']['inventory']['counts'],
                "resource_unique_files":saved_resources['saved_unique_files'],
                "unassigned_files":len(resource_plan['index']['unassigned_file_ids']),
            }
        if local_summary is not None:
            prepared = destination / "projects"
            extra = {'project_paths': project_paths} if project_paths is not None else {}
            if source_agent: extra['source_agent'] = source_agent
            if claude_log is not None: extra['claude_log'] = claude_log
            migrate_library(root, prepared, targets,
                            "Continue imported local projects safely", password,
                            approve_destinations=True,
                            acknowledge_private_history=True,
                            acknowledge_multi_recipient_disclosure=True, **extra)
            checked = verify_library(prepared, password)
            outcomes["local_projects"] = {
                "status": checked["status"],
                "projects": checked["project_count"],
                "local_contexts": checked["recipient_workspaces"],
                "output": str(prepared / "recipients"),
            }
        completed = True
        total = sum(x["local_contexts"] for x in outcomes.values())
        print(f"\nVerified {total} recipient contexts across "
              f"{len(outcomes)} source categories.", file=out)
        print("Recipient folders:", file=out)
        recipient_lines = _recipient_lines(destination, targets, local_summary, outcomes)
        print('\n'.join(recipient_lines), file=out)
        if cloud:
            print('Each cloud recipient includes OWL_RESOURCE_INDEX.md, project-scoped history and OWL_RESOURCES.',file=out)
            print('Verified unique resource files per recipient: '+str(outcomes['cloud']['resource_unique_files']),file=out)
            loss_lines=[line.replace('[not saved]','[saved; see recipient OWL_RESOURCES/inventory.json]')
                        if line.startswith('  available | ') else line for line in loss_lines]
        try:
            report = _write_migration_report(destination, total, loss_lines, recipient_lines)
        except OSError as exc:
            raise ValueError('Transfer verified and retained at ' + str(destination) +
                             '; could not save its report. Review the summary before continuing.') from exc
        print('Migration and loss report: ' + str(report), file=out)
        print("These are separate context/project folders, not one restored native session.",
              file=out)
        print("Local projects with supported history include OWL_PROJECT_HISTORY.json; "
              "their agent instruction file points to it.", file=out)
        print("Open a recipient folder with its own installed, signed-in agent.",
              file=out)
        print("Cloud account chats, native task IDs and active automations "
              "are NOT recreated.", file=out)
        continuation = None
        if continue_after and local_summary is None:
            print('Cloud contexts are ready; automatic task continuation currently requires a local project.', file=out)
        if (continue_after or offline_only) and local_summary is not None:
            continuation = continue_migrated(destination, local_summary, targets, password, read, out,
                                             report=report, prepare_only=offline_only)
        if offline_only and local_summary is None:
            print('Export transfer complete. No model was started; no API key or sign-in is required.', file=out)
            print('Use the recipient reference folder above; this export-only flow creates no runnable native saved task.', file=out)
        return {
            "continuation": continuation,
            "schema": SCHEMA,
            "status": "VERIFIED_MIXED_SOURCE_LOCAL_HANDOFF",
            "native_model_call_attempted": bool(continuation and continuation.get("provider_call_attempted")),
            "destination": str(destination),
            "report": str(report),
            "targets": sorted(targets),
            "source_categories": len(outcomes),
            "recipient_contexts_verified": total,
            "outcomes": outcomes,
            "native_cloud_accounts_modified": False,
            "native_task_objects_created": 0,
            "native_sessions_resumed": 0,
            "network_calls": None if continuation and continuation.get("provider_call_attempted") else 0,
            "paperclip_required": False,
        }
    finally:
        if not completed and destination.exists():
            shutil.rmtree(destination)

def continue_migrated(destination, listing, targets, password, read, out, *, report=None,
                      prepare_only=False):
    """Consume the verified backup rather than re-export generated recipient metadata."""
    from .secure_backup import _read_encrypted
    from .native_continuation import prepare, run, _goal
    names = [p['name'] for p in listing['projects']]
    name = names[0] if len(names) == 1 else _choose(names, 'Project to continue: ', read, out)
    target = targets[0] if len(targets) == 1 else _choose(targets, 'Continue in: ', read, out)
    if target == 'hermes' and not prepare_only:
        print('Hermes uses personal Gemini API-key auth in an isolated profile.', file=out)
    if prepare_only:
        goal = _goal(read('Task for later (Enter=continue this project): ').strip() or
                     'Continue this project using its transferred history; review the pending work first.')
    else:
        goal = _goal(read('What should the new agent do? '))
    root = destination / 'continuation'
    root.mkdir(mode=0o700)
    archive = root / 'source.owltransfer'
    try:
        blob = _read_encrypted(destination / 'projects/backups' / (name + '.owlsealed'), password)
        fd = os.open(archive, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(blob)
        prepared = prepare(archive, target, root / 'run', goal, acknowledge_private_history=True)
        print('Verified fresh workspace prepared: ' + str(root / 'run/workspace'), file=out)
        print(f"Prepared {prepared['history_sessions']} history sessions "
              f"({prepared['visible_messages']} original visible messages). "
              'Sessions without supported visible text remain empty; no text is invented.',file=out)
        from .transfer_losses import lines as loss_summary_lines
        print('\n'.join(loss_summary_lines(prepared['loss_summary'])), file=out)
        if report is not None:
            try:
                _record_task_workspace(report, root / 'run/workspace', loss_summary=prepared['loss_summary'])
            except (OSError, ValueError) as exc:
                print('No model call started. To continue later, choose 7. Run prepared task and enter: ' +
                      str(root / 'run'), file=out)
                raise ValueError('Could not update migration report; verified saved task retained at ' +
                                 str(root / 'run')) from exc
        if prepare_only:
            print('Transfer complete. No model was started; no API key or client login is required.', file=out)
            print('Working copy: ' + str(root / 'run/workspace'), file=out)
            print('Saved task: ' + str(root / 'run'), file=out)
            print('Find it later with owl continue list or Advanced > 7. Run prepared task.', file=out)
            print('A later model launch requires separate approval and may use the client\'s paid plan.', file=out)
            return prepared
        if target in ('gemini', 'hermes'):
            print('This uses the personal Gemini API-key route; cost and free quota are not verified.', file=out)
        if read('Start a native model with this project and history? Type YES: ').strip() != 'YES':
            print('Prepared without a model call. To continue later, choose 7. Run prepared task and enter: ' + str(root / 'run'), file=out)
            print('Fresh approval will be required before calling the model or editing files.', file=out)
            return prepared
        write = read('Allow edits to existing files in the fresh workspace? (YES/no): ').strip() == 'YES'
        new_files = _new_file_choices(target, write, read)
        result = run(archive, root / 'run', approve_model_call=True, approve_workspace_write=write, create_files=new_files)
        print('Continuation: ' + result['status'], file=out)
        print('Fresh workspace: ' + str(root / 'run/workspace'), file=out)
        print('Plaintext archive retained privately at: ' + str(archive), file=out)
        _continuation_guidance(result, root / 'run', out)
        return result
    except Exception:
        print('Migration is verified and retained at: ' + str(destination), file=out)
        raise


def migrate_prompt(read=input, secret_read=getpass.getpass, out=sys.stdout,
                   *, base=None):
    return run_unified_migration(read, secret_read, out, base=base)

def resources_prompt(read=input, out=sys.stdout, *, base=None):
    from . import resource_inventory as resources
    provider=read('Resource provider (claude/gpt/codex/cursor/gemini/generic; Enter=generic): ').strip().lower() or 'generic'
    source=read('Resource export ZIP/JSON/JSONL or local folder: ').strip()
    if not source:
        raise ValueError('explicit resource source required')
    extra=read('Additional downloaded files folder/file (Enter=none): ').strip()
    copies=[extra] if extra else []
    sources=[(provider,source)]
    preview=resources.preview(sources,copies)
    return _save_resource_preview(read,out,base,sources,copies,preview)


def desktop_files_prompt(read=input, out=sys.stdout, *, base=None):
    """Preserve selected saved bytes without reading Claude Desktop profiles."""
    from . import resource_inventory as resources

    entry = read('Saved Claude Desktop artifact, file or output folder: ').strip()
    if not entry:
        raise ValueError('select a saved artifact, file or output folder')
    source = resources._path(entry)
    profile = resources._path(Path.home()/'Library/Application Support/Claude', exists=False)
    # HFS/APFS volumes can treat case variants as the same path. Refuse both
    # a profile subfolder and any broad selection that would include it.
    source_folded, profile_folded = (Path(str(path).casefold()) for path in (source, profile))
    if source_folded.is_relative_to(profile_folded) or profile_folded.is_relative_to(source_folded):
        raise ValueError('select a saved copy outside the Claude Desktop application profile')
    copies = [source]
    preview = resources.preview([], copies)
    recipient = _choose(list(TARGETS), 'Recipient number: ', read, out)
    print('  Recipient: ' + recipient, file=out)
    print('  Saved files only. The report lists unresolved references; cloud chats and artifact runtime are unavailable.', file=out)
    return _save_resource_preview(read,out,base,[],copies,preview,recipient=recipient)


def _save_resource_preview(read, out, base, sources, copies, preview, *, recipient=None):
    from . import resource_inventory as resources

    print(resources.report(preview['inventory']),file=out)
    print('This creates private PLAINTEXT resource copies; links are never downloaded and tools are never executed.',file=out)
    parent=resources._path(config_dir(base),exists=False)
    if any(s['is_directory'] and parent.is_relative_to(Path(s['path'])) for s in preview['inventory']['sources']):
        raise ValueError('OWL resource output must be outside supplied input folders')
    _confirm(read,'Save ALL available resource bytes and the missing-resource report?',out)
    parent=parent/'resources'
    if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
        raise ValueError('OWL resources directory must be an ordinary directory')
    config_dir(base,create=True)
    parent.mkdir(mode=0o700,exist_ok=True);parent.chmod(0o700)
    destination=parent/('kit-'+secrets.token_hex(6) + ('-'+recipient if recipient else ''))
    result=resources.save(sources,destination,copies=copies,
                          approve_private_resources=True,review_sha256=preview['review_sha256'])
    print('Verified resource files: '+str(destination/'files'),file=out)
    print('Available/missing resource report: '+str(destination/'RESOURCE_REPORT.txt'),file=out)
    print('No model, network request or native account/session restoration occurred.',file=out)
    if recipient:
        print('Use inventory.json to map original names to verified copies for '+recipient+'.',file=out)
        result['recipient']=recipient
    return result


def wizard(read=input, secret_read=getpass.getpass, out=sys.stdout, *, base=None):
    print("\nOWL | AI context migration, local-first", file=out)
    print("Free local transfers. No OWL account, API key, VPS or Paperclip required.", file=out)
    advanced = False
    for _ in range(20):
        print('\nEnter. Transfer a project for free (no model call)  r. Save resources/files  a. Advanced  0. Exit', file=out)
        if advanced:
            print("1. Connections  2. Register cloud export  3. Migrate all  4. Continue task  5. Native CLI sign-in  6. Migrate and continue  7. Run prepared task  8. Check setup  9. Restore backup  10. OpenRouter reviewed patch (optional paid API)", file=out)
        selected = read("Choose: ").strip()
        if selected == "0":
            return {"status": "OWL_EXITED", "network_calls": 0}
        try:
            if not selected:
                return run_unified_migration(read, secret_read, out, base=base, offline_only=True)
            if selected.lower() in ('r', 'resources'):
                return resources_prompt(read,out,base=base)
            if selected.lower() == 'a':
                advanced = True
                continue
            if selected == "1":
                print_status(out, base)
            elif selected == "2":
                connect_prompt(read, out, base=base)
            elif selected == "3":
                return migrate_prompt(read, secret_read, out, base=base)
            elif selected == "6":
                return run_unified_migration(read, secret_read, out, base=base, continue_after=True)
            elif selected == "4":
                return continue_prompt(read, out, base=base)
            elif selected == '7':
                return pending_prompt(read, out, base=base)
            elif selected == '8':
                from .setup_diagnostics import check_setup, print_setup
                print_setup(check_setup(), out)
            elif selected == '9':
                return restore_prompt(read, secret_read, out, base=base)
            elif selected == '10':
                return openrouter_prompt(read,out,base=base)
            elif selected == "5":
                from .connect_manager import native_login
                chosen = _choose(["claude", "codex"],
                                 "Sign in using which vendor CLI? ", read, out)
                _confirm(read, "Launch " + chosen + " native login?", out)
                report = native_login(chosen, approve_native_login=True)
                print("Native login result: " + report["status"], file=out)
            else:
                print("Unknown menu number.", file=out)
        except (ValueError, OSError, RuntimeError) as exc:
            print("OWL: " + str(exc), file=out)
    raise ValueError("too many menu interactions")


def continuation_exit_code(result):
    """Share terminal-menu and direct-command outcome semantics."""
    if not isinstance(result, dict):
        return 0
    outcome = result.get('continuation') or result.get('run') or result
    attempted = outcome.get('provider_call_attempted') or outcome.get('status') in (
        'NATIVE_CLI_MISSING', 'NEEDS_NATIVE_CLI_LOGIN', 'NATIVE_CLIENT_SETUP_REQUIRED')
    return 2 if attempted and outcome.get('status') != 'NATIVE_AGENT_RESPONDED' else 0


def main(argv=None):
    cli = argparse.ArgumentParser(prog="owl migrate",
                                  description="Interactive bulk migration wizard")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--continue-task", action="store_true", help="Continue a local project immediately after verified migration")
    mode.add_argument("--offline", action="store_true", help="Free guided transfer and saved task; never launch a model")
    cli.add_argument("--list", action="store_true",
                     help="List available sources and local recipients")
    cli.add_argument("--routes", action="store_true",
                     help="Explain supported and unsupported transfer directions")
    args = cli.parse_args(argv)
    if args.routes:
        print(json.dumps(unified_routes(), sort_keys=True))
        return 0
    if args.list:
        from .connect_manager import status
        print(json.dumps(status(), sort_keys=True))
        return 0
    if not sys.stdin.isatty():
        print("OWL migration wizard requires an interactive terminal.", file=sys.stderr)
        return 2
    result = run_unified_migration(continue_after=args.continue_task, offline_only=args.offline)
    print(json.dumps(result, sort_keys=True))
    return continuation_exit_code(result)


if __name__ == "__main__":
    main()
