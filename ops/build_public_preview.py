"""Build a fresh-history, explicitly allowlisted OWL public source preview.

Does NOT publish, push, alter repository visibility, read secrets, or copy
any private Git history. Output is a new local directory and optional ZIP.
This is a heuristic public-source audit, not a legal/security certification.
"""
import argparse
import hashlib
import ipaddress
import os
import re
import shutil
import stat
import tempfile
import zipfile
from pathlib import Path

VERSION = "0.2.0a1"
CORE = (
    "__init__", "agent_jsonl", "assets", "chatgpt_batch",
    "chatgpt_import", "chatgpt_stream", "envelope",
    "handoff_cli", "moirai_chat", "mvp_cli", "opencode_native",
    "portable", "provider_response_projection", "provider_shape",
    "public_cli", "public_live", "public_transport", "route_bundle",
    "route_loss", "route_support", "router", "retask", "signatures",
    "vendor_requests", "wire_interop",
)
NODE = (
    "consumer.mjs", "producer.mjs", "owl.mjs", "signature.mjs",
    "test-cli.mjs", "test-consumer.mjs", "test-producer.mjs",
    "make_fixtures.py", "produce_fixture.mjs", "verify_node_fixture.py",
)
DOCS = (
    "README.md", "LICENSE", "SECURITY.md", "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md", "CHANGELOG.md",
    "docs/COMPATIBILITY.md", "docs/ARCHITECTURE.md",
    "docs/QUICKSTART.md",
    "tests/test_core.py", ".github/workflows/ci.yml",
)
SCHEMAS = (
    "schemas/owl-context-envelope-1.schema.json",
    "schemas/owl-work-state-1.schema.json",
)
DENIED = (
    (b"@emcd.io", "corporate email"),
    (b"/opt/owl-isolated", "private VPS path"),
    (b"/srv/asya", "production service path"),
)
SECRET_PATTERNS = (
    (re.compile(rb"sk-or-v1-[a-zA-Z0-9_-]{20,}"), "OpenRouter key"),
    (re.compile(rb"gh[pousr]_[a-zA-Z0-9_]{30,}"), "GitHub token"),
    (re.compile(rb"AKIA[0-9A-Z]{16}"), "AWS key"),
    (re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
     "private key block"),
    (re.compile(rb"(?i)[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|test))"
                rb"[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "non-fixture email"),
)

PYPROJECT = '''[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "open-work-ledger-core"
version = "0.2.0a1"
description = "Local-first, verified text context handoff between supported AI models"
requires-python = ">=3.11"
readme = "README.md"
dependencies = []
classifiers = [
  "Programming Language :: Python :: 3",
  "License :: OSI Approved :: MIT License",
  "Operating System :: OS Independent",
]

[project.scripts]
owl = "workledger.public_cli:main"
owl-mvp = "workledger.mvp_cli:main"
owl-handoff = "workledger.handoff_cli:main"

[tool.setuptools]
packages = ["workledger"]

[tool.setuptools.data-files]
"share/owl/schemas" = ["schemas/owl-context-envelope-1.schema.json",
                       "schemas/owl-work-state-1.schema.json"]
'''
GITIGNORE = '''__pycache__/
*.py[cod]
*.egg-info/
.venv/
build/
dist/
.env
.env.*
*.pem
*.key
*.owlpack
*.owlroute
*.log
'''

def _source_files(root):
    files = {Path("workledger") / (name + ".py"): root / "workledger" /
             (name + ".py") for name in CORE}
    files.update({Path("interop/js") / name: root / "interop/js" / name
                  for name in NODE})
    files[Path("interop/independent_consumer.py")] = (
        root / "interop/independent_consumer.py")
    files.update({Path(name): root / "public" / name
                  for name in DOCS if name != "LICENSE"})
    # Release-candidate integration regressions, with no private test data.
    files[Path("tests/test_live.py")] = root / "tests/test_public_live.py"
    files[Path("tests/test_retask.py")] = root / "tests/test_retask.py"
    files[Path("LICENSE")] = root / "LICENSE"
    files.update({Path(name): root / name for name in SCHEMAS})
    return files


def _checked_bytes(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("unapproved source path is not a regular file: " +
                         path.name)
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("source file exceeds public size cap: " + path.name)
    data = path.read_bytes()
    if b"\0" in data and path.suffix not in (".json",):
        raise ValueError("binary file in public source: " + path.name)
    for marker, label in DENIED:
        if marker.lower() in data.lower():
            raise ValueError("public source contains " + label + ": " +
                             path.name)
    # Detect actual network addresses without embedding private infrastructure
    # values in this public safety tool itself. RFC 5737 examples are inert.
    documentation = tuple(ipaddress.ip_network(net) for net in
                          ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24"))
    for match in re.finditer(rb"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9.])", data):
        try:
            address = ipaddress.ip_address(match.group().decode("ascii"))
        except ValueError:
            continue
        if not (address.is_loopback or address.is_unspecified or
                any(address in network for network in documentation)):
            raise ValueError("public source contains network address: " + path.name)
    for expression, label in SECRET_PATTERNS:
        if expression.search(data):
            raise ValueError("public source may contain " + label + ": " +
                             path.name)
    return data


def _write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        raise FileExistsError("duplicate public path " + str(name))
    path.write_bytes(data)
    path.chmod(0o644)


def build(source_root, output, archive=None):
    source_root = Path(source_root).resolve()
    if not (source_root / "workledger/public_cli.py").is_file():
        raise ValueError("not an OWL development checkout")
    dest = Path(output).absolute()
    if dest.exists() or dest.is_symlink() or not dest.parent.is_dir():
        raise ValueError("output must be a new directory under an existing parent")
    if source_root == dest or dest.is_relative_to(source_root):
        raise ValueError("cannot write source tree into itself")
    if archive is not None:
        archive = Path(archive).absolute()
        if archive.exists() or archive.is_symlink() or not archive.parent.is_dir():
            raise ValueError("archive must be a new file under an existing parent")

    staged = Path(tempfile.mkdtemp(prefix=".owl-public-stage-", dir=dest.parent))
    os.chmod(staged, 0o700)
    completed = False
    try:
        files = _source_files(source_root)
        for dest_path, origin in sorted(files.items()):
            _write(staged, dest_path, _checked_bytes(origin))
        _write(staged, Path("pyproject.toml"), PYPROJECT.encode())
        _write(staged, Path(".gitignore"), GITIGNORE.encode())
        checksums = []
        for file in sorted(staged.rglob("*")):
            if file.is_file():
                path = file.relative_to(staged).as_posix()
                checksums.append(
                    hashlib.sha256(file.read_bytes()).hexdigest() + "  " + path)
        _write(staged, Path("SHA256SUMS"),
               ("\n".join(checksums) + "\n").encode())
        if any(path.name == ".git" for path in staged.rglob("*")):
            raise ValueError("private Git history entered public source")
        for name in (".github/workflows/openrouter-one-shot.yml",
                     "GOAL.md", "qa", "secrets", "state"):
            if (staged / name).exists():
                raise ValueError("blocked private path entered public source")
        os.rename(staged, dest)
        completed = True
        if archive is not None:
            # ZIP contains SOURCE ONLY and no history; reproducible timestamps
            # and sorted entries for an independently verifiable source export.
            fd, temporary = tempfile.mkstemp(
                prefix=".owl-public-zip-", dir=archive.parent)
            os.close(fd)
            try:
                with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as z:
                    for path in sorted(dest.rglob("*")):
                        if not path.is_file():
                            continue
                        rel = path.relative_to(dest).as_posix()
                        entry = zipfile.ZipInfo(
                            "open-work-ledger-core-" + VERSION + "/" + rel,
                            date_time=(2020, 1, 1, 0, 0, 0))
                        entry.compress_type = zipfile.ZIP_DEFLATED
                        entry.external_attr = 0o100644 << 16
                        z.writestr(entry, path.read_bytes())
                os.link(temporary, archive)
            finally:
                Path(temporary).unlink(missing_ok=True)
        return {
            "status": "CURATED_SOURCE_NOT_PUBLISHED",
            "version": VERSION,
            "files": len(checksums) + 1,
            "git_history_included": False,
            "private_research_included": False,
            "workflow_secrets_included": False,
            "archive_created": archive is not None,
        }
    finally:
        if not completed and staged.exists():
            shutil.rmtree(staged)


def main():
    cli = argparse.ArgumentParser(description="Curated public core source builder")
    cli.add_argument("new_directory")
    cli.add_argument("--archive")
    args = cli.parse_args()
    import json
    result = build(Path(__file__).resolve().parent.parent,
                   args.new_directory, archive=args.archive)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
