"""OWl portable project capsule: static code/config/skills, never credentials.

Requires explicit file allowlist; any source runtime/session, secret or OAuth
material must remain in a separate controlled corporate backup. Restores a
new file tree only; does NOT run agents, redeploy, reinstall, or replay tools.
"""
import argparse
import json
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

from .portable import canonical, _decode, digest

SCHEMA = "owl-project-capsule-1"
MAX_FILES = 1000
MAX_SINGLE = 4 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
MAX_ZIP = 36 * 1024 * 1024
MAX_META = 256 * 1024
BAD_PARTS = {
    ".git", ".ssh", ".codex", ".venv", ".npm", ".cache", "node_modules",
    "data", "state", "secrets", "tmp", "dist", "build", "__pycache__",
}
BAD_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".sqlite", ".sqlite3", ".db",
    ".env", ".env.local", ".log", ".jsonl", ".session", ".age",
)
SECRET_VALUE_KEY = re.compile(
    r"(?:^|_)(?:TOKEN|SECRET|PASSWORD|API_KEY|PRIVATE_KEY)$", re.I)
TOKEN_PATTERN = re.compile(
    rb"(?:xox[bap]-[A-Za-z0-9-]{24,}|"
    rb"sk-ant-api03-[A-Za-z0-9_-]{32,}|"
    rb"gh[pousr]_[A-Za-z0-9]{30,}|"
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
ALLOWED_TOP_DOT = {".claude", ".env.example", ".gitlab-ci.yml", ".github",
                   ".gitignore", ".dockerignore"}
SAFE_DATA_TEMPLATE = "data/users.example.json"
FORBIDDEN_CREDENTIAL_FILES = {
    "users.json", "auth.json", "oauth.json", "tokens.json",
    "credentials.json", "atlassian-oauth.json", "figma-mcp-oauth.json",
}
FILES_PREFIX = "files/"
META_NAME = "manifest.json"
READY_NAME = "READY.json"


def _dir(path):
    p = Path(path).absolute()
    if not stat.S_ISDIR(p.lstat().st_mode):
        raise ValueError("unsafe project directory")
    return p


def _name(name):
    if (not isinstance(name, str) or not name or len(name) > 360 or
            name.startswith("/") or "\\" in name or "\x00" in name or
            any(ord(c) < 32 for c in name)):
        raise ValueError("unsafe project path")
    parts = name.split("/")
    if (any(p in ("", ".", "..") or
              (p in BAD_PARTS and name != SAFE_DATA_TEMPLATE)
              for p in parts) or
            (parts[0].startswith(".") and parts[0] not in ALLOWED_TOP_DOT) or
            name.endswith(BAD_SUFFIXES) or
            name.lower().endswith((".env.production", ".env.development")) or
            (".env" in parts and name != ".env.example") or
            parts[-1].lower() in FORBIDDEN_CREDENTIAL_FILES):
        raise ValueError("secret-bearing or unsupported project path")
    if name == ".env.example":
        return name
    # Disallow other hidden regular files unless an established source
    # control/config convention needs them (.claude/skills etc).
    if any(p.startswith(".") for p in parts[1:]):
        raise ValueError("unsupported hidden project file")
    return name


def _read(root, name):
    root = _dir(root)
    name = _name(name)
    current = root
    for part in name.split("/")[:-1]:
        current = current / part
        if not stat.S_ISDIR(current.lstat().st_mode):
            raise ValueError("symlink or non-directory in project path")
    p = current / name.split("/")[-1]
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_SINGLE or st.st_nlink != 1:
        raise ValueError("unsafe, linked or oversized project file")
    fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        actual = os.fstat(fd)
        if not stat.S_ISREG(actual.st_mode) or actual.st_size > MAX_SINGLE or actual.st_nlink != 1:
            raise ValueError("unsafe file after open")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(MAX_SINGLE + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_SINGLE:
        raise ValueError("oversized project file")
    if TOKEN_PATTERN.search(data):
        raise ValueError("suspected embedded credentials: fail closed")
    if name == ".env.example":
        for line in data.decode("utf-8").splitlines():
            match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
            if match and SECRET_VALUE_KEY.search(match.group(1)) and match.group(2).strip():
                raise ValueError("nonempty credential value in .env.example")
    return data, bool(actual.st_mode & stat.S_IXUSR)


def _read_small(p, cap):
    path = Path(p)
    if not stat.S_ISREG(path.lstat().st_mode) or path.stat().st_size > cap:
        raise ValueError("unsafe or oversized manifest")
    with path.open("rb") as stream:
        return stream.read(cap + 1)


def _allowlist(paths):
    if (not isinstance(paths, list) or not 1 <= len(paths) <= MAX_FILES or
            any(not isinstance(n, str) for n in paths)):
        raise ValueError("explicit 1..1000 file allowlist required")
    normalized = [_name(n) for n in paths]
    if len(set(normalized)) != len(normalized):
        raise ValueError("duplicate project file")
    if "CLAUDE.md" not in normalized:
        raise ValueError("new Claude recipient needs explicit CLAUDE.md")
    return sorted(normalized)


def _contents_from_zip(capsule):
    p = Path(capsule)
    if not stat.S_ISREG(p.lstat().st_mode) or p.stat().st_size > MAX_ZIP:
        raise ValueError("unsafe or oversized capsule")
    with zipfile.ZipFile(p, "r") as z:
        names = z.namelist()
        if len(names) != len(set(names)) or len(names) > MAX_FILES + 2:
            raise ValueError("duplicate or oversized capsule entries")
        if META_NAME not in names or READY_NAME not in names:
            raise ValueError("missing capsule receipts")
        def fetch(name, cap):
            info = z.getinfo(name)
            if info.is_dir() or info.file_size > cap or info.compress_size > MAX_ZIP:
                raise ValueError("unsafe capsule entry")
            return z.read(name)
        meta = _decode(fetch(META_NAME, MAX_META))
        if (not isinstance(meta, dict) or set(meta) != {
                "schema", "files", "capabilities", "network_calls", "tool_replay",
                "account_auth_transferred", "native_agent_resumed"} or
                meta["schema"] != SCHEMA or
                meta["network_calls"] != 0 or
                meta["tool_replay"] is not False or
                meta["account_auth_transferred"] is not False or
                meta["native_agent_resumed"] is not False):
            raise ValueError("invalid capsule semantics")
        items = meta["files"]
        if not isinstance(items, list) or not items:
            raise ValueError("missing project files")
        try:
            file_paths = _allowlist([e["path"] for e in items])
        except (KeyError, TypeError) as err:
            raise ValueError("invalid capsule entries") from err
        if file_paths != [e["path"] for e in items]:
            raise ValueError("noncanonical project file order")
        if set(names) != {META_NAME, READY_NAME} | {FILES_PREFIX + n for n in file_paths}:
            raise ValueError("unexpected capsule member")
        if meta["capabilities"] != {
            "has_claude_entrypoint": True,
            "deployment_config_files": [n for n in file_paths
                                        if n in ("Dockerfile", ".gitlab-ci.yml",
                                                 "docker-compose.yml")],
            "automation_config_files": [n for n in file_paths
                                       if n == "config/automations.json"],
            "claude_skill_files": [n for n in file_paths
                                  if n.startswith(".claude/skills/")],
        }:
            raise ValueError("capsule capability claims mismatch")
        output = {}
        total = 0
        for entry in items:
            if (not isinstance(entry, dict) or
                    set(entry) != {"path", "size", "sha256", "executable"} or
                    type(entry["size"]) is not int or not 0 <= entry["size"] <= MAX_SINGLE or
                    type(entry["executable"]) is not bool):
                raise ValueError("unsupported project entry")
            data = fetch(FILES_PREFIX + entry["path"], MAX_SINGLE)
            if (len(data) != entry["size"] or digest(data) != entry["sha256"]
                    or TOKEN_PATTERN.search(data)):
                raise ValueError("project content hash mismatch or credential pattern")
            if entry["path"] == ".env.example":
                for line in data.decode("utf-8").splitlines():
                    m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", line)
                    if m and SECRET_VALUE_KEY.search(m.group(1)) and m.group(2).strip():
                        raise ValueError("credential value in example env")
            output[entry["path"]] = (data, entry["executable"])
            total += len(data)
            if total > MAX_TOTAL:
                raise ValueError("capsule decompression exceeded aggregate bound")
        actual_meta = fetch(META_NAME, MAX_META)
        expected_ready = {
            "schema": SCHEMA, "manifest_sha256": digest(actual_meta),
            "file_count": len(items), "total_bytes": total,
            "network_permitted": False,
        }
        if _decode(fetch(READY_NAME, MAX_META)) != expected_ready:
            raise ValueError("capsule READY mismatch")
        if actual_meta != canonical(meta):
            raise ValueError("noncanonical capsule manifest")
        return meta, output


def verify_capsule(path):
    meta, contents = _contents_from_zip(path)
    return {"status": "VERIFIED_STATIC_PROJECT_CAPSULE",
            "files": len(contents),
            "total_bytes": sum(len(value[0]) for value in contents.values()),
            "claude_entrypoint": "CLAUDE.md",
            "skill_files": len(meta["capabilities"]["claude_skill_files"]),
            "automation_config_files": len(meta["capabilities"]["automation_config_files"]),
            "deployment_config_files": len(meta["capabilities"]["deployment_config_files"]),
            "model_calls": 0,
            "secrets_transferred": False,
            "native_session_resumed": False}


def pack_project(source, paths, destination):
    root = _dir(source)
    file_paths = _allowlist(list(paths))
    files, total = {}, 0
    for name in file_paths:
        data, executable = _read(root, name)
        total += len(data)
        if total > MAX_TOTAL:
            raise ValueError("project total size exceeds cap")
        files[name] = (data, executable)
    capabilities = {
        "has_claude_entrypoint": True,
        "deployment_config_files": [n for n in file_paths
                                    if n in ("Dockerfile", ".gitlab-ci.yml",
                                             "docker-compose.yml")],
        "automation_config_files": [n for n in file_paths
                                    if n == "config/automations.json"],
        "claude_skill_files": [n for n in file_paths
                              if n.startswith(".claude/skills/")],
    }
    meta = {
        "schema": SCHEMA,
        "files": [
            {"path": n, "size": len(files[n][0]),
             "sha256": digest(files[n][0]), "executable": files[n][1]}
            for n in file_paths
        ],
        "capabilities": capabilities,
        "network_calls": 0, "tool_replay": False,
        "account_auth_transferred": False, "native_agent_resumed": False,
    }
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("capsule destination must not exist")
    parent = _dir(dest.parent)
    fd, tmp = tempfile.mkstemp(prefix=".owl-project-", suffix=".zip", dir=parent)
    os.close(fd)
    os.chmod(tmp, 0o600)
    finished = False
    try:
        m = canonical(meta)
        ready = canonical({
            "schema": SCHEMA, "manifest_sha256": digest(m),
            "file_count": len(files), "total_bytes": total,
            "network_permitted": False,
        })
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED,
                             compresslevel=6, allowZip64=False) as archive:
            for name, data in ((META_NAME, m), (READY_NAME, ready)):
                archive.writestr(name, data)
            for name in file_paths:
                archive.writestr(FILES_PREFIX + name, files[name][0])
        if Path(tmp).stat().st_size > MAX_ZIP:
            raise ValueError("compressed project bundle exceeds cap")
        verify_capsule(tmp)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("capsule destination appeared")
        os.replace(tmp, dest)
        finished = True
        return verify_capsule(dest)
    finally:
        if not finished and os.path.exists(tmp):
            os.unlink(tmp)


def restore_project(capsule, destination):
    meta, contents = _contents_from_zip(capsule)
    target = Path(destination).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError("restore destination must not exist")
    parent = _dir(target.parent)
    stage = Path(tempfile.mkdtemp(prefix=".owl-project-restore-", dir=parent))
    os.chmod(stage, 0o700)
    published = False
    try:
        for name, (data, executable) in contents.items():
            p = stage / name
            p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(p, os.O_WRONLY | os.O_EXCL | os.O_CREAT |
                         getattr(os, "O_NOFOLLOW", 0), 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            if executable:
                p.chmod(0o700)
        # Verify exact content again from disk before publication.
        for name, (data, _) in contents.items():
            disk, _ = _read(stage, name)
            if disk != data:
                raise ValueError("restored file differed from archive")
        if target.exists() or target.is_symlink():
            raise FileExistsError("restore destination appeared during staging")
        os.rename(stage, target)
        published = True
        return verify_restored(capsule, target)
    finally:
        if not published and stage.exists():
            shutil.rmtree(stage)


def verify_restored(capsule, destination):
    _, contents = _contents_from_zip(capsule)
    root = _dir(destination)
    actual = []
    for current, dirs, files in os.walk(root, followlinks=False):
        for folder in dirs:
            p = Path(current) / folder
            if not stat.S_ISDIR(p.lstat().st_mode):
                raise ValueError("symlink in restored folder")
        for name in files:
            path = Path(current) / name
            actual.append(path.relative_to(root).as_posix())
    if sorted(actual) != sorted(contents):
        raise ValueError("unexpected or missing restored project file")
    for name, (data, executable) in contents.items():
        actual, x = _read(root, name)
        if data != actual or x != executable:
            raise ValueError("restored project content/mode mismatch")
    result = verify_capsule(capsule)
    result["status"] = "VERIFIED_PROJECT_RESTORED_OFFLINE"
    return result


def main():
    cli = argparse.ArgumentParser(prog="owl-project")
    commands = cli.add_subparsers(dest="command", required=True)
    build = commands.add_parser("pack")
    build.add_argument("source_root")
    build.add_argument("new_capsule_file")
    build.add_argument("--paths-file", required=True)
    check = commands.add_parser("verify")
    check.add_argument("capsule_file")
    restore = commands.add_parser("restore")
    restore.add_argument("capsule_file")
    restore.add_argument("new_directory")
    check_restore = commands.add_parser("verify-restore")
    check_restore.add_argument("capsule_file")
    check_restore.add_argument("directory")
    args = cli.parse_args()
    if args.command == "pack":
        rows = Path(args.paths_file).read_text().splitlines()
        result = pack_project(args.source_root, rows, args.new_capsule_file)
    elif args.command == "verify":
        result = verify_capsule(args.capsule_file)
    elif args.command == "restore":
        result = restore_project(args.capsule_file, args.new_directory)
    else:
        result = verify_restored(args.capsule_file, args.directory)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
