"""Optional Ed25519 detached signatures for .owlpack, via OpenSSL 3 CLI."""
import base64
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from .portable import canonical
from .archive_validation import validate_supported_archive

DOMAIN = b"OWL-OWLPACK-SIGN-V1\x00"
FIELDS = {"version", "algorithm", "archive_sha256", "signature_base64"}

def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()

def _openssl(*args):
    result = subprocess.run(["openssl", "pkeyutl", *args], capture_output=True, check=False, timeout=10)
    return result

def sign_checkpoint(archive, private_key, sidecar):
    validate_supported_archive(archive)
    private_key = Path(private_key)
    if private_key.stat().st_mode & 0o077:
        raise PermissionError("private signing key must not be readable by other users")
    archive_hash = _sha256(archive)
    with tempfile.TemporaryDirectory() as td:
        msg = Path(td) / "message"
        msg.write_bytes(DOMAIN + bytes.fromhex(archive_hash))
        signed = _openssl("-sign", "-rawin", "-inkey", str(private_key), "-in", str(msg))
        if signed.returncode or len(signed.stdout) != 64:
            raise RuntimeError("OpenSSL Ed25519 signing failed")
    record = {"version": 1, "algorithm": "Ed25519", "archive_sha256": archive_hash, "signature_base64": base64.b64encode(signed.stdout).decode("ascii")}
    sidecar = Path(sidecar)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", prefix=".owl-sig-", dir=sidecar.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(canonical(record))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, sidecar)
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    return {"algorithm": "Ed25519", "archive_sha256": archive_hash, "sidecar": str(sidecar)}

def verify_checkpoint(archive, public_key, sidecar):
    validate_supported_archive(archive)
    raw = Path(sidecar).read_bytes()
    if len(raw) > 4096:
        raise ValueError("signature sidecar too large")
    record = json.loads(raw)
    if not isinstance(record, dict) or set(record) != FIELDS or type(record["version"]) is not int or record["version"] != 1 or record["algorithm"] != "Ed25519":
        raise ValueError("invalid signature record")
    archive_hash = _sha256(archive)
    if record["archive_sha256"] != archive_hash:
        raise ValueError("archive digest does not match signed reference")
    try:
        signature = base64.b64decode(record["signature_base64"], validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("invalid signature encoding") from exc
    if len(signature) != 64:
        raise ValueError("invalid Ed25519 signature length")
    with tempfile.TemporaryDirectory() as td:
        msg = Path(td) / "message"
        sig = Path(td) / "signature"
        msg.write_bytes(DOMAIN + bytes.fromhex(archive_hash))
        sig.write_bytes(signature)
        verified = _openssl("-verify", "-rawin", "-pubin", "-inkey", str(public_key), "-sigfile", str(sig), "-in", str(msg))
    if verified.returncode:
        raise ValueError("Ed25519 signature verification failed")
    return {"verified": True, "algorithm": "Ed25519", "archive_sha256": archive_hash}
