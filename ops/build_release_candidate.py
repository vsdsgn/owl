#!/usr/bin/env python3
"""Build a pinned git snapshot; verify sdist → wheel; retain a local install bundle."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(repo,output,*,dependencies=False,test_source=False):
    repo=repo.resolve();output=output.absolute()
    # Untracked developer/test artifacts never enter a git archive.
    for args in (['diff','--quiet'],['diff','--cached','--quiet']):
        if subprocess.run(['git',*args],cwd=repo).returncode:
            raise ValueError('commit tracked changes before building a candidate')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()
    epoch=subprocess.check_output(['git','show','-s','--format=%ct',commit],cwd=repo,text=True).strip()
    output.mkdir(mode=0o700,parents=True)
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','TMPDIR','SYSTEMROOT')}
    env.update(PIP_CONFIG_FILE=os.devnull,PIP_DISABLE_PIP_VERSION_CHECK='1',
               SOURCE_DATE_EPOCH=epoch,PYTHONHASHSEED='0')
    with tempfile.TemporaryDirectory(prefix='owl-rc-build-') as name, (output/'build.log').open('wb') as log:
        temp=Path(name);source=temp/'source';source.mkdir();home=temp/'home';home.mkdir()
        env['HOME']=str(home)
        snapshot=subprocess.check_output(['git','archive','--format=tar',commit],cwd=repo)
        with tarfile.open(fileobj=io.BytesIO(snapshot)) as package:package.extractall(source,filter='data')
        version=tomllib.loads((source/'pyproject.toml').read_text())['project']['version']
        def run(command,cwd=source):
            subprocess.run(command,cwd=cwd,env=env,stdout=log,stderr=log,check=True,timeout=240)
        run([sys.executable,'-m','build','--sdist','--wheel','--no-isolation','--outdir',str(output)])
        wheel,=output.glob('*.whl');sdist,=output.glob('*.tar.gz')
        rebuilt=temp/'rebuilt';rebuilt.mkdir()
        with tarfile.open(sdist) as package:package.extractall(rebuilt,filter='data')
        sdist_source,=rebuilt.iterdir();second=temp/'wheel';second.mkdir()
        for required in ('install.sh','ops/build_release_candidate.py','qa/release_gates/test_cli_security.py',
                         '.github/workflows/openrouter-one-shot.yml','tests/test_release_candidate.py'):
            if not (sdist_source/required).is_file():raise ValueError('sdist missing acceptance resource: '+required)
        run([sys.executable,'-m','build','--wheel','--no-isolation','--outdir',str(second)],sdist_source)
        repeated,=second.glob('*.whl')
        if sha(repeated)!=sha(wheel):raise ValueError('sdist wheel does not reproduce the candidate wheel')
        if test_source:
            env.update(CODEX_HOME=str(temp/'codex'),GEMINI_CLI_HOME=str(temp/'gemini'),
                       XDG_DATA_HOME=str(temp/'data'),HERMES_HOME=str(temp/'hermes'))
            run([sys.executable,'-m','unittest','discover','-s','tests'],sdist_source)
        shutil.copyfile(source/'install.sh',output/'install.sh')
        wheelhouse=output/'wheelhouse';wheelhouse.mkdir()
        if dependencies:
            requirements=tomllib.loads((source/'pyproject.toml').read_text())['project']['optional-dependencies']['secure']
            run([sys.executable,'-m','pip','download','--index-url','https://pypi.org/simple',
                 '--only-binary=:all:','--dest',str(wheelhouse),*requirements])
    artifacts=[p for p in output.rglob('*') if p.is_file() and p.name!='build.log']
    manifest={'schema':'owl-release-candidate-1','source_commit':commit,'version':version,
              'source_snapshot':'git archive; untracked files excluded','sdist_reproduces_wheel':True,
              'source_test_suite_passed':True if test_source else None,
              'dependency_wheels_included':dependencies,'python':sys.version.split()[0],
              'platform':sys.platform,'artifacts':{p.relative_to(output).as_posix():sha(p) for p in sorted(artifacts)},
              'hosted_ci_verified':False,'native_session_restoration_claimed':False}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    checks=[*artifacts,output/'manifest.json']
    (output/'SHA256SUMS').write_text(''.join(sha(p)+'  '+p.relative_to(output).as_posix()+'\n' for p in sorted(checks)))
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path);parser.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--with-dependencies',action='store_true',help='Download public secure-extra wheels for offline installation on this platform')
    parser.add_argument('--test-source',action='store_true',help='Run full offline tests inside the extracted sdist, without .git')
    args=parser.parse_args()
    print(json.dumps(build(args.repo,args.output,dependencies=args.with_dependencies,test_source=args.test_source),indent=2))


if __name__=='__main__':main()
