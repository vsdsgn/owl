"""Artifact installer failures preserve data; installed version identifies OWL."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from unittest.mock import patch

from workledger.public_cli import _version,DEV_VERSION


class ReleaseCandidateTests(unittest.TestCase):
    def test_python_version_or_venv_failure_is_actionable_before_any_install_write(self):
        with tempfile.TemporaryDirectory(prefix='owl-install-python-') as name:
            root=Path(name); python=root/'python'
            env={'PATH':os.environ.get('PATH','/usr/bin:/bin'),'HOME':str(root),
                 'OWL_PYTHON':str(python),'OWL_INSTALL_ROOT':str(root/'install'),
                 'OWL_BIN_DIR':str(root/'bin')}
            for version_ok, expected in ((False,'Python 3.11+ required'),(True,'venv/pip support is missing')):
                python.write_text('#!/bin/sh\ncase "$*" in\n*version_info*) exit '+
                                  ('0' if version_ok else '1')+';;\n*) exit 1;;\nesac\n')
                python.chmod(0o700)
                result=subprocess.run(['sh',str(Path(__file__).resolve().parents[1]/'install.sh')],
                                      env=env,capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,2)
                self.assertIn(expected,result.stderr)
                self.assertFalse((root/'install').exists());self.assertFalse((root/'bin').exists())

    def test_unknown_installer_option_refused_without_creating_home_data(self):
        with tempfile.TemporaryDirectory(prefix='owl-install-option-') as name:
            root=Path(name)
            result=subprocess.run(['sh',str(Path(__file__).resolve().parents[1]/'install.sh'),'--strat'],
                                  env={'PATH':'/usr/bin:/bin','HOME':str(root)},capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,2)
            self.assertEqual(list(root.iterdir()),[])

    def test_installed_bootstrap_metadata_takes_precedence_over_legacy_core(self):
        with patch('workledger.public_cli.metadata.version',side_effect=lambda name:
                   'candidate-version' if name=='open-work-ledger-bootstrap' else 'wrong-core-version') as lookup:
            self.assertEqual(_version(),'candidate-version')
        lookup.assert_called_once_with('open-work-ledger-bootstrap')

    def test_checkout_fallback_matches_package_version(self):
        config=Path(__file__).resolve().parents[1]/'pyproject.toml'
        self.assertEqual(DEV_VERSION,tomllib.loads(config.read_text())['project']['version'])

    def test_invalid_artifact_and_dependency_inputs_do_not_create_install_directories(self):
        with tempfile.TemporaryDirectory(prefix='owl-installer-deny-') as name:
            root=Path(name);installer=Path(__file__).resolve().parents[1]/'install.sh'
            for extra in ({'OWL_WHEEL':str(root/'missing.whl')},{'OWL_WHEEL':'https://example.invalid/package.whl'},
                          {'OWL_WHEELHOUSE':str(root/'missing-dependencies')}):
                env={k:v for k,v in os.environ.items() if k in ('PATH','SYSTEMROOT')}
                env.update(HOME=str(root),OWL_INSTALL_ROOT=str(root/'install'),OWL_BIN_DIR=str(root/'bin'),**extra)
                checked=subprocess.run(['sh',str(installer)],env=env,capture_output=True,text=True,timeout=10)
                self.assertEqual(checked.returncode,2,checked.stdout+checked.stderr)
                self.assertFalse((root/'install').exists());self.assertFalse((root/'bin').exists())

    def test_bundle_with_multiple_candidates_fails_before_installation(self):
        with tempfile.TemporaryDirectory(prefix='owl-installer-bundle-') as name:
            root=Path(name);shutil.copyfile(Path(__file__).resolve().parents[1]/'install.sh',root/'install.sh')
            for version in ('1','2'):(root/f'open_work_ledger_bootstrap-{version}-py3-none-any.whl').touch()
            env={k:v for k,v in os.environ.items() if k in ('PATH','SYSTEMROOT')}
            env.update(HOME=str(root),OWL_INSTALL_ROOT=str(root/'install'),OWL_BIN_DIR=str(root/'bin'))
            checked=subprocess.run(['sh',str(root/'install.sh')],env=env,capture_output=True,text=True,timeout=10)
            self.assertEqual(checked.returncode,2)
            self.assertIn('Multiple OWL wheels',checked.stderr);self.assertFalse((root/'install').exists())

    def test_same_version_wheel_update_replaces_real_installed_payload(self):
        with tempfile.TemporaryDirectory(prefix='owl-wheel-update-') as name:
            root=Path(name);wheel=root/'open_work_ledger_bootstrap-0.2.0rc1-py3-none-any.whl'
            dist='open_work_ledger_bootstrap-0.2.0rc1.dist-info'
            def package(marker):
                files={'workledger/__init__.py':f'def main():\n    print({marker!r})\n',
                       dist+'/METADATA':'Metadata-Version: 2.1\nName: open-work-ledger-bootstrap\nVersion: 0.2.0rc1\nProvides-Extra: secure\n',
                       dist+'/WHEEL':'Wheel-Version: 1.0\nGenerator: isolated-regression\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
                       dist+'/entry_points.txt':'[console_scripts]\nowl = workledger:main\n'}
                files[dist+'/RECORD']=''.join(f'{path},,\n' for path in [*files,dist+'/RECORD'])
                with zipfile.ZipFile(wheel,'w') as archive:
                    for path,value in files.items():archive.writestr(path,value)
            env={k:v for k,v in os.environ.items() if k in ('PATH','SYSTEMROOT')}
            env.update(HOME=str(root),OWL_INSTALL_ROOT=str(root/'install'),OWL_BIN_DIR=str(root/'bin'),
                       OWL_WHEEL=str(wheel),OWL_PYTHON=sys.executable,PIP_CONFIG_FILE=os.devnull,PIP_NO_INDEX='1')
            installer=Path(__file__).resolve().parents[1]/'install.sh'
            for marker in ('original-build','reviewed-new-payload'):
                package(marker)
                result=subprocess.run(['sh',str(installer)],cwd=root,env=env,capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertEqual(subprocess.check_output([str(root/'bin/owl')],cwd=root,env=env,text=True).strip(),marker)
            unrelated=root/'unrelated';unrelated.write_text('preserve this command')
            (root/'bin/owl').unlink();(root/'bin/owl').symlink_to(unrelated)
            started=subprocess.run(['sh',str(installer),'--start'],cwd=root,env=env,
                                   capture_output=True,text=True,timeout=60)
            self.assertEqual(started.returncode,0,started.stdout+started.stderr)
            self.assertTrue(started.stdout.rstrip().endswith('reviewed-new-payload'))
            self.assertEqual((root/'bin/owl').resolve(),unrelated.resolve())
            self.assertEqual(unrelated.read_text(),'preserve this command')
