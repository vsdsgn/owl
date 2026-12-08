"""One opt-in live Shunt hook test, with synthetic source and existing GitHub secret.

No real repository source or credential is sent to the provider. No retries.
"""
import datetime
import importlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ab_probe


def main():
    key = os.environ.get("OWL_OPENROUTER_TEST_KEY", "")
    if not key.startswith("sk-or-"):
        raise SystemExit("Existing OpenRouter CI key missing; no POST")
    state = (ab_probe.api("GET", "/api/v1/key", key).get("data") or {})
    limit = state.get("limit")
    remaining = state.get("limit_remaining")
    if (type(limit) not in (int, float) or not 0 < limit <= 50 or
            type(remaining) not in (int, float) or not 0.02 <= remaining <= limit or
            state.get("is_management_key") is True or
            state.get("is_provisioning_key") is True):
        raise SystemExit("OpenRouter key limit/remaining preflight failed; no POST")
    with tempfile.TemporaryDirectory(prefix="shunt-live-synthetic-") as folder:
        root = Path(folder)
        source = root / "synthetic_cache.py"
        body = [
            "class Cache:",
            "    def __init__(self): self.entries = {}",
            "    def cache_key(self, user, region):",
            "        return str(user) + ':' + str(region)",
            "    def get(self, user, region, now):",
            "        saved = self.entries.get(self.cache_key(user, region))",
            "        if not saved: return None",
            "        value, saved_at = saved",
            "        if now - saved_at >= 300: return None",
            "        return value",
            "    def invalidate(self, user, region):",
            "        self.entries.pop(self.cache_key(user, region), None)",
        ]
        body.extend("# test fixture line " + str(i) for i in range(400))
        source.write_text("\n".join(body) + "\n", encoding="utf-8")
        os.environ.update({
            "SHUNT_ALLOWED_ROOT": str(root),
            "SHUNT_PILOT_ENABLED": "1",
            "SHUNT_PILOT_MODE": "route",
            "SHUNT_PILOT_AUTOROUTE": "1",
            "SHUNT_PILOT_NETWORK": "1",
            "SHUNT_OPENROUTER_TEST_KEY": key,
            "SHUNT_MODEL": "google/gemini-3.1-flash-lite",
            "SHUNT_INPUT_USD_PER_MTOK": "0.25",
            "SHUNT_OUTPUT_USD_PER_MTOK": "1.5",
            "SHUNT_MAX_CALL_USD": "0.02",
        })
        shunt = importlib.import_module("shunt")
        hook = importlib.import_module("hook_router")
        event = {"tool_name": "Read", "cwd": str(root),
                 "tool_input": {"file_path": str(source)}}
        # Exactly one attempted POST through the original shunt.online transport.
        verdict = hook.decision(event)
        safe = {
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "fixture_lines": len(body),
            "provider": "OpenRouter",
            "model": os.environ["SHUNT_MODEL"],
            "mode": "route",
            "decision": None,
            "cited_lines_present": False,
            "summary_mentions_cache": False,
            "provider_cost_usd": None,
            "provider_input_tokens": None,
            "provider_output_tokens": None,
            "real_source_files_sent": 0,
            "retries": 0,
        }
        if verdict:
            detail = verdict.get("hookSpecificOutput") or {}
            msg = detail.get("permissionDecisionReason", "")
            safe["decision"] = detail.get("permissionDecision")
            safe["cited_lines_present"] = bool(re.search(r"\bL\d+\b", msg))
            safe["summary_mentions_cache"] = "cache" in msg.lower()
            safe["summary_excerpt"] = msg[:900]
        log_path = shunt.LOG
        if log_path.is_file():
            for line in log_path.read_text().splitlines():
                row = json.loads(line)
                if row.get("event") == "autoroute_success":
                    safe["provider_cost_usd"] = row.get("cost_usd")
                    safe["provider_input_tokens"] = row.get("input_tokens")
                    safe["provider_output_tokens"] = row.get("output_tokens")
        Path("shunt-live-hook-result.json").write_text(json.dumps(safe, indent=2))
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as md:
            md.write("## Live Shunt hook — synthetic file only\n\n")
            for name, value in safe.items():
                if name != "summary_excerpt":
                    md.write("- " + name + ": " + str(value) + "\n")
            md.write("\n### Returned summary (untrusted)\n\n" + safe.get("summary_excerpt", "(no summary)") + "\n")
        if safe["decision"] != "deny" or not safe["cited_lines_present"] or safe["provider_cost_usd"] is None:
            raise RuntimeError("Live hook did not produce a verified delegated result; see artifact")
        print("LIVE_SHUNT_HOOK_VERIFIED; synthetic only; provider accounting saved")


if __name__ == "__main__":
    main()
