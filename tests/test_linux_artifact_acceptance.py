"""Live Linux QA must not invoke providers implicitly or replay an attempt."""
import argparse
import contextlib
import io
import json
import hashlib
import zipfile
from pathlib import Path
import tempfile
import os
import select
import signal
import sys
import subprocess
import unittest
from unittest.mock import patch

from qa.rc_review import linux_acceptance as qa
from qa_clean_migrate_continue import terminal, fake_opencode
import qa_clean_migrate_continue as clean_qa
from process_timeout_fixture import ready_wrapper


class LinuxArtifactAcceptanceTests(unittest.TestCase):
    def test_deferred_plans_select_each_target_and_decline_inference(self):
        for target, number in (('gemini', '1'), ('hermes', '2')):
            plan = qa.handoff_plan(Path('/source/OWL'), 'Continue', 'private test passphrase', '2',
                                   prepare_only=True, target=target)
            self.assertEqual(dict(plan)['Source numbers'], 'auto')
            self.assertEqual(dict(plan)['Detected project numbers'], '2')
            self.assertEqual(dict(plan)['Recipient numbers'], '3,5')
            self.assertEqual(dict(plan)['Continue in:'], number)
            self.assertEqual(plan[-1], ('Start a native model with this project and history?', 'no'))
            self.assertFalse(any('Allow edits' in prompt or 'New file paths' in prompt for prompt, _ in plan))

    def test_deferred_mode_rejects_live_source_and_ignored_target_options(self):
        common = ['qa', '--root', '/unused', '--delivery', '/unused',
                  '--original-sdist', '/unused', '--pty-driver', '/unused']
        for flags in (['--phase', 'source', '--prepare-only'],
                      ['--phase', 'handoff', '--prepare-only', '--live'],
                      ['--phase', 'handoff', '--live', '--target', 'hermes']):
            with patch('sys.argv', common + flags), patch.object(qa, 'handoff') as handoff, \
                    patch.object(qa, 'source') as source, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): qa.main()
            handoff.assert_not_called(); source.assert_not_called()

    def test_deferred_handoff_requires_no_live_flag(self):
        args = ['qa', '--phase', 'handoff', '--prepare-only', '--auto-source', '--target', 'hermes',
                '--root', '/unused', '--delivery', '/unused', '--original-sdist', '/unused', '--pty-driver', '/unused']
        with patch('sys.argv', args), patch.object(qa.sys, 'platform', 'linux'), \
                patch.object(qa.os, 'geteuid', return_value=1000), patch.object(qa, 'handoff') as handoff:
            qa.main()
        self.assertTrue(handoff.call_args.args[0].prepare_only)
        self.assertEqual(handoff.call_args.args[0].target, 'hermes')

    def test_native_rejection_precedes_deferred_install_and_saved_task_checks(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            args = argparse.Namespace(root=root, prepare_only=True, pty_driver=root/'driver.py')
            with patch.object(qa, 'require_native_runtime', side_effect=ValueError('QEMU rejected')), \
                    patch.object(qa.subprocess, 'run') as command:
                with self.assertRaisesRegex(ValueError, 'QEMU rejected'): qa.handoff(args)
                with self.assertRaisesRegex(ValueError, 'QEMU rejected'):
                    qa.verify_deferred(args, {}, root, root, root/'python', {}, [], {})
            command.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def free_catalog(self):
        return {'id': 'beam-free', 'providerID': 'opencode', 'status': 'active',
                'cost': {'input': 0, 'output': 0, 'cache': {'read': 0, 'write': 0}}}

    def test_free_model_preflight_accepts_only_complete_zero_prices(self):
        catalog = self.free_catalog()
        self.assertTrue(qa.free_model_advertised('opencode/beam-free\n' + json.dumps(catalog)))
        for field in ('input', 'output'):
            other = self.free_catalog(); other['cost'][field] = 0.001
            self.assertFalse(qa.free_model_advertised(json.dumps(other)))
        for field in ('read', 'write'):
            other = self.free_catalog(); other['cost']['cache'][field] = 1
            self.assertFalse(qa.free_model_advertised(json.dumps(other)))

    def test_unknown_inactive_boolean_or_ambiguous_catalog_never_authorizes_a_call(self):
        good = json.dumps(self.free_catalog())
        for text in ('', '{broken', good + good, 'x' * (4 * 1024 * 1024 + 1)):
            self.assertFalse(qa.free_model_advertised(text))
        for kind in ('inactive', 'missing', 'boolean', 'other-provider'):
            item = self.free_catalog()
            if kind == 'inactive': item['status'] = 'retired'
            elif kind == 'missing': del item['cost']['cache']['write']
            elif kind == 'boolean': item['cost']['input'] = False
            else: item['providerID'] = 'other'
            self.assertFalse(qa.free_model_advertised(json.dumps(item)), kind)

    def test_nonfree_preflight_runs_metadata_commands_only_and_retains_the_catalog(self):
        with tempfile.TemporaryDirectory() as name:
            item = self.free_catalog(); item['cost']['output'] = 1
            outputs = [subprocess.CompletedProcess([], 0, '1.19.5\n', ''),
                       subprocess.CompletedProcess([], 0, json.dumps(item), '')]
            with patch.object(qa.subprocess, 'run', side_effect=outputs) as metadata, \
                    patch.object(qa.subprocess, 'Popen') as model:
                with self.assertRaisesRegex(ValueError, 'no model invoked'):
                    qa.check_free_model({}, Path(name))
            self.assertEqual([c.args[0] for c in metadata.call_args_list],
                             [['opencode', '--version'], ['opencode', 'models', 'opencode', '--verbose']])
            model.assert_not_called()
            self.assertTrue((Path(name)/'model-catalog.log').exists())
            self.assertFalse((Path(name)/'native-preflight.json').exists())

    def test_auto_plan_uses_the_catalog_number_without_manual_directory_entry(self):
        project = Path('/isolated/source/OWL')
        plan = qa.handoff_plan(project, 'Continue from history', 'private test passphrase', '2')
        self.assertEqual(dict(plan)['Source numbers'], 'auto')
        self.assertEqual(dict(plan)['Detected project numbers'], '2')
        self.assertNotIn('Parent directory containing local project folders:', dict(plan))
        self.assertEqual(dict(plan)['Continue in:'], '2')
        self.assertNotIn(qa.AGREEMENT, '\n'.join(value for _, value in plan))

    def test_manual_plan_keeps_its_existing_source_and_recipient_choices(self):
        project = Path('/isolated/source/OWL')
        plan = dict(qa.handoff_plan(project, 'Continue', 'private test passphrase'))
        self.assertEqual(plan['Source numbers'], '1')
        self.assertEqual(plan['Parent directory containing local project folders:'], str(project.parent))
        self.assertEqual(plan['Recipient numbers'], '3,4')
        self.assertNotIn('Detected project numbers', plan)

    def test_auto_selection_requires_a_unique_matching_real_source_binding(self):
        project = Path('/isolated/OWL')
        row = {'path': str(project), 'clients': ['opencode']}
        catalog = {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': [
            {'path': '/different/OWL', 'clients': ['codex']}, row]}
        self.assertEqual(qa.auto_project_number(catalog, project), '2')
        for invalid in ({}, {'status': 'other', 'projects': [row]},
                        {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': []},
                        {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': [row, row]},
                        {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': [{'path': str(project), 'clients': None}]}):
            with self.assertRaises(ValueError): qa.auto_project_number(invalid, project)

    def test_auto_source_still_requires_live_consent_before_handoff(self):
        with tempfile.TemporaryDirectory() as name:
            args = ['qa', '--auto-source', '--phase', 'handoff', '--root', name, '--delivery', name,
                    '--original-sdist', name, '--pty-driver', name]
            with patch('sys.argv', args), patch.object(qa, 'handoff') as handoff, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit): qa.main()
            handoff.assert_not_called()

    def test_auto_transcript_proof_accepts_both_pty_and_normalized_file_newlines(self):
        project = Path('/isolated/OWL')
        catalog = {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': [
            {'path': str(project), 'clients': ['opencode']}]}
        lines = ['Source numbers (Enter=local), or auto: auto',
                 'Detected project numbers (Enter=all): 1']
        for ending in ('\n', '\r\n'):
            qa.verify_auto_selection(catalog, project, ending.join(lines) + ending)

    def test_auto_transcript_proof_refuses_manual_or_wrong_project_selection(self):
        project = Path('/isolated/OWL')
        catalog = {'status': 'LOCAL_PROJECT_CANDIDATES', 'projects': [
            {'path': str(project), 'clients': ['opencode']}]}
        valid = 'Source numbers: auto\nDetected project numbers: 1\n'
        for text in (valid.replace(': auto', ': 1'), valid.replace('numbers: 1', 'numbers: 2'),
                     valid + 'Parent directory containing local project folders: /isolated\n'):
            with self.assertRaises(ValueError): qa.verify_auto_selection(catalog, project, text)

    def test_auto_source_cannot_accidentally_regenerate_the_source_session(self):
        args = ['qa', '--live', '--auto-source', '--phase', 'source', '--root', '/unused',
                '--delivery', '/unused', '--original-sdist', '/unused', '--pty-driver', '/unused']
        with patch('sys.argv', args), patch.object(qa, 'source') as source, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit): qa.main()
        source.assert_not_called()

    def test_native_runtime_checks_cpu_and_maps_in_addition_to_uname(self):
        files={'/proc/cpuinfo':'vendor_id : AuthenticAMD\nflags : sse2 lm avx2\n',
               '/proc/self/maps':'1000 /usr/local/bin/python3.12\n'}
        with patch.object(clean_qa.sys,'platform','linux'), \
                patch.object(clean_qa.platform,'machine',return_value='x86_64'), \
                patch.object(clean_qa.struct,'calcsize',return_value=8), \
                patch.object(Path,'read_text',autospec=True,side_effect=lambda p:files[str(p)]):
            self.assertEqual(clean_qa.native_linux_x86_64_runtime()['cpu_vendor_ids'],['AuthenticAMD'])
            for cpu,maps in [('CPU implementer : 0x41\n',files['/proc/self/maps']),
                             (files['/proc/cpuinfo'],'1000 /usr/bin/qemu-x86_64-static\n'),
                             ('vendor_id : AuthenticAMD\nflags : sse2\n',files['/proc/self/maps'])]:
                with self.subTest(cpu=cpu,maps=maps):
                    files.update({'/proc/cpuinfo':cpu,'/proc/self/maps':maps})
                    with self.assertRaisesRegex(ValueError,'preflight rejected'):
                        clean_qa.native_linux_x86_64_runtime()

    def test_native_preflight_unavailable_fails_closed(self):
        with patch.object(clean_qa.sys,'platform','linux'), \
                patch.object(clean_qa.platform,'machine',return_value='x86_64'), \
                patch.object(clean_qa.struct,'calcsize',return_value=8), \
                patch.object(Path,'read_text',side_effect=PermissionError):
            with self.assertRaisesRegex(ValueError,'preflight unavailable'):
                clean_qa.native_linux_x86_64_runtime()

    def test_native_flag_rejection_precedes_install_and_provider(self):
        with patch('sys.argv',['qa','--require-native-linux-x86_64']), \
                patch.object(clean_qa.sys,'platform','darwin'), \
                patch.object(clean_qa.tempfile,'mkdtemp') as create, \
                patch.object(clean_qa.subprocess,'run') as install, \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:
                clean_qa.main()
            self.assertEqual(stopped.exception.code,2)
            create.assert_not_called()
            install.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'POSIX process groups and FIFOs')
    def test_timeout_fixture_detects_a_child_surviving_only_wrapper_termination(self):
        with tempfile.TemporaryDirectory() as name, ready_wrapper(Path(name)) as (command, spawn, reader):
            process = spawn(command, start_new_session=True, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            os.kill(process.pid, signal.SIGKILL)
            process.wait()
            # Killing only the wrapper must not yield EOF: its ready child
            # still owns the writer. The fixture's finally kills that group.
            self.assertFalse(select.select([reader], [], [], 0.1)[0])

    def test_runtime_expectations_report_actual_interpreter_and_architecture(self):
        runtime=clean_qa.require_runtime('.'.join(str(v) for v in sys.version_info[:2]),
                                        clean_qa.platform.machine())
        self.assertEqual(runtime['python'],clean_qa.platform.python_version())
        self.assertEqual(runtime['platform'],sys.platform)
        self.assertEqual(runtime['pointer_bits'],clean_qa.struct.calcsize('P')*8)

    def test_wrong_acceptance_platform_fails_before_install_or_provider(self):
        for flags in (['--expect-python','0.0'], ['--expect-machine','wrong-architecture']):
            with self.subTest(flags=flags), patch('sys.argv',['qa',*flags]), \
                    patch.object(clean_qa.tempfile,'mkdtemp') as create, \
                    patch.object(clean_qa.subprocess,'run') as install, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    clean_qa.main()
                self.assertEqual(stopped.exception.code,2)
                create.assert_not_called()
                install.assert_not_called()

    def test_recovery_fault_injection_refuses_live_or_mixed_modes_before_install(self):
        for flags in (['--recover-spawn-failure', '--live'],
                      ['--recover-spawn-failure', '--recover-missing-cli']):
            with self.subTest(flags=flags), patch('sys.argv', ['qa', *flags]), \
                    patch.object(clean_qa.tempfile, 'mkdtemp') as create, \
                    patch.object(clean_qa.subprocess, 'run') as install, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    clean_qa.main()
                self.assertEqual(stopped.exception.code, 2)
                create.assert_not_called()
                install.assert_not_called()

    def test_offline_invalid_client_cannot_fall_through_to_external_path(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            external = root / 'external-bin'
            external.mkdir()
            marker = root / 'unexpected-external-client'
            other = external / 'opencode'
            other.write_text('#!' + sys.executable + '\nfrom pathlib import Path\n'
                             f'Path({str(marker)!r}).touch()\n')
            other.chmod(0o700)
            env = fake_opencode(root, {'PATH': str(external)})
            (root / 'fake-bin/opencode').write_text('invalid executable\n')
            with self.assertRaises(OSError):
                subprocess.run(['opencode'], env=env, cwd=root, timeout=5, check=True)
            self.assertFalse(marker.exists())

    def test_inventory_comparison_discloses_unsupported_but_rejects_missing_portable_file(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            workspace = root / 'workspace'
            workspace.mkdir()
            (workspace / 'code.py').write_bytes(b'original')
            project = io.BytesIO()
            with zipfile.ZipFile(project, 'w') as package:
                package.writestr('manifest.json', json.dumps({'files': [
                    {'path': 'code.py', 'sha256': hashlib.sha256(b'original').hexdigest()}]}))
            archive = root / 'work.owltransfer'
            with zipfile.ZipFile(archive, 'w') as package:
                package.writestr('project.owlproject', project.getvalue())
            self.assertEqual(qa.imported_changes(archive, workspace), ([], {'code.py'}))
            # An original unsupported setup.cfg is absent from this declared set.
            self.assertEqual({'code.py', 'setup.cfg'} - qa.imported_changes(archive, workspace)[1], {'setup.cfg'})
            (workspace / 'code.py').write_bytes(b'changed')
            self.assertEqual(qa.imported_changes(archive, workspace)[0], ['code.py'])
            (workspace / 'code.py').unlink()
            with self.assertRaises(FileNotFoundError):
                qa.imported_changes(archive, workspace)

    def test_failed_terminal_attempt_keeps_output_without_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            entry = root / 'client'
            entry.write_text('#!' + sys.executable + '\nprint("retained failure", flush=True)\n')
            entry.chmod(0o700)
            transcript = root / 'terminal.log'
            with self.assertRaisesRegex(RuntimeError, 'wizard stopped'):
                terminal(entry, {'PATH': os.environ.get('PATH', '')}, root,
                         [('never shown', 'unused')], timeout=5, transcript_path=transcript)
            self.assertIn('retained failure', transcript.read_text())

    def test_missing_live_flag_has_no_filesystem_or_provider_side_effects(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name) / 'attempt'
            args = ['qa', '--phase', 'source', '--root', str(root), '--delivery', name,
                    '--original-sdist', name, '--pty-driver', name]
            with patch('sys.argv', args), patch.object(qa, 'source') as source, \
                    patch.object(qa, 'handoff') as handoff, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:
                    qa.main()
            self.assertEqual(stopped.exception.code, 2)
            source.assert_not_called()
            handoff.assert_not_called()
            self.assertFalse(root.exists())

    def test_root_or_other_os_is_rejected_before_live_phase(self):
        args = ['qa', '--live', '--phase', 'source', '--root', '/unused', '--delivery', '/unused',
                '--original-sdist', '/unused', '--pty-driver', '/unused']
        for platform, uid in [('darwin', 501), ('linux', 0)]:
            with self.subTest(platform=platform, uid=uid), patch('sys.argv', args), \
                    patch.object(qa.sys, 'platform', platform), patch.object(qa.os, 'geteuid', return_value=uid), \
                    patch.object(qa, 'source') as source, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    qa.main()
                source.assert_not_called()

    def test_existing_source_attempt_is_never_replayed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            marker = root / 'retained-evidence'
            marker.write_text('preserve')
            with patch.object(qa.subprocess, 'Popen') as provider, self.assertRaises(FileExistsError):
                qa.source(argparse.Namespace(root=root))
            provider.assert_not_called()
            self.assertEqual(marker.read_text(), 'preserve')

    def test_existing_recipient_attempt_is_never_reinstalled_or_replayed(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            project = root / 'source'
            project.mkdir()
            database = root / 'source.db'
            database.write_bytes(b'private synthetic store')
            operator = root / 'operator'
            operator.mkdir()
            (operator / 'evidence').write_text('uncertain previous attempt')
            state = {'project': str(project), 'project_hashes': {},
                     'native_store': str(database), 'native_store_sha256': qa.sha(database)}
            (root / 'source-state.json').write_text(json.dumps(state))
            with patch.object(qa.subprocess, 'run') as install, \
                    patch.object(qa.subprocess, 'Popen') as provider, self.assertRaises(FileExistsError):
                qa.handoff(argparse.Namespace(root=root))
            install.assert_not_called()
            provider.assert_not_called()
            self.assertEqual((operator / 'evidence').read_text(), 'uncertain previous attempt')
