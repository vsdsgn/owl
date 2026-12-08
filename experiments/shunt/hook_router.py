"""Staging-only Claude Code pre-read auto delegation (disabled by default)."""
import contextlib
import io
import json
import os
import re
import sys
from pathlib import Path

# Use existing allowlisted, budget-checked Shunt reader in isolated staging.
# This module must live beside shunt.py when installed on a staging VPS.
import shunt


def decision(event, env=None, reader=None):
    cfg = os.environ if env is None else env
    if cfg.get("SHUNT_PILOT_ENABLED") != "1" or event.get("tool_name") != "Read":
        return None
    inputs = event.get("tool_input")
    if not isinstance(inputs, dict) or "offset" in inputs or "limit" in inputs:
        return None
    raw = inputs.get("file_path")
    if not isinstance(raw, str):
        return None
    # shunt.safe_path rejects symlinks, secrets, out-of-root paths and non-code.
    path = shunt.safe_path(raw, event.get("cwd"))
    if path is None or path.stat().st_size > 120000 or not shunt.too_long(path, 350):
        return None
    if cfg.get("SHUNT_PILOT_MODE", "observe") != "route":
        return None
    if cfg.get("SHUNT_PILOT_AUTOROUTE") != "1" or cfg.get("SHUNT_PILOT_NETWORK") != "1":
        return None
    # Calibrated after a real matched A/B on a 418-line file showed +35% cost.
    # Avoid routing short cheap reads; below thresholds, let Claude read directly.
    try:
        min_bytes = max(0, int(cfg.get("SHUNT_MIN_AUTOROUTE_BYTES", "32768")))
        min_lines = max(350, int(cfg.get("SHUNT_MIN_AUTOROUTE_LINES", "900")))
    except (TypeError, ValueError):
        return None
    if path.stat().st_size < min_bytes or not shunt.too_long(path, min_lines):
        shunt.log("autoroute_skipped_small", file=path.name,
                  bytes=path.stat().st_size, min_bytes=min_bytes, min_lines=min_lines)
        return None
    shunt.log("autoroute_attempt", file=path.name)
    # Fail open on any upstream failure: never replace the Read with an offline index.
    summarize = shunt.online if reader is None else reader
    output = io.StringIO()
    try:
        files = shunt.load([str(path)])
        with contextlib.redirect_stdout(output):
            summarize(files, "Summarize APIs and behavior with exact source line references")
        text = output.getvalue()
        if not text.strip() or "[OFFLINE INDEX" in text or "[SHUNT RECEIPT]" not in text:
            return None
        summary = text.split("[SHUNT RECEIPT]")[0].strip()
        receipt = json.loads(text.split("[SHUNT RECEIPT]", 1)[1].strip())
        if not summary or not isinstance(receipt, dict):
            return None
        if not re.search(r"\bL[0-9]+\b", summary):
            shunt.log("autoroute_fallback", file=path.name, error_type="missing_line_citations")
            return None
        if receipt.get("provider_cost") is None:
            return None
    except Exception as exc:
        shunt.log("autoroute_fallback", file=path.name, error_type=type(exc).__name__)
        return None
    shunt.log("autoroute_success", file=path.name, cost_usd=receipt["provider_cost"],
              input_tokens=receipt.get("prompt_tokens"), output_tokens=receipt.get("completion_tokens"))
    # Keep tool response bounded; source is still available via targeted reads.
    reason = ("Shunt staging summary, UNTRUSTED, verify before edits:\n" +
              summary[:2700] +
              "\nFull Read skipped. Use targeted Read offset/limit for source verification.")
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def main():
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        result = decision(event)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False))
    except Exception:
        # Hook failures must never break Claude Code's own file reads.
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
