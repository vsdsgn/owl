#!/usr/bin/env python3
"""Clean-install first-user CLI acceptance: synthetic local + cloud -> 2 native agents.

Does not access real user projects, browser data, credentials, or provider chats.
Run from a trusted OWL checkout; uses only private, temporary fixture data.
Native agent calls are explicit opt-in via --live (provider auth stays native).
"""
import argparse
import hashlib
import json
import os
import pty
import select
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(argv, env, cwd=None, timeout=180):
    completed = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=timeout)
    if completed.returncode:
        raise RuntimeError(f"{argv[0]} exited {completed.returncode}: "
                           f"{completed.stderr[-700:]}")
    return completed.stdout


def terminal_wizard(executable, env, sources, secret):
    master, slave = pty.openpty()
    process = subprocess.Popen([executable], stdin=slave, stdout=slave, stderr=slave,
                               env=env, start_new_session=True)
    os.close(slave)
    pending = ""
    output = ""
    try:
        steps = [
            ("Choose:", "3"),
            ("Source numbers", "1,2"),
            ("Parent directory containing local project folders:", str(sources)),
            ("Recipient numbers", "1,2"),
            ("Type YES:", "YES"),
            ("New local OWL backup passphrase", secret),
            ("Repeat local backup passphrase", secret),
        ]
        deadline = time.monotonic() + 190
        for expected, answer in steps:
            while expected not in pending:
                if time.monotonic() > deadline:
                    raise RuntimeError("Wizard timeout at " + expected
                                       + ": " + pending[-400:])
                readable, _, _ = select.select([master], [], [], 0.3)
                if not readable:
                    if process.poll() is not None:
                        raise RuntimeError(f"Wizard ended early: {process.returncode}; "
                                           + pending[-600:])
                    continue
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    chunk = b""
                if chunk:
                    decoded = chunk.decode("utf-8", "replace")
                    pending += decoded
                    output += decoded
            pending = pending.split(expected, 1)[1]
            os.write(master, (answer + "\n").encode())
        while process.poll() is None:
            if time.monotonic() > deadline:
                raise RuntimeError("Wizard failed to finish")
            readable, _, _ = select.select([master], [], [], 0.2)
            if readable:
                try:
                    chunk = os.read(master, 65536)
                    output += chunk.decode("utf-8", "replace")
                except OSError:
                    pass
        if process.returncode:
            raise RuntimeError(f"Wizard returned {process.returncode}: {output[-800:]}")
        if "Verified 4 recipient contexts across 2 source categories." not in output:
            raise RuntimeError("No four-context verified completion: " + output[-850:])
        return output
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        os.close(master)


def native_read_only(agent, workspace, env, directory):
    if shutil.which(agent) is None:
        return {"status": "NOT_INSTALLED"}
    if agent == "codex":
        if subprocess.run(["codex", "login", "status"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=8).returncode:
            return {"status": "NATIVE_AUTH_UNAVAILABLE"}
        last = directory / "codex-last.txt"
        args = ["codex", "exec", "--ignore-user-config", "--ignore-rules",
                "--disable", "apps", "--disable", "plugins",
                "--disable", "remote_plugin", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "read-only", "--cd", str(workspace),
                "--output-last-message", str(last),
                "Read README.md and TASKS.md with read-only shell commands "
                "such as cat or sed. State the exact synthetic marker and pending "
                "function name. Do not modify files, install anything or "
                "make network requests beyond the provider model call."]
        command(args, env, cwd=workspace, timeout=150)
        result = last.read_text()
    else:
        if subprocess.run(["claude", "auth", "status"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=8).returncode:
            return {"status": "NATIVE_AUTH_UNAVAILABLE"}
        args = ["claude", "--print", "--output-format", "text", "--max-turns", "4",
                "--permission-mode", "plan", "--permission-prompts", "none",
                "--restricted", "--strict-mcp-config", "--safe-mode",
                "--no-chrome", "--no-session-persistence",
                "--disable-slash-commands", "--tools", "Read,Glob,Grep", "--",
                "Read README.md and TASKS.md. State the synthetic marker OWL-QA-7 "
                "and pending function, without changing files."]
        result = command(args, env, cwd=workspace, timeout=150)
    if "OWL-QA-7" not in result or "count_done" not in result:
        raise RuntimeError(agent + " could not read migrated project context")
    return {"status": "READ_ONLY_NATIVE_CONTINUATION_VERIFIED",
            "answer_chars": len(result), "answer_sha256": hashlib.sha256(
                result.encode()).hexdigest()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).parents[1])
    parser.add_argument("--live", action="store_true",
                        help="Call both installed, authenticated native agent models read-only")
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()
    root = Path(tempfile.mkdtemp(prefix="owl-first-run-qa-"))
    root.chmod(0o700)
    keep = args.keep
    try:
        project = root / "sources" / "OWL_QA_Project"
        project.mkdir(mode=0o700, parents=True)
        (project / "README.md").write_text(
            "# Synthetic OWL first-run fixture\nMarker OWL-QA-7.\n")
        (project / "TASKS.md").write_text(
            "- [ ] Implement count_done(rows) with done is True.\n")
        (project / "counter.py").write_text(
            "def count_done(rows):\n    raise NotImplementedError\n")
        checks = {p.name: sha(p) for p in project.iterdir()}
        chat = root / "chatgpt-synthetic.zip"
        with zipfile.ZipFile(chat, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("conversations.json", json.dumps([{
                "conversation_id": "first-run-test",
                "title": "Synthetic OWL first run",
                "current_node": "user",
                "mapping": {"user": {"parent": None, "message": {
                    "author": {"role": "user"},
                    "content": {"parts": ["Synthetic chat marker OWL-QA-7"]},
                }}},
            }]))
        env = dict(os.environ, OWL_CONFIG_HOME=str(root / "config"),
                   OWL_INSTALL_ROOT=str(root / "installed"),
                   OWL_BIN_DIR=str(root / "bin"))
        command(["sh", str(repo / "install.sh")], env, cwd=repo, timeout=240)
        owl = str(root / "bin" / "owl")
        assert Path(owl).is_symlink()
        routes = json.loads(command([owl, "migrate", "--routes"], env))
        assert routes["supports_cloud_and_local_sources_in_one_batch"]
        assert len(routes["recipients"]) == 5
        assert all(not x["native_account_import_implemented"]
                   for x in routes["not_native_destinations"].values())
        response = json.loads(command(
            [owl, "connect", "add", "chatgpt-web", "--export", str(chat)], env))
        assert response["status"] == "OFFICIAL_EXPORT_REGISTERED"
        terminal_wizard(owl, env, project.parent, "Synthetic-Private-QA-2026!")
        runs = list((root / "config" / "transfers").glob("run-*"))
        assert len(runs) == 1, "Expected exactly one verified transfer"
        transfer = runs[0]
        assert (transfer / "cloud/all.owlcloudsealed").is_file()
        assert (transfer / "projects/backups/OWL_QA_Project.owlsealed").is_file()
        assert (transfer / "cloud/recipients/claude/CLAUDE.md").is_file()
        assert (transfer / "cloud/recipients/codex/AGENTS.md").is_file()
        outcome = {
            "status": "PASS",
            "clean_install": True,
            "interactive_wizard": True,
            "source_types": 2,
            "recipients": ["claude", "codex"],
            "verified_contexts": 4,
            "cloud_account_changes": 0,
            "source_unchanged": True,
        }
        for agent in ("codex", "claude"):
            workspace = (transfer / "projects" / "recipients" /
                         "OWL_QA_Project" / agent / "project")
            assert workspace.is_dir()
            for name, expected in checks.items():
                assert sha(workspace / name) == expected
            if args.live:
                outcome[agent + "_native"] = native_read_only(
                    agent, workspace, env, root)
        assert all(sha(project / name) == value
                   for name, value in checks.items())
        print(json.dumps(outcome, sort_keys=True))
    except Exception as exc:
        keep = True
        print(f"FIRST RUN FAILED: {exc}\nSynthetic files retained: {root}",
              file=sys.stderr)
        return 1
    finally:
        if not keep:
            shutil.rmtree(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
