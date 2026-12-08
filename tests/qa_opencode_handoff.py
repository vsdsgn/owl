#!/usr/bin/env python3
"""OpenCode acceptance: OWL verified local handoff, optionally native model read.

Default is offline; --live uses a free OpenCode model against synthetic files.
No real user projects or chat histories are collected, and no edits are permitted.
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


def hash_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv=None):
    cli = argparse.ArgumentParser()
    cli.add_argument("--live", action="store_true", help="Call OpenCode free model")
    cli.add_argument("--keep", action="store_true", help="Keep synthetic QA folder")
    args = cli.parse_args(argv)
    root = Path(tempfile.mkdtemp(prefix="owl-opencode-handoff-"))
    root.chmod(0o700)
    keep = args.keep
    try:
        project = root / "sources" / "OpenCodeQA"
        project.mkdir(parents=True, mode=0o700)
        (project / "README.md").write_text(
            "# Synthetic import\nMarker: OWL-OC-SYNTHETIC-617\n")
        (project / "TASKS.md").write_text(
            "- [ ] Implement count_done_owl_test(items)\n")
        (project / "code.py").write_text(
            "def count_done_owl_test(items):\n    raise NotImplementedError\n")
        hashes = {p.name: hash_file(p) for p in project.iterdir()}
        password = "synthetic-open-code-qa-only-2026"
        transfer = root / "transfer"
        migrate(project.parent, transfer, ["opencode"], "Inspect imported files",
                password, approve_destinations=True,
                acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        proof = verify_library(transfer, password)
        if proof["recipient_workspaces"] != 1:
            raise AssertionError("recipient validation failed")
        target = transfer / "recipients" / project.name / "opencode" / "project"
        if not (target / "AGENTS.md").is_file():
            raise AssertionError("OpenCode entrypoint not copied")

        result = {"status": "PASS", "source": "synthetic", "recipient": "opencode",
                  "model_called": args.live, "archive_verified": True,
                  "native_session_restored": False}
        if args.live:
            if not shutil.which("opencode"):
                raise RuntimeError("OpenCode CLI not installed")
            for name in ("home", "config", "data", "cache", "state"):
                (root / name).mkdir(mode=0o700)
            env = {key: value for key, value in os.environ.items()
                   if key in ("PATH", "LANG", "LC_ALL", "TMPDIR", "TERM")}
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
            env["OPENCODE_CONFIG_CONTENT"] = json.dumps({"permission": {
                "read": "allow", "edit": "deny", "bash": "deny",
                "webfetch": "deny", "websearch": "deny",
                "external_directory": "deny"}})
            prompt = (
                "Read README.md and TASKS.md in the current copied project "
                "with your read tool. In the answer quote the exact unique OWL "
                "marker and pending function name. Do not change files.")
            run = subprocess.run(
                ["opencode", "run", "--pure", "--agent", "plan", "--model",
                 "opencode/beam-free", "--format", "json", prompt],
                cwd=target, env=env, stdin=subprocess.DEVNULL,
                capture_output=True, text=True, timeout=110)
            answers, errors = [], []
            for line in run.stdout.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                part = event.get("part") or {}
                if isinstance(part, dict) and part.get("type") == "text":
                    answers.append(str(part.get("text", "")))
                if event.get("type") == "error":
                    errors.append((event.get("error") or {}).get("name", "error"))
            reply = "\n".join(answers)
            result.update({
                "model_exit": run.returncode,
                "marker_found": "OWL-OC-SYNTHETIC-617" in reply,
                "task_found": "count_done_owl_test" in reply,
                "provider_errors": errors[:3],
            })
            if (run.returncode != 0 or errors or not result["marker_found"]
                    or not result["task_found"]):
                raise AssertionError("OpenCode could not verify imported context: "
                                     + json.dumps(result, sort_keys=True))
        if not all(hash_file(project / name) == value and
                   hash_file(target / name) == value
                   for name, value in hashes.items()):
            raise AssertionError("original or destination changed")
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        keep = True
        print("OPENCODE_QA_FAILED: " + str(exc), file=sys.stderr)
        print("Synthetic QA folder retained: " + str(root), file=sys.stderr)
        return 1
    finally:
        if not keep:
            shutil.rmtree(root)


if __name__ == "__main__":
    sys.exit(main())
