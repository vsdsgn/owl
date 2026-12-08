"""Opt-in snapshot of inert user-global agent skill definitions and MCP names.

Never export credentials, executable hooks, MCP commands, URLs, environment
values, global settings bytes, or activate anything in a target agent.
"""
import argparse
import json
import re
import shutil
import stat
import tomllib
from pathlib import Path

from .portable import canonical, _decode, digest

SCHEMA = "owl-user-global-definitions-1"
READY_SCHEMA = "owl-user-global-definitions-ready-1"
MAX_SKILLS = 64
MAX_SCAN_DIRS = 256
MAX_DOC = 128 * 1024
MAX_TOTAL = 1024 * 1024
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
RISK = re.compile(
    r"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{12,}|"
    r"gh[pousr]_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{20,})\b|"
    r"(?:api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*[\"\'][^\"\']{6,})"
)
PROVIDERS = ("claude", "codex", "gemini")
SKILL_LOCATIONS = {
    "claude": (".claude/skills",),
    "codex": (".codex/skills", ".agents/skills"),
    "gemini": (".gemini/skills",),
}
CONFIG_LOCATION = {
    "claude": (".claude/settings.json", "mcpServers"),
    "codex": (".codex/config.toml", "mcp_servers"),
    "gemini": (".gemini/settings.json", "mcpServers"),
}


def _regular(path, max_size, root):
    # Refuse symlinks *inside* the opt-in trust root. macOS may legitimately
    # expose /var as a symlink to /private/var above that root.
    path = Path(path).absolute()
    root = Path(root).absolute()
    try:
        relative = path.relative_to(root)
        if not relative.parts:
            return None
        member = root
        for component in relative.parts:
            member = member / component
            if member.is_symlink():
                return None
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size > max_size):
            return None
        import os
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        try:
            current = os.fstat(fd)
            if (not stat.S_ISREG(current.st_mode) or current.st_nlink != 1
                    or current.st_size > max_size
                    or (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino)):
                return None
            with os.fdopen(fd, "rb", closefd=False) as file:
                raw = file.read(max_size + 1)
            return raw if len(raw) <= max_size else None
        finally:
            os.close(fd)
    except (FileNotFoundError, PermissionError, OSError):
        return None


def _safe_name(name):
    return bool(SAFE_NAME.fullmatch(name)) and name not in (".", "..")


def _config_summary(root, provider):
    rel, key = CONFIG_LOCATION[provider]
    raw = _regular(root / rel, MAX_DOC, root)
    if raw is None:
        return {"available": False, "mcp": [], "unreadable": False}
    try:
        obj = tomllib.loads(raw.decode("utf-8")) if rel.endswith(".toml") else json.loads(raw)
        if not isinstance(obj, dict):
            raise ValueError("invalid config")
        servers = obj.get(key, {})
        if not isinstance(servers, dict):
            raise ValueError("invalid MCP keys")
        result = []
        for name, entry in sorted(servers.items()):
            if (not isinstance(name, str) or not _safe_name(name)
                    or RISK.search(name)):
                continue
            if not isinstance(entry, dict):
                continue
            hint = "command" if isinstance(entry.get("command"), str) else (
                "remote" if isinstance(entry.get("url"), str) else "unspecified")
            result.append({"name": name, "transport_hint": hint,
                           "requires_reauthorization": True,
                           "command_or_url_transferred": False})
        return {"available": True, "mcp": result[:64], "unreadable": False}
    except (UnicodeError, ValueError, json.JSONDecodeError):
        return {"available": True, "mcp": [], "unreadable": True}


def collect(home, providers):
    home = Path(home).expanduser().absolute()
    if home.is_symlink() or not home.is_dir():
        raise ValueError("global skills root must be a non-symlinked directory")
    if (not providers or len(set(providers)) != len(providers)
            or any(p not in PROVIDERS for p in providers)):
        raise ValueError("supported distinct global sources required")
    documents = {}
    skills = []
    counts = {"missing_or_unsafe": 0, "credentials_risk_rejected": 0,
              "oversize_or_limit": 0}
    total = 0
    for provider in sorted(providers):
        for rel in SKILL_LOCATIONS[provider]:
            location = home / rel
            if not location.is_dir() or location.is_symlink():
                continue
            candidates = []
            for item in location.iterdir():
                if len(candidates) >= MAX_SCAN_DIRS:
                    raise ValueError("user-global skill directory exceeds safe scan limit")
                candidates.append(item)
            for item in sorted(candidates, key=lambda x: x.name):
                if not _safe_name(item.name) or not item.is_dir() or item.is_symlink():
                    counts["missing_or_unsafe"] += 1
                    continue
                path = item / "SKILL.md"
                raw = _regular(path, MAX_DOC, home)
                if raw is None:
                    counts["missing_or_unsafe"] += 1
                    continue
                try:
                    content = raw.decode("utf-8")
                except UnicodeError:
                    counts["missing_or_unsafe"] += 1
                    continue
                if RISK.search(content):
                    counts["credentials_risk_rejected"] += 1
                    continue
                if len(skills) >= MAX_SKILLS or total + len(raw) > MAX_TOTAL:
                    counts["oversize_or_limit"] += 1
                    continue
                # User-global definitions are placed outside the live agent
                # project, and are not installed or made active by OWL.
                dest = f"skills/{provider}/{len(skills):03d}-{item.name}/SKILL.md"
                documents[dest] = raw
                skills.append({"provider": provider, "name": item.name,
                               "source_root": rel, "path": dest,
                               "sha256": digest(raw),
                               "activated": False})
                total += len(raw)
    configs = {p: _config_summary(home, p) for p in sorted(providers)}
    return {
        "schema": SCHEMA, "status": "INERT_USER_GLOBAL_SNAPSHOT",
        "providers": sorted(providers), "skills": skills,
        "mcp": configs, "excluded": counts, "total_skill_bytes": total,
        "global_settings_content_copied": False,
        "global_config_credentials_transferred": False,
        "skill_contents_guaranteed_secret_free": False,
        "skills_installed": 0, "mcp_connected": 0,
        "automations_restored": 0, "network_calls": 0,
        "limitations": "Only safe-looking SKILL.md copied. Script/resource files and global settings bytes omitted. Secret checks are heuristic, not a privacy guarantee.",
    }, documents


def preview(home, providers):
    manifest, _ = collect(home, providers)
    # Avoid printing private skill/MCP labels in default preview.
    return {"status": manifest["status"],
            "providers": manifest["providers"],
            "skill_definitions": len(manifest["skills"]),
            "mcp_server_names_only": sum(len(x["mcp"]) for x in manifest["mcp"].values()),
            "unreadable_config_files": sum(x["unreadable"] for x in manifest["mcp"].values()),
            "excluded": manifest["excluded"],
            "skills_installed": 0, "mcp_connected": 0, "automations_restored": 0,
            "global_config_credentials_exported": False,
        "skill_contents_guaranteed_secret_free": False,
        "network_calls": 0}


def snapshot(home, providers, output, *, acknowledge_private_config=False):
    if acknowledge_private_config is not True:
        raise ValueError("explicit permission to inspect user-global definitions required")
    output = Path(output).expanduser().absolute()
    if output.exists() or output.is_symlink() or not output.parent.is_dir():
        raise FileExistsError("fresh inert definitions directory required")
    manifest, docs = collect(home, providers)
    output.mkdir(mode=0o700)
    completed = False
    try:
        (output / "GLOBAL_CAPABILITIES.json").write_bytes(canonical(manifest))
        for name, raw in docs.items():
            dest = output / name
            dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
            with dest.open("xb") as file:
                file.write(raw)
            dest.chmod(0o600)
        checks = {"GLOBAL_CAPABILITIES.json": digest((output / "GLOBAL_CAPABILITIES.json").read_bytes())}
        checks.update({name: digest(data) for name, data in docs.items()})
        (output / "READY.json").write_bytes(canonical({"schema": READY_SCHEMA, "files": checks}))
        for folder in output.rglob("*"):
            if folder.is_dir():
                folder.chmod(0o700)
        for file in (output / "READY.json", output / "GLOBAL_CAPABILITIES.json"):
            file.chmod(0o600)
        verify(output)
        completed = True
        return {"status": "VERIFIED_INERT_GLOBAL_DEFINITIONS",
                "destination": str(output), "skill_definitions": len(docs),
                "mcp_server_names_only": sum(len(x["mcp"]) for x in manifest["mcp"].values()),
                "global_config_credentials_transferred": False,
                "skill_contents_guaranteed_secret_free": False,
                "skills_installed": 0,
                "mcp_connected": 0, "automations_restored": 0,
                "user_review_required_before_activation": True}
    finally:
        if not completed and output.exists():
            shutil.rmtree(output)


def verify(directory):
    directory = Path(directory).expanduser().absolute()
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("snapshot directory unavailable")
    manifest_file = directory / "GLOBAL_CAPABILITIES.json"
    ready_file = directory / "READY.json"
    for p in (manifest_file, ready_file):
        if p.is_symlink() or not p.is_file() or p.stat().st_size > MAX_DOC:
            raise ValueError("invalid global snapshot manifest")
    manifest = _decode(manifest_file.read_bytes())
    ready = _decode(ready_file.read_bytes())
    if (not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA
            or manifest.get("global_config_credentials_transferred") is not False
            or manifest.get("skill_contents_guaranteed_secret_free") is not False
            or manifest.get("skills_installed") != 0
            or manifest.get("mcp_connected") != 0
            or manifest.get("automations_restored") != 0):
        raise ValueError("invalid global capability status")
    if (set(manifest) != {
            "schema", "status", "providers", "skills", "mcp", "excluded",
            "total_skill_bytes", "global_settings_content_copied",
            "global_config_credentials_transferred",
            "skill_contents_guaranteed_secret_free", "skills_installed",
            "mcp_connected", "automations_restored", "network_calls",
            "limitations"
         } or manifest["status"] != "INERT_USER_GLOBAL_SNAPSHOT"
         or manifest["global_settings_content_copied"] is not False
         or manifest["network_calls"] != 0
         or not isinstance(manifest["skills"], list)
         or len(manifest["skills"]) > MAX_SKILLS
         or not isinstance(manifest["providers"], list)
         or not manifest["providers"]
         or any(not isinstance(x, str) or x not in PROVIDERS
                for x in manifest["providers"])
         or len(set(manifest["providers"])) != len(manifest["providers"])
         or not isinstance(manifest["mcp"], dict)
         or type(manifest["total_skill_bytes"]) is not int
         or not 0 <= manifest["total_skill_bytes"] <= MAX_TOTAL
         or type(manifest["skills_installed"]) is not int
         or type(manifest["mcp_connected"]) is not int
         or type(manifest["automations_restored"]) is not int
         or set(manifest["mcp"]) != set(manifest["providers"])):
        raise ValueError("invalid global capability manifest")
    for provider, config in manifest["mcp"].items():
        if (not isinstance(config, dict)
                or set(config) != {"available", "mcp", "unreadable"}
                or type(config["available"]) is not bool
                or type(config["unreadable"]) is not bool
                or not isinstance(config["mcp"], list)
                or len(config["mcp"]) > 64):
            raise ValueError("invalid sanitized MCP list")
        for entry in config["mcp"]:
            if (not isinstance(entry, dict)
                    or set(entry) != {
                        "name", "transport_hint", "requires_reauthorization",
                        "command_or_url_transferred",
                    } or not isinstance(entry["name"], str)
                    or not _safe_name(entry["name"])
                    or entry["transport_hint"] not in ("command", "remote", "unspecified")
                    or entry["requires_reauthorization"] is not True
                    or entry["command_or_url_transferred"] is not False):
                raise ValueError("unsafe MCP metadata")
    expected = {"GLOBAL_CAPABILITIES.json": digest(manifest_file.read_bytes())}
    for index, row in enumerate(manifest["skills"]):
        if not isinstance(row, dict) or set(row) != {
                "provider", "name", "source_root", "path", "sha256", "activated"}:
            raise ValueError("invalid global skill entry")
        name = row["path"]
        if (not isinstance(name, str)
                or not isinstance(row["provider"], str)
                or row["provider"] not in manifest["providers"]
                or not isinstance(row["name"], str)
                or not _safe_name(row["name"])
                or not isinstance(row["source_root"], str)
                or row["source_root"] not in SKILL_LOCATIONS[row["provider"]]
                or name != f"skills/{row['provider']}/{index:03d}-{row['name']}/SKILL.md"
                or row["activated"] is not False):
            raise ValueError("unsafe global skill path")
        path = directory / name
        raw = _regular(path, MAX_DOC, directory)
        if raw is None or digest(raw) != row["sha256"]:
            raise ValueError("global skill definition changed")
        expected[name] = row["sha256"]
    expected_ready = {"schema": READY_SCHEMA, "files": expected}
    if ready != expected_ready:
        raise ValueError("global definitions ready manifest changed")
    seen = {"GLOBAL_CAPABILITIES.json", "READY.json"}
    for p in directory.rglob("*"):
        if p.is_symlink() or not (p.is_file() or p.is_dir()):
            raise ValueError("unsafe global snapshot item")
        if p.is_file():
            seen.add(p.relative_to(directory).as_posix())
    if seen != set(expected) | {"READY.json"}:
        raise ValueError("extra or missing global snapshot files")
    return {"status": "VERIFIED_INERT_GLOBAL_DEFINITIONS",
            "skill_definitions": len(manifest["skills"]),
            "mcp_server_names_only": sum(len(x["mcp"]) for x in manifest["mcp"].values()),
            "skills_installed": 0, "mcp_connected": 0,
            "automations_restored": 0, "global_config_credentials_transferred": False,
        "skill_contents_guaranteed_secret_free": False}


def main(argv=None):
    cli = argparse.ArgumentParser(prog="owl global")
    cmds = cli.add_subparsers(dest="action", required=True)
    scan = cmds.add_parser("preview")
    scan.add_argument("--from", dest="sources", choices=PROVIDERS, nargs="+", required=True)
    save = cmds.add_parser("snapshot")
    save.add_argument("--from", dest="sources", choices=PROVIDERS, nargs="+", required=True)
    save.add_argument("--destination", required=True)
    save.add_argument("--acknowledge-global-config", action="store_true")
    check = cmds.add_parser("verify")
    check.add_argument("directory")
    args = cli.parse_args(argv)
    if args.action == "preview":
        result = preview(Path.home(), args.sources)
    elif args.action == "snapshot":
        result = snapshot(Path.home(), args.sources, args.destination,
                          acknowledge_private_config=args.acknowledge_global_config)
    else:
        result = verify(args.directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
