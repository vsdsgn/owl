#!/usr/bin/env python3
"""Synthetic OWL -> Gemini context and optional write-continuation acceptance test.

By default it makes NO model calls. --live permits one authenticated Gemini CLI
model call, with an explicit deny-all tool policy except read tools and editing
the exact counter.py in the disposable destination. It never reads real projects.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from workledger.library_migration import migrate, verify_library


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fixture(project):
    project.mkdir(mode=0o700, parents=True)
    (project / "README.md").write_text(
        "# Synthetic task handoff\nImplement count_done(rows) counting rows "
        "where done is exactly True.\n", encoding="utf-8")
    (project / "TASKS.md").write_text(
        "- [ ] Implement count_done(rows) and make the tests pass.\n", encoding="utf-8")
    (project / "counter.py").write_text(
        "def count_done(rows):\n    raise NotImplementedError\n", encoding="utf-8")
    (project / "test_counter.py").write_text(
        "import unittest\nfrom counter import count_done\n"
        "class CounterTest(unittest.TestCase):\n"
        "    def test_true_only(self):\n"
        "        self.assertEqual(count_done([{'done': True}, {'done': False}, "
        "{'done': 1}]), 1)\n"
        "    def test_empty(self):\n"
        "        self.assertEqual(count_done([]), 0)\n"
        "if __name__ == '__main__': unittest.main()\n", encoding="utf-8")


def safe_policy(path, counter):
    pattern = '"file_path":"(?:counter\\.py|' + re.escape(counter.as_posix()) + ')"'
    data = (
        '[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 800\n\n'
        '[[rule]]\ntoolName = ["read_file", "glob", "grep_search", "list_directory"]\n'
        'decision = "allow"\npriority = 900\n\n'
        '[[rule]]\ntoolName = ["replace", "write_file"]\n'
        "argsPattern = '''" + pattern + "'''\n"
        'decision = "allow"\npriority = 900\n'
    )
    tomllib.loads(data)
    path.write_text(data, encoding="utf-8")
    path.chmod(0o600)


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument("--live", action="store_true",
                     help="Invoke signed-in Gemini (provider usage possible), "
                          "with only exact counter.py edits permitted")
    cli.add_argument("--keep", action="store_true",
                     help="Keep disposable QA data for inspection")
    args = cli.parse_args(argv)
    root = Path(tempfile.mkdtemp(prefix="owl-gemini-task-qa-"))
    root.chmod(0o700)
    keep = args.keep
    try:
        source = root / "sources" / "GeminiTask"
        fixture(source)
        original = {p.name: digest(p) for p in source.iterdir()}
        password = "Synthetic-Gemini-Task-Test-2026!"
        transfer = root / "transfer"
        migrate(source.parent, transfer, ["gemini"],
                "Implement the synthetic function in a new local workspace",
                password, approve_destinations=True,
                acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        result = verify_library(transfer, password)
        if result["recipient_workspaces"] != 1:
            raise AssertionError("OWL recipient verification failed")
        workspace = transfer / "recipients" / "GeminiTask" / "gemini" / "project"
        if not (workspace / "GEMINI.md").is_file():
            raise AssertionError("Gemini bootstrap missing")
        if any(digest(workspace / name) != value for name, value in original.items()):
            raise AssertionError("copied source content differs")
        report = {
            "status": "PASS", "source": "synthetic-only", "recipient": "gemini",
            "encrypted_backup_verified": True, "context_files_copied": len(original),
            "native_session_restored": False, "model_called": args.live,
            "original_source_unchanged": True,
        }
        if args.live:
            if not shutil.which("gemini"):
                raise RuntimeError("Gemini CLI must be installed and signed in")
            policy = root / "qa-policy.toml"
            safe_policy(policy, workspace / "counter.py")
            goal = (
                "Read README.md, TASKS.md and counter.py, then implement "
                "count_done(rows) in counter.py only. Count entries when done "
                "is exactly True. Do not edit any other file or run shell "
                "commands, plugins, MCP tools or web tools."
            )
            call = subprocess.run(
                ["gemini", "--skip-trust", "--approval-mode", "auto_edit",
                 "--policy", str(policy), "--prompt", goal,
                 "--output-format", "text"],
                cwd=workspace, env={**os.environ, "NO_COLOR": "1"},
                stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=100)
            if call.returncode:
                raise RuntimeError(
                    "Gemini returned " + str(call.returncode)
                    + " (stderr ends: " + call.stderr[-300:] + ")")
            changed = sorted(
                name for name, sha in original.items()
                if digest(workspace / name) != sha)
            extra = sorted(
                p.relative_to(workspace).as_posix()
                for p in workspace.rglob("*") if p.is_file()
                and p.relative_to(workspace).as_posix() not in
                set(original) | {"GEMINI.md", "CLAUDE.md", "AGENTS.md",
                                 "OWL_EXPORT_MANIFEST.json",
                                 "OWL_IMPORT_RECEIPT.json"})
            if changed != ["counter.py"] or extra:
                raise AssertionError("unexpected workspace changes: "
                                     + repr(changed) + "/" + repr(extra))
            tests = subprocess.run(
                [sys.executable, "-m", "unittest", "test_counter"],
                cwd=workspace, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=15)
            if tests.returncode:
                raise AssertionError("independent test failure: "
                                     + tests.stderr[-400:])
            report["changed_files"] = changed
            report["independent_test_passed"] = True
            report["task_execution_verified"] = True
        report["original_source_unchanged"] = all(
            digest(source / name) == value for name, value in original.items())
        if not report["original_source_unchanged"]:
            raise AssertionError("original source unexpectedly modified")
        print(json.dumps(report, sort_keys=True))
        return 0
    except Exception as exc:
        keep = True
        print("GEMINI_HANDOFF_QA_FAILED: " + str(exc), file=sys.stderr)
        print("Synthetic QA folder retained: " + str(root), file=sys.stderr)
        return 1
    finally:
        if not keep:
            shutil.rmtree(root)


if __name__ == "__main__":
    sys.exit(main())
