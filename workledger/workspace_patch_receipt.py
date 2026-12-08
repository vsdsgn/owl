"""Verified, inert workspace changes for a bounded agent-to-agent handoff.

No network, no command execution, no automatic patch application. Snapshot and
result are plain owner-only local files; SHA-256 is integrity, not identity.
"""
import argparse
import json
import os
import shutil
import stat
import tempfile
from pathlib import Path

from .portable import canonical, _decode, digest

SCHEMA_BEFORE = "owl-workspace-before-1"
SCHEMA_AFTER = "owl-workspace-after-1"
MAX_FILES = 32
MAX_FILE = 256 * 1024
MAX_TOTAL = 2 * 1024 * 1024
MAX_META = 65536
FORBIDDEN = {".git", ".ssh", ".env", "node_modules", "__pycache__"}


def _dir(path):
    path = Path(path).absolute()
    if not stat.S_ISDIR(path.lstat().st_mode):
        raise ValueError("unsafe directory or symlink")
    return path


def _paths(paths):
    if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_FILES:
        raise ValueError("requires 1..32 explicitly permitted paths")
    if any(not isinstance(p, str) or not p or len(p) > 240
           or p.startswith("/") or "\\" in p or "\x00" in p
           or any(part in ("", ".", "..") or part in FORBIDDEN
                  for part in p.split("/")) for p in paths):
        raise ValueError("invalid or unsafe allowlisted path")
    if len(paths) != len(set(paths)):
        raise ValueError("duplicate allowed paths")
    return sorted(paths)


def _read(path, limit=MAX_FILE):
    p = Path(path)
    mode = p.lstat().st_mode
    if not stat.S_ISREG(mode) or p.stat().st_size > limit:
        raise ValueError("unsafe or oversized file")
    # lstat + O_NOFOLLOW rejects symbolic-link swaps at the final component.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(p, flags)
    try:
        st = os.fstat(fd)
        if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                or st.st_size > limit):
            raise ValueError("unsafe opened file or hardlink")
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(limit + 1)
    finally:
        os.close(fd)
    if len(raw) > limit:
        raise ValueError("oversized file")
    return raw


def _text(raw):
    if b"\x00" in raw:
        raise ValueError("binary content is not supported")
    raw.decode("utf-8", errors="strict")
    return raw


def _workspace_bytes(root, name):
    root = _dir(root)
    parts = name.split("/")
    current = root
    for part in parts[:-1]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            return None
        if not stat.S_ISDIR(mode):
            raise ValueError("symlink or non-directory path component")
    candidate = current / parts[-1]
    try:
        return _text(_read(candidate))
    except FileNotFoundError:
        return None


def _entry(name, data):
    return {
        "path": name,
        "present": data is not None,
        "size": len(data) if data is not None else None,
        "sha256": digest(data) if data is not None else None,
    }


def _write_file(path, data):
    p = Path(path)
    with p.open("xb") as out:
        out.write(data)
    p.chmod(0o600)


def _outside_workspace(workspace, destination):
    # Snapshot/result must not be in the directory where an agent has
    # write permission. This is not itself a process sandbox.
    root = _dir(workspace)
    dest = Path(destination).absolute()
    resolved_root = os.path.realpath(root)
    resolved_parent = os.path.realpath(dest.parent)
    resolved_dest = os.path.join(resolved_parent, dest.name)
    if os.path.commonpath((resolved_root, resolved_dest)) == resolved_root:
        raise ValueError("evidence output must be outside agent workspace")


def _new_stage(destination):
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("output must be a new directory")
    parent = _dir(dest.parent)
    stage = Path(tempfile.mkdtemp(prefix=".owl-workspace-", dir=parent))
    os.chmod(stage, 0o700)
    return dest, stage


def _inventory(directory):
    root = _dir(directory)
    names = set()
    for entry in root.iterdir():
        if not stat.S_ISREG(entry.lstat().st_mode):
            raise ValueError("unexpected subdirectory/symlink")
        names.add(entry.name)
    return names


def _verify_before(directory):
    root = _dir(directory)
    if {e.name for e in root.iterdir()} != {"manifest.json", "READY.json", "files"}:
        raise ValueError("unexpected snapshot inventory")
    manifest_data = _read(root / "manifest.json", MAX_META)
    ready = _decode(_read(root / "READY.json", MAX_META))
    manifest = _decode(manifest_data)
    if not isinstance(manifest, dict) or set(manifest) != {"schema", "entries"} or manifest["schema"] != SCHEMA_BEFORE:
        raise ValueError("invalid snapshot manifest")
    entries = manifest["entries"]
    if not isinstance(entries, list) or not entries or len(entries) > MAX_FILES:
        raise ValueError("invalid snapshot entries")
    names = _paths([e["path"] for e in entries if isinstance(e, dict) and isinstance(e.get("path"), str)])
    if names != [e.get("path") for e in entries]:
        raise ValueError("snapshot path ordering or uniqueness changed")
    files_dir = _dir(root / "files")
    data = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or set(entry) != {"path", "present", "size", "sha256"}:
            raise ValueError("invalid snapshot entry")
        file_name = "%04d.txt" % i
        file_path = files_dir / file_name
        if entry["present"] is True:
            content = _text(_read(file_path))
        elif entry["present"] is False:
            if file_path.exists() or file_path.is_symlink():
                raise ValueError("unexpected file for absent source")
            content = None
        else:
            raise ValueError("invalid snapshot presence marker")
        if entry != _entry(entry["path"], content):
            raise ValueError("snapshot content hash or size mismatch")
        data[entry["path"]] = content
    expected_files = {("%04d.txt" % i) for i, e in enumerate(entries)
                      if e["present"]}
    if _inventory(files_dir) != expected_files:
        raise ValueError("unexpected snapshot file")
    hashes = {"manifest.json": digest(manifest_data)}
    hashes.update({"files/" + ("%04d.txt" % i): digest(data[e["path"]])
                   for i, e in enumerate(entries) if e["present"]})
    if ready != {"schema": SCHEMA_BEFORE, "files": hashes, "network_permitted": False}:
        raise ValueError("snapshot READY hash mismatch")
    return entries, data


def snapshot_before(workspace_root, allowlist, new_snapshot_directory):
    root = _dir(workspace_root)
    _outside_workspace(root, new_snapshot_directory)
    paths = _paths(list(allowlist))
    captured = {p: _workspace_bytes(root, p) for p in paths}
    if sum(len(x) for x in captured.values() if x is not None) > MAX_TOTAL:
        raise ValueError("snapshot aggregate size exceeds limit")
    target, stage = _new_stage(new_snapshot_directory)
    complete = False
    try:
        files = stage / "files"
        files.mkdir(mode=0o700)
        entries = []
        hashes = {}
        for i, path in enumerate(paths):
            content = captured[path]
            entries.append(_entry(path, content))
            if content is not None:
                name = "files/%04d.txt" % i
                _write_file(stage / name, content)
                hashes[name] = digest(content)
        manifest_data = canonical({"schema": SCHEMA_BEFORE, "entries": entries})
        _write_file(stage / "manifest.json", manifest_data)
        hashes["manifest.json"] = digest(manifest_data)
        _write_file(stage / "READY.json", canonical({
            "schema": SCHEMA_BEFORE, "files": hashes, "network_permitted": False,
        }))
        _verify_before(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("output appeared during staging")
        os.rename(stage, target)
        complete = True
        return {"status": "VERIFIED_WORKSPACE_SNAPSHOT",
                "files": len(paths), "present": sum(e["present"] for e in entries),
                "network_calls": 0, "tools_replayed": 0}
    finally:
        if not complete and stage.exists():
            shutil.rmtree(stage)


def _expected_after(entries, before, after, before_digest):
    changes = []
    for entry in entries:
        path = entry["path"]
        old = before[path]
        new = after[path]
        if old is None:
            status = "created" if new is not None else "unchanged"
        elif new is None:
            status = "deleted"
        else:
            status = "modified" if old != new else "unchanged"
        changes.append({
            "path": path, "before": _entry(path, old),
            "after": _entry(path, new), "status": status,
        })
    return {
        "schema": SCHEMA_AFTER,
        "source_snapshot_sha256": before_digest,
        "changes": changes,
        "network_calls": 0,
        "tools_replayed": 0,
        "native_session_resumed": False,
        "provider_authenticity_verified": False,
    }


def _verify_after(directory):
    root = _dir(directory)
    if {p.name for p in root.iterdir()} != {"snapshot", "after", "manifest.json", "READY.json"}:
        raise ValueError("unexpected result inventory")
    entries, before = _verify_before(root / "snapshot")
    after_dir = _dir(root / "after")
    after = {}
    for i, entry in enumerate(entries):
        name = "%04d.txt" % i
        p = after_dir / name
        if p.is_symlink():
            raise ValueError("unsafe after file")
        if p.exists():
            after[entry["path"]] = _text(_read(p))
        else:
            after[entry["path"]] = None
    expected_files = {("%04d.txt" % i) for i, e in enumerate(entries)
                      if after[e["path"]] is not None}
    if _inventory(after_dir) != expected_files:
        raise ValueError("unexpected result file")
    snap = root / "snapshot"
    snap_hash = digest(_read(snap / "READY.json", MAX_META))
    expected_manifest = _expected_after(entries, before, after, snap_hash)
    manifest_bytes = _read(root / "manifest.json", MAX_META)
    if manifest_bytes != canonical(expected_manifest):
        raise ValueError("result metadata does not match before/after file evidence")
    files = {"manifest.json": digest(manifest_bytes)}
    for p in (snap / "manifest.json", snap / "READY.json"):
        files["snapshot/" + p.name] = digest(_read(p, MAX_META))
    for p in (snap / "files").iterdir():
        files["snapshot/files/" + p.name] = digest(_read(p))
    for i, entry in enumerate(entries):
        if after[entry["path"]] is not None:
            files["after/%04d.txt" % i] = digest(after[entry["path"]])
    ready = _decode(_read(root / "READY.json", MAX_META))
    if ready != {"schema": SCHEMA_AFTER, "files": files, "network_permitted": False}:
        raise ValueError("result READY hash mismatch")
    return expected_manifest


def verify_result(result_directory):
    manifest = _verify_after(result_directory)
    changes = manifest["changes"]
    return {
        "status": "VERIFIED_WORKSPACE_FILE_HANDOFF",
        "files": len(changes),
        "modified": sum(x["status"] == "modified" for x in changes),
        "created": sum(x["status"] == "created" for x in changes),
        "deleted": sum(x["status"] == "deleted" for x in changes),
        "unchanged": sum(x["status"] == "unchanged" for x in changes),
        "network_calls_during_verification": 0,
        "tools_replayed": 0,
        "native_session_resumed": False,
    }


def finish_after(workspace_root, snapshot_directory, new_result_directory):
    root = _dir(workspace_root)
    _outside_workspace(root, snapshot_directory)
    _outside_workspace(root, new_result_directory)
    original = _dir(snapshot_directory)
    entries, before = _verify_before(original)
    after = {e["path"]: _workspace_bytes(root, e["path"]) for e in entries}
    if sum(len(x) for x in after.values() if x is not None) > MAX_TOTAL:
        raise ValueError("after aggregate size exceeds limit")
    target, stage = _new_stage(new_result_directory)
    complete = False
    try:
        # Copy only the verified, allowlisted original snapshot files.
        shutil.copytree(original, stage / "snapshot", symlinks=False)
        (stage / "after").mkdir(mode=0o700)
        for i, entry in enumerate(entries):
            data = after[entry["path"]]
            if data is not None:
                _write_file(stage / "after" / ("%04d.txt" % i), data)
        before_digest = digest(_read(stage / "snapshot" / "READY.json", MAX_META))
        _write_file(stage / "manifest.json",
                    canonical(_expected_after(entries, before, after, before_digest)))
        files = {"manifest.json": digest(_read(stage / "manifest.json", MAX_META))}
        for sub, limit in (("snapshot", MAX_META),):
            for name in ("manifest.json", "READY.json"):
                files[sub + "/" + name] = digest(_read(stage / sub / name, limit))
        for p in (stage / "snapshot" / "files").iterdir():
            files["snapshot/files/" + p.name] = digest(_read(p))
        for p in (stage / "after").iterdir():
            files["after/" + p.name] = digest(_read(p))
        _write_file(stage / "READY.json", canonical({
            "schema": SCHEMA_AFTER, "files": files, "network_permitted": False,
        }))
        # copytree may inherit broad source modes; restrict everything in package.
        for p in (stage / "snapshot", stage / "snapshot" / "files"):
            p.chmod(0o700)
        for p in (stage / "snapshot").rglob("*"):
            if p.is_file():
                p.chmod(0o600)
        verify_result(stage)
        if target.exists() or target.is_symlink():
            raise FileExistsError("output appeared during staging")
        os.rename(stage, target)
        complete = True
        return verify_result(target)
    finally:
        if not complete and stage.exists():
            shutil.rmtree(stage)


def main():
    cli = argparse.ArgumentParser(prog="owl-workspace")
    group = cli.add_subparsers(dest="cmd", required=True)
    before = group.add_parser("before")
    before.add_argument("workspace")
    before.add_argument("output")
    before.add_argument("paths", nargs="+")
    after = group.add_parser("finish")
    after.add_argument("workspace")
    after.add_argument("snapshot")
    after.add_argument("output")
    check = group.add_parser("verify")
    check.add_argument("output")
    args = cli.parse_args()
    if args.cmd == "before":
        result = snapshot_before(args.workspace, args.paths, args.output)
    elif args.cmd == "finish":
        result = finish_after(args.workspace, args.snapshot, args.output)
    else:
        result = verify_result(args.output)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
