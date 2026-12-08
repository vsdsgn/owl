#!/usr/bin/env python3
"""Native OpenCode task continuation, with a synthetic OWL-imported fixture only.

Offline mode verifies project encryption/import. --live opts in to one model
call using an isolated OpenCode runtime and a deny-all-but-target tool policy.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from workledger.library_migration import migrate, verify_library


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument("--live", action="store_true")
    cli.add_argument("--keep", action="store_true")
    cli.add_argument("--model", default="opencode/beam-free")
    cli.add_argument("--timeout", type=int, default=110)
    args = cli.parse_args(argv)
    root = Path(tempfile.mkdtemp(prefix="owl-oc-task-qa-")).resolve()
    root.chmod(0o700)
    keep = args.keep
    try:
        source = root / "sources" / "OpenCodeTask"
        source.mkdir(mode=0o700, parents=True)
        (source / "README.md").write_text(
            "# Synthetic task\nImplement count_done(rows) where done is True.\n")
        (source / "TASKS.md").write_text(
            "- [ ] Implement count_done(rows) and pass test_counter.py\n")
        (source / "counter.py").write_text(
            "def count_done(rows):\n    raise NotImplementedError\n")
        (source / "test_counter.py").write_text(
            "import unittest\nfrom counter import count_done\n"
            "class CounterTest(unittest.TestCase):\n"
            "    def test_only_bool_true(self):\n"
            "        self.assertEqual(count_done([{'done': True}, "
            "{'done': False}, {'done': 1}]), 1)\n"
            "    def test_empty(self):\n"
            "        self.assertEqual(count_done([]), 0)\n")
        original = {p.name: sha(p) for p in source.iterdir()}
        password = "Synthetic-OWL-OpenCode-task-2026"
        output = root / "transfer"
        migrate(source.parent, output, ["opencode"], "Implement count_done",
                password, approve_destinations=True,
                acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        assert verify_library(output, password)["recipient_workspaces"] == 1
        workspace = output / "recipients" / "OpenCodeTask" / "opencode" / "project"
        assert (workspace / "AGENTS.md").is_file()
        assert all(sha(workspace / name) == value
                   for name, value in original.items())
        summary = {
            "status": "PASS", "recipient": "opencode",
            "offline_verified": True, "model_called": args.live,
            "native_session_resumed": False,
        }
        if args.live:
            if shutil.which("opencode") is None:
                raise RuntimeError("OpenCode CLI unavailable")
            for name in ("home", "config", "data", "cache", "state"):
                (root / name).mkdir(mode=0o700)
            env = {name: value for name, value in os.environ.items()
                   if name in ("PATH", "LANG", "TMPDIR", "TERM")}
            env.update({
                "HOME": str(root / "home"),
                "XDG_CONFIG_HOME": str(root / "config"),
                "XDG_DATA_HOME": str(root / "data"),
                "XDG_CACHE_HOME": str(root / "cache"),
                "XDG_STATE_HOME": str(root / "state"),
                "OPENCODE_DISABLE_AUTOUPDATE": "true",
                "OPENCODE_DISABLE_SHARE": "true",
                "NO_COLOR": "1",
            })
            exact = str(workspace / "counter.py")
            env["OPENCODE_CONFIG_CONTENT"] = json.dumps({
                "permission": {
                    "*": "deny",
                    "read": "allow",
                    "glob": "allow",
                    "grep": "allow",
                    "edit": {"*": "deny", "counter.py": "allow", exact: "allow",
                             exact.lstrip("/"): "allow"},
                    "bash": "deny",
                    "webfetch": "deny",
                    "websearch": "deny",
                    "external_directory": "deny",
                    "task": "deny",
                },
            })
            prompt = (
                "Read README.md, TASKS.md, counter.py and test_counter.py. "
                "Implement count_done(rows) only by editing counter.py. "
                "Count a row exactly when row.get('done') is True, not when "
                "it is integer 1. Do not edit any other file; do not run "
                "shell, web, MCP or other tools. Tests will run independently.")
            process = subprocess.run(
                ["opencode", "run", "--pure", "--agent", "build",
                 "--model", args.model, "--format", "json", prompt],
                cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=args.timeout)
            errors = []
            for line in process.stdout.splitlines():
                try:
                    event = json.loads(line)
                    if event.get("type") == "error":
                        error = event.get("error") or {}
                        errors.append(error.get("name", "provider-error"))
                except ValueError:
                    continue
            changed = sorted(name for name in original
                             if sha(workspace / name) != original[name])
            extras = sorted(p.relative_to(workspace).as_posix()
                            for p in workspace.rglob("*") if p.is_file()
                            and p.relative_to(workspace).as_posix()
                            not in set(original) | {"AGENTS.md", "CLAUDE.md",
                                                  "OWL_EXPORT_MANIFEST.json",
                                                  "OWL_IMPORT_RECEIPT.json"})
            test = subprocess.run(
                [sys.executable, "-m", "unittest", "test_counter"],
                cwd=workspace, capture_output=True, text=True, timeout=15)
            summary.update({
                "model_exit": process.returncode,
                "provider_errors": errors[:3],
                "changed_files": changed,
                "independent_tests_pass": test.returncode == 0,
                "extra_files": extras,
            })
            if (process.returncode != 0 or errors or
                    changed != ["counter.py"] or extras or test.returncode):
                raise AssertionError("OpenCode task incomplete: " +
                                     json.dumps(summary, sort_keys=True))
        assert all(sha(source / name) == value
                   for name, value in original.items())
        summary["original_unchanged"] = True
        print(json.dumps(summary, sort_keys=True))
        return 0
    except Exception as exc:
        keep = True
        print("OPENCODE_TASK_QA_FAILED: " + str(exc), file=sys.stderr)
        print("Synthetic folder retained: " + str(root), file=sys.stderr)
        return 1
    finally:
        if not keep:
            shutil.rmtree(root)


if __name__ == "__main__":
    sys.exit(main())
