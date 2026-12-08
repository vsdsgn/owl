"""Generate synthetic Python OWL v2 ZIP fixtures for independent Node tests.

No real chat, credentials or production state. Output is disposable CI data.
"""
import json
import subprocess
import sys
import warnings
import zipfile
from pathlib import Path

from workledger.assets import ASSET_PREFIX, pack_bundle
from workledger.portable import canonical, digest
from workledger.signatures import sign_checkpoint


def replace_members(source, destination, mutate):
    with zipfile.ZipFile(source, "r") as archive:
        members = [(name, archive.read(name)) for name in archive.namelist()]
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in members:
            archive.writestr(name, mutate(name, content))


def main():
    root = Path(sys.argv[1])
    root.mkdir(parents=True, exist_ok=True)
    data = b"OWL cross-language synthetic asset\x00\x01"
    sha = digest(data)
    envelope = {
        "schema": "owl-context-envelope-1",
        "goal": "Continue synthetic work in another language",
        "source": "python-producer",
        "messages": [
            {"role": "user", "content": "Read binary and text"},
            {"role": "assistant", "content": "Reviewed", "extensions": {"beta": "safe"}},
        ],
        "tool_events": [
            {"call_id": "synthetic-1", "tool_name": "fixture-only",
             "status": "completed", "payload": {"score": 4, "flags": [1, 2]}},
        ],
        "attachments": [
            {"uri": ASSET_PREFIX + sha, "sha256": sha, "media_type": "application/octet-stream"}
        ],
    }
    good = root / "valid.owlpack"
    pack_bundle(envelope, {sha: data}, good)
    empty = dict(envelope, attachments=[], tool_events=[])
    pack_bundle(empty, {}, root / "empty.owlpack")

    replace_members(
        good, root / "tampered.owlpack",
        lambda name, content: b"corrupted" if name.startswith("assets/") else content
    )

    replace_members(
        good, root / "bad-media.owlpack",
        lambda name, content: canonical(dict(json.loads(content),
            assets=[dict(json.loads(content)["assets"][0], media_type="text/plain")]))
        if name == "bundle-manifest.json" else content
    )

    def rewrite_noncanonical(name, content):
        if name == "context.json":
            return json.dumps(envelope, indent=2, ensure_ascii=False).encode("utf-8")
        if name == "bundle-manifest.json":
            manifest = json.loads(content)
            pretty = json.dumps(envelope, indent=2, ensure_ascii=False).encode("utf-8")
            manifest["context"]["sha256"] = digest(pretty)
            manifest["context"]["size"] = len(pretty)
            return canonical(manifest)
        return content

    replace_members(good, root / "noncanonical.owlpack", rewrite_noncanonical)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(root / "duplicate.owlpack", "w", compression=zipfile.ZIP_DEFLATED) as target:
            with zipfile.ZipFile(good, "r") as source:
                for name in source.namelist():
                    target.writestr(name, source.read(name))
            target.writestr("context.json", b"{}")

    with zipfile.ZipFile(root / "traversal.owlpack", "w", compression=zipfile.ZIP_DEFLATED) as target:
        with zipfile.ZipFile(good, "r") as source:
            for name in source.namelist():
                target.writestr(name, source.read(name))
        target.writestr("../danger", b"untrusted")

    float_record = dict(envelope, tool_events=[
        {"call_id": "float", "tool_name": "fixture-only", "status": "completed",
         "payload": {"score": 0.5}}
    ])
    pack_bundle(float_record, {sha: data}, root / "float.owlpack")

    # The private keys exist only for disposable synthetic CI fixtures.
    signing_key = root / "synthetic-private-key.pem"
    public_key = root / "signer.pub.pem"
    wrong_key = root / "synthetic-wrong-key.pem"
    wrong_public = root / "wrong.pub.pem"
    try:
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                        "-out", str(signing_key)], check=True, capture_output=True)
        signing_key.chmod(0o600)
        subprocess.run(["openssl", "pkey", "-in", str(signing_key), "-pubout",
                        "-out", str(public_key)], check=True, capture_output=True)
        subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519",
                        "-out", str(wrong_key)], check=True, capture_output=True)
        wrong_key.chmod(0o600)
        subprocess.run(["openssl", "pkey", "-in", str(wrong_key), "-pubout",
                        "-out", str(wrong_public)], check=True, capture_output=True)
        signature_path = root / "valid.owlpack.sig"
        sign_checkpoint(good, signing_key, signature_path)
        altered = json.loads(signature_path.read_text())
        value = altered["signature_base64"]
        altered["signature_base64"] = ("A" if value[0] != "A" else "B") + value[1:]
        (root / "bad-signature.owlpack.sig").write_bytes(canonical(altered))
    finally:
        signing_key.unlink(missing_ok=True)
        wrong_key.unlink(missing_ok=True)



if __name__ == "__main__":
    main()
