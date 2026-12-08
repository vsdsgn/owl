"""Explicit offline next-task goal change while preserving all completed text."""
import os
import tempfile
from copy import deepcopy
from pathlib import Path

from .assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from .portable import digest


def retask(input_archive, new_goal, output_archive):
    if not isinstance(new_goal, str) or not new_goal.strip() or len(new_goal) > 10000:
        raise ValueError("a nonempty bounded next goal is required")
    source_path = Path(input_archive)
    if (source_path.is_symlink() or not source_path.is_file() or
            source_path.stat().st_size > MAX_ZIP_BYTES):
        raise ValueError("unsafe next-task source")
    target = Path(output_archive).absolute()
    if (target.exists() or target.is_symlink() or
            not target.parent.is_dir()):
        raise ValueError("next-task output must be a new local file")
    original, assets, _ = unpack_bundle(source_path)
    messages = original["messages"]
    if (assets or original["tool_events"] or original["attachments"] or
            not messages or messages[-1]["role"] != "assistant" or
            any(set(item) != {"role", "content"} for item in messages)):
        raise ValueError("retask requires completed text-only assistant history")
    result = deepcopy(original)
    result["goal"] = new_goal
    fd, temp = tempfile.mkstemp(prefix=".owl-retask-", suffix=".owlpack",
                                dir=target.parent)
    os.close(fd)
    temporary = Path(temp)
    try:
        pack_bundle(result, {}, temporary)
        temporary.chmod(0o600)
        recovered, recovered_assets, _ = unpack_bundle(temporary)
        if recovered_assets or recovered != result:
            raise ValueError("next task failed independent archive verification")
        # Atomic no-clobber publication (unlike pack_bundle's replace).
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "status": "OFFLINE_NEXT_GOAL_PREPARED",
        "old_archive_sha256": digest(source_path.read_bytes()),
        "new_archive_sha256": digest(target.read_bytes()),
        "preserved_messages": len(messages),
        "goal_updated": True,
        "network_calls": 0,
        "native_agent_resumed": False,
        "tools_executed": 0,
        "original_archive_unchanged": True,
    }
