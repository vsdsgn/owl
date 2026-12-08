"""Static capability inventory for an OWL project.

A copied skill definition, workflow, agent settings or task document is NOT a
running agent/skill/automation/task object. Inspect *only* vetted source paths.
Never execute imported files, follow links, read user-global configuration or
contact providers. JSON reports are counts and grounded paths, not promises.
"""
import argparse
import json
import stat
from pathlib import Path

from .auto_cli import scan_project
from .portable import canonical, digest

SCHEMA = "owl-static-capability-inventory-1"
INVENTORY_FILE = "OWL_CAPABILITY_INVENTORY.json"
OWN_METADATA = frozenset((
    INVENTORY_FILE,
    "OWL_EXPORT_MANIFEST.json",
    "OWL_IMPORT_RECEIPT.json",
    "OWL_HANDOFF_CONTEXT.json",
    "OWL_HANDOFF_HISTORY.md",
    "OWL_HANDOFF_TASK.json",
    "OWL_ORIGINAL_AGENT_INSTRUCTIONS.md",
    "OWL_TRANSFER_GAPS.md",
))
AGENT_FILES = frozenset(("CLAUDE.md", "AGENTS.md", "GEMINI.md"))
TASK_FILES = frozenset((
    "TASKS.md", "TODO.md", "BACKLOG.md", "tasks.json", "todo.json",
    "backlog.md", "PLAN.md", "ROADMAP.md",
))


def _kind(name):
    parts = Path(name).parts
    leaf = parts[-1]
    lower = name.lower()
    if name in AGENT_FILES:
        return "agent_instructions"
    if len(parts) >= 3 and parts[0] in (".claude", ".agents", ".codex", ".gemini") and (
            parts[1] == "skills" or parts[1] == "agents"):
        return "skill_or_agent_definitions"
    if leaf == "SKILL.md":
        return "skill_or_agent_definitions"
    if leaf in TASK_FILES:
        return "task_documents"
    if len(parts) >= 3 and parts[:2] == (".github", "workflows"):
        return "workflow_definitions"
    if lower.endswith((".workflow.yml", ".workflow.yaml")):
        return "workflow_definitions"
    if leaf in (".mcp.json", "mcp.json", "mcp-config.json",
                "settings.json", "config.toml") and (
                    len(parts) == 1 or parts[0].startswith(".")):
        return "tool_or_agent_config"
    if leaf in ("README.md", "CHANGELOG.md", "LICENSE"):
        return "project_documentation"
    return "other_project_files"


def _paths(root):
    root = Path(root).absolute()
    if not root.is_dir() or root.is_symlink():
        raise ValueError("inventory source must be an ordinary project directory")
    names, excluded = scan_project(root, _generated_history=True)
    return root, [name for name in names if name not in OWN_METADATA], excluded


def describe(root):
    """Report only files OWL's conservative exporter would actually copy."""
    directory, names, excluded = _paths(root)
    groups = {}
    entries = []
    for name in names:
        p = directory / name
        if p.is_symlink() or not stat.S_ISREG(p.lstat().st_mode):
            raise ValueError("symlink or non-file in capability inventory")
        kind = _kind(name)
        groups[kind] = groups.get(kind, 0) + 1
        # File hashes are grounded in the copied bytes. These are not auth
        # tokens or interactive/executable state and cannot prove runtime use.
        entries.append({
            "path": name,
            "category": kind,
            "sha256": digest(p.read_bytes()),
            "static_definition_copied": True,
            "native_runtime_restored": False,
        })
    return {
        "schema": SCHEMA,
        "status": "STATIC_CAPABILITY_INVENTORY_ONLY",
        "files": entries,
        "counts": dict(sorted(groups.items())),
        "total_files": len(entries),
        "excluded": excluded,
        "native_cloud_task_objects_created": 0,
        "native_skills_installed": 0,
        "running_automations_restored": 0,
        "credentials_migrated": False,
        "source_global_settings_migrated": False,
        "paperclip_required": False,
        "network_calls": 0,
        "limitations": [
            "Project files are static; no skills, hooks or automations have been executed.",
            "User-global CLI settings, plugins and credentials are not imported.",
            "Files omitted by conservative scan are excluded, not silently migrated.",
            "Workflows copied as files do not recreate scheduler registrations.",
        ],
    }


def summarize(report):
    return {
        "schema": SCHEMA,
        "status": report["status"],
        "total_files": report["total_files"],
        "counts": report["counts"],
        "excluded": report["excluded"],
        "skills_installed": report["native_skills_installed"],
        "automations_restored": report["running_automations_restored"],
        "credentials_migrated": report["credentials_migrated"],
        "network_calls": report["network_calls"],
    }


def verify_inventory(root, expected):
    actual = describe(root)
    # Generated target instructions may replace original agent files; the
    # inventory is created before that modification, so compare only against
    # original verified-import directory when rechecking.
    if actual != expected:
        raise ValueError("capability inventory does not match copied source")
    return summarize(actual)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="owl inspect")
    parser.add_argument("--project", required=True)
    parser.add_argument("--details", action="store_true",
                        help="Include the paths and hashes of all static files")
    args = parser.parse_args(argv)
    report = describe(args.project)
    print(json.dumps(report if args.details else summarize(report), sort_keys=True))


if __name__ == "__main__":
    main()
