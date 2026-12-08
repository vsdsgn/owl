"""Single-pair native Claude Code/Shunt A-B in isolated GitHub Actions.

Only synthetic source. Both Claude Code and Shunt use the same GitHub Actions
OpenRouter secret. Never export or log the credential.
"""
import datetime as dt
import json
import os
import re
import shlex
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHUNT = REPO / "experiments" / "shunt"
LOG = SHUNT / "artifacts" / "events.jsonl"
OUTPUT = REPO / "shunt-native-pair.json"
MAX_CLAUDE_USD = 0.50
CLAUDE_TIMEOUT = 110


def check_auth():
    key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
    if (not key.startswith("sk-or-") or len(key) < 20 or
            os.environ.get("ANTHROPIC_AUTH_TOKEN") != key or
            os.environ.get("ANTHROPIC_BASE_URL") != "https://openrouter.ai/api" or
            os.environ.get("ANTHROPIC_API_KEY") != ""):
        raise RuntimeError("Claude and Shunt must share exactly one scoped OpenRouter token")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise RuntimeError("Auth redirect blocked")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        NoRedirect())
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={"Authorization": "Bearer " + key},
                                 method="GET")
    with opener.open(req, timeout=18) as response:
        state = (json.loads(response.read(100000).decode()) or {}).get("data") or {}
    cap, remaining = state.get("limit"), state.get("limit_remaining")
    if (type(cap) not in (int, float) or not 0 < cap <= 50 or
            type(remaining) not in (int, float) or not 0.25 <= remaining <= cap or
            state.get("is_management_key") is True or
            state.get("is_provisioning_key") is True):
        raise RuntimeError("Provider account cap and remaining credit failed validation")
    return {"cap": cap, "remaining": remaining}


def fixture(root):
    root.mkdir(parents=True)
    path = root / "synthetic_cache.py"
    lines = [
        "class Cache:",
        "    def __init__(self):",
        "        self.entries = {}",
        "    def cache_key(self, user, region):",
        "        return str(user) + ':' + str(region)",
        "    def put(self, user, region, value, now):",
        "        self.entries[self.cache_key(user, region)] = (value, now)",
        "    def get(self, user, region, now):",
        "        record = self.entries.get(self.cache_key(user, region))",
        "        if record is None: return None",
        "        value, stored_at = record",
        "        if now - stored_at >= 300:",
        "            self.invalidate(user, region)",
        "            return None",
        "        return value",
        "    def invalidate(self, user, region):",
        "        self.entries.pop(self.cache_key(user, region), None)",
    ]
    # Real 418-line A/B was slower and costlier with Shunt; test a larger source.
    # This fixture crosses the new default >=900 lines and >=32768 bytes gate.
    lines += ["# synthetic filler %04d for cache read" % i for i in range(2200)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def config(source):
    hook = SHUNT / "hook_router.py"
    if not hook.is_file() or not (SHUNT / "shunt.py").is_file():
        raise RuntimeError("Shunt code missing")
    flags = ["env", "SHUNT_PILOT_ENABLED=1", "SHUNT_PILOT_MODE=route",
             "SHUNT_PILOT_AUTOROUTE=1", "SHUNT_PILOT_NETWORK=1",
             "SHUNT_ALLOWED_ROOT=" + str(source.parent),
             "SHUNT_MODEL=google/gemini-3.1-flash-lite",
             "SHUNT_INPUT_USD_PER_MTOK=0.25",
             "SHUNT_OUTPUT_USD_PER_MTOK=1.50",
             "SHUNT_MAX_CALL_USD=0.02",
             "python3", str(hook)]
    return {"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [
        {"type": "command", "command": shlex.join(flags), "timeout": 45}
    ]}]}}


def result_from_stdout(s):
    for line in reversed(s.splitlines()):
        try:
            obj = json.loads(line)
            if isinstance(obj, dict) and obj.get("type") == "result":
                return obj
        except ValueError:
            continue
    raise ValueError("No JSON result from Claude Code")


def grade(answer):
    t = answer.lower()
    checks = {
        "ttl": "300" in t,
        "key": "user" in t and "region" in t,
        "colon": "colon" in t or "':'" in t or "separator" in t,
        "invalidation": "invalidat" in t or "pop" in t,
        "line_citations": bool(re.search(r"\b(?:L\d+|lines?\s+\d+)\b|\b[\w.-]+\.[A-Za-z]+:\d+\b", answer, re.I)),
    }
    return {"checks": checks, "passed": all(checks.values())}


def new_receipts(start):
    if not LOG.is_file():
        return []
    with LOG.open("rb") as stream:
        stream.seek(start)
        raw = stream.read()
    rows = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if item.get("event") == "online_read":
            rows.append({"cost_usd": item.get("provider_cost"),
                         "input_tokens": item.get("prompt_tokens"),
                         "output_tokens": item.get("completion_tokens")})
    return rows


def run_once(label, source, settings):
    prompt = ("Use Read on the entire synthetic file at " + str(source) +
              ". Describe exactly: cache-key composition, expiration in seconds, "
              "and the operations removing cached entries, with source line numbers. "
              "If a hook supplies a summary, verify from targeted Read if needed. "
              "Use no tools other than Read. Do not edit anything.")
    args = ["claude", "-p", prompt,
            "--model", "haiku", "--max-turns", "5",
            "--max-budget-usd", str(MAX_CLAUDE_USD),
            "--allowedTools", "Read", "--disallowedTools", "Bash,Write,Edit",
            "--add-dir", str(source.parent), "--output-format", "json"]
    if label == "route":
        args += ["--settings", str(settings)]
    starting = LOG.stat().st_size if LOG.is_file() else 0
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="shunt-native-cwd-") as working:
        try:
            result = subprocess.run(args, cwd=working, capture_output=True, text=True,
                                    timeout=CLAUDE_TIMEOUT, check=False)
        except subprocess.TimeoutExpired:
            return {"mode": label, "valid": False, "error": "timeout"}
    elapsed = round((time.monotonic() - began) * 1000)
    row = {"mode": label, "exit_code": result.returncode, "wall_ms": elapsed,
           "router_receipts": new_receipts(starting)}
    try:
        obj = result_from_stdout(result.stdout)
    except ValueError:
        row.update(valid=False, error="missing_result", stderr_excerpt=result.stderr[:400])
        return row
    answer = str(obj.get("result") or "")
    row.update(claude_subtype=obj.get("subtype"),
               claude_is_error=obj.get("is_error"),
               claude_api_error_status=obj.get("api_error_status"),
               claude_terminal_reason=obj.get("terminal_reason"),
               claude_stop_reason=obj.get("stop_reason"),
               claude_message_excerpt=str(obj.get("result") or "")[:400],
               claude_estimated_usd=obj.get("total_cost_usd"),
               claude_duration_ms=obj.get("duration_ms"),
               permission_denials=len(obj.get("permission_denials") or []),
               answer=answer[:1200], **grade(answer))
    router_spend = sum(float(x.get("cost_usd") or 0) for x in row["router_receipts"])
    row["gemini_provider_billed_usd"] = round(router_spend, 8)
    claude_cost = row.get("claude_estimated_usd")
    row["combined_nominal_usd"] = (round(float(claude_cost) + router_spend, 8)
                                    if isinstance(claude_cost, (float, int)) else None)
    row["valid"] = (result.returncode == 0 and not obj.get("is_error")
                    and row["passed"] and (label != "route" or len(row["router_receipts"]) == 1))
    if label == "route" and not row["router_receipts"]:
        row["error"] = "delegation_not_observed"
    return row


def main():
    if not shutil.which("claude"):
        raise RuntimeError("Claude Code must be installed in fresh runner")
    preflight = check_auth()
    report = {"at": dt.datetime.now(dt.timezone.utc).isoformat(),
              "fixture_type": "synthetic", "repeats": 1,
              "key_cap_usd": preflight["cap"],
              "provider_credit_before_usd": preflight["remaining"],
              "modes": [], "conclusion": "INCOMPLETE",
              "caveat": "Claude CLI list-cost is not an OpenRouter invoice; one-pair result is not production proof.",
              "max_claude_usd_per_run": MAX_CLAUDE_USD}
    with tempfile.TemporaryDirectory(prefix="shunt-pair-fixture-") as directory:
        source = fixture(Path(directory) / "fixture")
        report["fixture_lines"] = len(source.read_text().splitlines())
        settings = Path(directory) / "route-settings.json"
        settings.write_text(json.dumps(config(source)))
        try:
            for mode in ("direct", "route"):
                row = run_once(mode, source, settings)
                report["modes"].append(row)
                OUTPUT.write_text(json.dumps(report, indent=2))
        finally:
            OUTPUT.write_text(json.dumps(report, indent=2))
    if len(report["modes"]) == 2 and all(r.get("valid") for r in report["modes"]):
        a, b = report["modes"]
        report["conclusion"] = "SINGLE_PAIR_COMPLETED"
        ca, cb = a.get("combined_nominal_usd"), b.get("combined_nominal_usd")
        report["nominal_savings_pct"] = round((1 - cb / ca) * 100, 2) if ca and cb is not None else None
        report["latency_change_pct"] = round((b["wall_ms"] / a["wall_ms"] - 1) * 100, 2)
    else:
        report["conclusion"] = "INCOMPLETE_OR_QUALITY_FAILURE"
    OUTPUT.write_text(json.dumps(report, indent=2))
    print(json.dumps({"status": report["conclusion"], "modes": [
        {k: r.get(k) for k in ("mode", "valid", "error", "claude_estimated_usd", "gemini_provider_billed_usd", "wall_ms")}
        for r in report["modes"]]}, ensure_ascii=False))
    return 0 if report["conclusion"] == "SINGLE_PAIR_COMPLETED" else 2


if __name__ == "__main__":
    sys.exit(main())
