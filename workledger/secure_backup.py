"""OWL authenticated, password-encrypted local project+history backups.

External dependency: cryptography (optional 'secure' extra). This command does
not accept passphrases in argv/environment, and never prints them. It provides
AES-256-GCM authenticated encryption and scrypt key derivation; temporary
plaintext is staged in a private 0700 directory and removed at command exit.
This is at-rest protection of the final backup, NOT a claim of diskless staging.
"""
import argparse
import base64
import getpass
import json
import os
import stat
import struct
import tempfile
from pathlib import Path

from .portable import canonical, digest, _decode
from .unified_transfer import (
    export_transfer, import_transfer, verify_transfer, MAX_ARCHIVE_SIZE, MAX_SESSIONS
)

MAGIC = b"OWLSEALED\x01"
HEADER_MAX = 4096
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32
MIN_PASSPHRASE = 16
MAX_PASSPHRASE = 1024
KDF_N = 32768
KDF_R = 8
KDF_P = 1
SUFFIX = ".owlsealed"
FORMAT = "owl-encrypted-transfer-1"
# Provider-tagged byte size is plaintext + GCM 16-byte authentication tag.
MAX_SEALED_BYTES = MAX_ARCHIVE_SIZE + HEADER_MAX + len(MAGIC) + 4 + 16


def _cryptography():
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    except ImportError as exc:
        raise RuntimeError(
            "Encrypted OWL needs the optional dependency. Install: "
            "python -m pip install 'open-work-ledger-bootstrap[secure]'"
        ) from exc
    return AESGCM, Scrypt, InvalidTag


def _password(passphrase):
    if not isinstance(passphrase, str):
        raise ValueError("passphrase must be supplied interactively")
    if not MIN_PASSPHRASE <= len(passphrase) <= MAX_PASSPHRASE:
        raise ValueError("passphrase must be between 16 and 1024 characters")
    # Require text only. Avoid Unicode normalizing, which could silently
    # collapse visually different human secrets.
    if any(ord(c) < 32 for c in passphrase):
        raise ValueError("passphrase must not contain control characters")
    return passphrase.encode("utf-8")


def _derive(passphrase, salt):
    _, Scrypt, _ = _cryptography()
    return Scrypt(salt=salt, length=KEY_LEN, n=KDF_N, r=KDF_R, p=KDF_P).derive(
        _password(passphrase)
    )


def _header_bytes(salt, nonce):
    return canonical({
        "schema": FORMAT, "version": 1, "cipher": "AES-256-GCM",
        "kdf": "scrypt", "n": KDF_N, "r": KDF_R, "p": KDF_P,
        "salt": base64.b64encode(salt).decode("ascii"),
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "payload": "owltransfer",
    })


def _frame_header(encoded):
    if not 1 <= len(encoded) <= HEADER_MAX:
        raise ValueError("encrypted header exceeds format limit")
    return MAGIC + struct.pack(">I", len(encoded)) + encoded


def _read_header(data):
    if (len(data) > MAX_SEALED_BYTES or
            len(data) < len(MAGIC) + 4 + 16 or not data.startswith(MAGIC)):
        raise ValueError("not a valid OWL encrypted backup")
    width = struct.unpack(">I", data[len(MAGIC):len(MAGIC) + 4])[0]
    if width < 1 or width > HEADER_MAX or len(data) < len(MAGIC) + 4 + width + 16:
        raise ValueError("invalid encrypted backup header length")
    end = len(MAGIC) + 4 + width
    header = _decode(data[len(MAGIC) + 4:end])
    if (not isinstance(header, dict) or
            set(header) != {
                "schema", "version", "cipher", "kdf", "n", "r", "p",
                "salt", "nonce", "payload",
            } or
            header["schema"] != FORMAT or
            type(header["version"]) is not int or header["version"] != 1 or
            header["cipher"] != "AES-256-GCM" or
            header["kdf"] != "scrypt" or
            type(header["n"]) is not int or header["n"] != KDF_N or
            type(header["r"]) is not int or header["r"] != KDF_R or
            type(header["p"]) is not int or header["p"] != KDF_P or
            header["payload"] != "owltransfer"):
        raise ValueError("unsupported encrypted backup parameters")
    try:
        salt = base64.b64decode(header["salt"], validate=True)
        nonce = base64.b64decode(header["nonce"], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid encrypted backup salt/nonce") from exc
    if len(salt) != SALT_LEN or len(nonce) != NONCE_LEN:
        raise ValueError("invalid encrypted backup salt/nonce length")
    aad = data[:end]
    if _header_bytes(salt, nonce) != data[len(MAGIC) + 4:end]:
        raise ValueError("noncanonical encrypted backup header")
    return salt, nonce, aad, data[end:]


def seal_bytes(plaintext, passphrase):
    if not isinstance(plaintext, bytes) or not plaintext:
        raise ValueError("expected nonempty plaintext archive")
    if len(plaintext) > MAX_ARCHIVE_SIZE:
        raise ValueError("plaintext transfer exceeds OWL archive limit")
    AESGCM, _, _ = _cryptography()
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    aad = _frame_header(_header_bytes(salt, nonce))
    encrypted = AESGCM(_derive(passphrase, salt)).encrypt(
        nonce, plaintext, aad
    )
    return aad + encrypted


def open_bytes(ciphertext, passphrase):
    salt, nonce, aad, encrypted = _read_header(ciphertext)
    AESGCM, _, InvalidTag = _cryptography()
    try:
        decrypted = AESGCM(_derive(passphrase, salt)).decrypt(
            nonce, encrypted, aad
        )
    except InvalidTag as exc:
        raise ValueError("wrong passphrase or tampered encrypted backup") from exc
    if not decrypted or len(decrypted) > MAX_ARCHIVE_SIZE:
        raise ValueError("decrypted archive exceeds safe limits")
    return decrypted


def _destination(path):
    target = Path(path).absolute()
    if target.suffix != SUFFIX:
        raise ValueError("encrypted OWL backup filename must end in .owlsealed")
    if target.exists() or target.is_symlink():
        raise FileExistsError("refuse overwriting an existing encrypted backup")
    parent = target.parent
    if not parent.is_dir() or parent.is_symlink():
        raise ValueError("destination parent must be a real local directory")
    return target


def _existing(path):
    p = Path(path).absolute()
    if p.suffix != SUFFIX or p.is_symlink():
        raise ValueError("expected a regular .owlsealed encrypted backup")
    st = p.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_SEALED_BYTES:
        raise ValueError("invalid or oversized encrypted backup")
    return p


def _bounded_sealed_read(path):
    p = _existing(path)
    # Open the same inode we inspect; do not follow a replaced symlink between
    # preflight and read, and cap the actual bytes read even if the file grows.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(p, flags)
    with os.fdopen(fd, "rb") as stream:
        mode = os.fstat(stream.fileno())
        if not stat.S_ISREG(mode.st_mode) or mode.st_size > MAX_SEALED_BYTES:
            raise ValueError("invalid or oversized encrypted backup")
        binary = stream.read(MAX_SEALED_BYTES + 1)
        if len(binary) != mode.st_size or len(binary) > MAX_SEALED_BYTES:
            raise ValueError("encrypted backup changed during read")
    return binary


def _read_encrypted(path, passphrase):
    return open_bytes(_bounded_sealed_read(path), passphrase)


def _private_tmp(parent):
    return tempfile.TemporaryDirectory(prefix=".owl-private-work-", dir=parent)


def _private_write(destination, data):
    # Exclusive create is safe against accidental path replacement; owner-only
    # mode does not depend on caller's umask.
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def backup(project, destination, goal, passphrase, *, max_sessions=MAX_SESSIONS,
           acknowledge_private_history=False, source_agent=None, claude_log=None):
    """Export, encrypt, authenticate, and publish final sealed bytes.

    No successfully-created plaintext .owltransfer survives the temporary
    workspace; no overwritten sealed destination is possible.
    """
    if acknowledge_private_history is not True:
        raise ValueError("explicit private-history backup consent required")
    target = _destination(destination)
    # KDF upfront, before project or history is read.
    _derive(passphrase, b"\x00" * SALT_LEN)
    with _private_tmp(target.parent) as work:
        root = Path(work)
        internal = root / "transfer.owltransfer"
        result = export_transfer(
            project, internal, goal, acknowledge_private_history=True,
            max_sessions=max_sessions, **({'source_agent':source_agent} if source_agent else {}),
            **({'claude_log':claude_log} if claude_log is not None else {})
        )
        secured = seal_bytes(internal.read_bytes(), passphrase)
        if open_bytes(secured, passphrase) != internal.read_bytes():
            raise ValueError("sealed backup self-check failed")
        provisional = root / "out.owlsealed"
        _private_write(provisional, secured)
        if target.exists() or target.is_symlink():
            raise FileExistsError("encrypted target appeared during export")
        # Atomic no-replace publication in same filesystem.
        os.link(provisional, target)
    return {
        "status": "ENCRYPTED_OWL_BACKUP_CREATED",
        "archive": str(target),
        "ciphertext_sha256": digest(target.read_bytes()),
        "project_files": result["project_files"],
        "redacted_sessions": result["redacted_sessions"],
        "visible_messages": result["visible_messages"],
        "encrypted_at_rest": True,
        "temporary_plaintext_staging": True,
        "native_session_migrated": False,
        "model_calls": 0,
    }


def inspect_encrypted(path):
    p = _existing(path)
    # Metadata only: cannot prove plaintext integrity without passphrase.
    sealed = _bounded_sealed_read(p)
    _read_header(sealed)
    return {
        "status": "ENCRYPTED_OWL_BACKUP_HEADER_VALID",
        "ciphertext_sha256": digest(sealed),
        "requires_passphrase_for_authentication": True,
        "encrypted_at_rest": True,
        "no_plaintext_displayed": True,
    }


def verify_encrypted(path, passphrase):
    source = _existing(path)
    sealed = _bounded_sealed_read(source)
    plain = open_bytes(sealed, passphrase)
    with _private_tmp(source.parent) as work:
        tmp = Path(work) / "content.owltransfer"
        _private_write(tmp, plain)
        verified = verify_transfer(tmp)
    return {
        **verified, "status": "VERIFIED_AUTHENTICATED_ENCRYPTED_OWL_BACKUP",
        "ciphertext_sha256": digest(sealed),
        "encrypted_at_rest": True,
        "temporary_plaintext_staging": True,
    }


def restore(path, target_agent, destination, passphrase):
    source = _existing(path)
    sealed = _bounded_sealed_read(source)
    data = open_bytes(sealed, passphrase)
    dest = Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("restore destination already exists")
    with _private_tmp(source.parent) as work:
        archive = Path(work) / "content.owltransfer"
        _private_write(archive, data)
        checked = verify_transfer(archive)
        result = import_transfer(archive, target_agent, dest)
    return {
        "status": "RESTORED_ENCRYPTED_OWL_BACKUP_TO_FRESH_CONTEXT",
        "destination": str(dest),
        "target_agent": result["target_agent"],
        "project_files": checked["project_files"],
        "session_contexts": result["session_contexts"],
        "ciphertext_sha256": digest(sealed),
        "native_session_resumed": False,
        "model_calls": 0,
    }


def _read_secret(confirm=False):
    first = getpass.getpass("OWL backup passphrase (hidden): ")
    _password(first)
    if confirm and getpass.getpass("Repeat passphrase (hidden): ") != first:
        raise ValueError("passphrase confirmation does not match")
    return first


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="owl", description="Password-encrypted OWL project/context backup")
    commands = parser.add_subparsers(dest="action", required=True)
    out = commands.add_parser("backup")
    out.add_argument("--project", required=True)
    out.add_argument("--goal", required=True)
    out.add_argument("--output", required=True)
    out.add_argument("--max-sessions", type=int, default=MAX_SESSIONS)
    out.add_argument("--acknowledge-private-history", action="store_true",
                     help="Explicitly approve reading local project-scoped chat history")
    check = commands.add_parser("restore")
    check.add_argument("archive")
    check.add_argument("--to", required=True,
                       choices=("claude", "codex", "gemini", "opencode", "hermes", "paperclip"))
    check.add_argument("--destination", required=True)
    verify = commands.add_parser("verify-backup")
    verify.add_argument("archive")
    verify.add_argument("--header-only", action="store_true")
    args = parser.parse_args(argv)
    if args.action == "backup":
        if not args.acknowledge_private_history:
            raise ValueError("explicit --acknowledge-private-history required")
        result = backup(args.project, args.output, args.goal,
                        _read_secret(confirm=True),
                        max_sessions=args.max_sessions,
                        acknowledge_private_history=True)
    elif args.action == "restore":
        result = restore(args.archive, args.to, args.destination, _read_secret())
    elif args.header_only:
        result = inspect_encrypted(args.archive)
    else:
        result = verify_encrypted(args.archive, _read_secret())
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
