"""Strictly validate a supported OWL archive before signing or verifying it.

This selector does not extract files or execute tools. It accepts the original
two-entry v1 archive and the newer content-addressed v2 asset bundle.
"""
from pathlib import Path
import zipfile

from .assets import HEADER as BUNDLE_MANIFEST, MAX_ZIP_BYTES, unpack_bundle
from .portable import MANIFEST as V1_MANIFEST, PAYLOAD, unpack


def validate_supported_archive(source):
    """Return a format label, or fail closed on malformed/unknown archives."""
    source = Path(source)
    if source.stat().st_size > MAX_ZIP_BYTES:
        raise ValueError("OWL archive exceeds maximum supported size")
    with zipfile.ZipFile(source) as archive:
        infos = archive.infolist()
        if len(infos) > 34:
            raise ValueError("too many OWL archive entries")
        names = [info.filename for info in infos]
    if len(names) == 2 and set(names) == {V1_MANIFEST, PAYLOAD}:
        unpack(source)
        return "owl-bootstrap-v1"
    if BUNDLE_MANIFEST in names:
        unpack_bundle(source)
        return "owl-asset-bundle-v2"
    raise ValueError("unsupported OWL archive; refusing to sign or verify")
