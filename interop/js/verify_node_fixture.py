"""Independently verify Node-generated OWL v2 ZIPs with Python consumers.

No Node code or shared Node parser is used to read the archives.
"""
import base64
import json
import sys
from pathlib import Path

from interop.independent_consumer import consume
from workledger.assets import unpack_bundle
from workledger.portable import canonical, digest


def main():
    root = Path(sys.argv[1])
    expected = json.loads((root / "node-expected.json").read_text(encoding="utf-8"))
    valid = root / "node-valid.owlpack"
    envelope, assets, manifest = unpack_bundle(valid)
    assert envelope == expected["envelope"], "Python producer/Node producer envelope mismatch"
    assert set(assets) == set(expected["assets"]), "attachment hashes differ"
    for sha, encoded in expected["assets"].items():
        assert assets[sha] == base64.b64decode(encoded, validate=True), "attachment bytes differ"
        assert digest(assets[sha]) == sha, "invalid asset digest"
    assert [entry["sha256"] for entry in manifest["assets"]] == sorted(assets), "asset order differs"
    assert manifest["context"]["sha256"] == digest(canonical(envelope)), "canonical JSON mismatch"
    independently = consume(valid)
    assert independently["envelope"] == envelope, "independent Python reader mismatch"
    assert independently["assets"] == assets, "independent Python binary mismatch"
    assert independently["tool_replay_permitted"] is False, "tool execution must be disabled"

    empty = root / "node-empty.owlpack"
    restored, empty_assets, empty_manifest = unpack_bundle(empty)
    assert restored == expected["empty"] and empty_assets == {}, "empty bundle mismatch"
    assert empty_manifest["assets"] == [], "empty bundle has phantom assets"
    assert consume(empty)["envelope"] == restored, "independent empty bundle mismatch"
    print("PASS: Node -> Python producer reader + independent reader, binary, Unicode, metadata")


if __name__ == "__main__":
    main()
