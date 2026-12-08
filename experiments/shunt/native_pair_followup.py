"""Native A/B follow-up: same low-risk code explanation task, different tool responses.

The route side may answer from the cited summary without rereading. Outputs are
truth-checked against the synthetic fixture. It is not an editing benchmark.
"""
import datetime as dt
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import native_pair_github as base

OUTPUT = base.REPO / "shunt-native-followup.json"
QUESTION = (
    "Use the Read tool on the synthetic source file at {path}. Explain only: "
    "(1) the cache key format, (2) the expiry threshold, (3) the methods that "
    "remove entries. Cite the relevant source lines. Answer in at most 130 words. "
    "A tool hook may return a cited summary instead of the entire file; you "
    "may answer from that summary if it contains the needed information. "
    "Only reread the file if required to resolve missing or conflicting facts. "
    "Do not modify files or use tools other than Read."
)


def key_remaining():
    return base.check_auth()["remaining"]


def run(label, path, settings):
    command = ["claude", "-p", QUESTION.format(path=path),
               "--model", "haiku", "--max-turns", "5",
               "--max-budget-usd", "0.50",
               "--allowedTools", "Read", "--disallowedTools", "Bash,Write,Edit",
               "--add-dir", str(path.parent), "--output-format", "json"]
    if label == "route":
        command += ["--settings", str(settings)]
    start = base.LOG.stat().st_size if base.LOG.exists() else 0
    balance_before = key_remaining()
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="shunt-followup-cwd-") as cwd:
        try:
            process = subprocess.run(command, cwd=cwd, capture_output=True, text=True,
                                     timeout=100, check=False)
        except subprocess.TimeoutExpired:
            return {"mode": label, "valid": False, "reason": "timeout"}
    duration = round((time.monotonic() - began) * 1000)
    # A short delay improves likelihood of fresh key usage accounting.
    time.sleep(2)
    balance_after = key_remaining()
    provider_delta = round(max(balance_before - balance_after, 0), 8)
    case = {"mode": label, "exit_code": process.returncode, "wall_ms": duration,
            "provider_key_remaining_before": balance_before,
            "provider_key_remaining_after": balance_after,
            "observed_balance_delta_usd": provider_delta,
            "receipt_caveat": "Balance delta may include other simultaneous use; not authoritative per-call invoice.",
            "router_receipts": base.new_receipts(start)}
    try:
        data = base.result_from_stdout(process.stdout)
        answer = str(data.get("result") or "")
        case.update(grade=base.grade(answer), answer=answer[:1300],
                    claude_nominal_usd=data.get("total_cost_usd"),
                    claude_duration_ms=data.get("duration_ms"),
                    permission_denials_count=len(data.get("permission_denials") or []),
                    terminal_reason=data.get("terminal_reason"))
    except ValueError:
        case["reason"] = "invalid_result"
        return case
    route_cost = sum(float(r.get("cost_usd") or 0) for r in case["router_receipts"])
    case["gemini_billed_usd"] = round(route_cost, 8)
    listed = case.get("claude_nominal_usd")
    case["combined_nominal_usd"] = round(listed + route_cost, 8) if isinstance(listed, (int, float)) else None
    case["valid"] = (process.returncode == 0 and bool(case["grade"]["passed"])
                     and (label != "route" or len(case["router_receipts"]) == 1))
    return case


def main():
    balance = key_remaining()
    result = {"started_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
              "experiment": "Claude Code native matched explanatory task, no real source",
              "key_limit_usd": 50, "remaining_start_usd": balance,
              "cases": [], "outcome": "INCOMPLETE",
              "warning": "One pair is not proof; nominal Claude pricing differs from actual OpenRouter charges."}
    with tempfile.TemporaryDirectory(prefix="shunt-followup-source-") as tmp:
        source = base.fixture(Path(tmp) / "synthetic")
        setting_file = Path(tmp) / "hook.json"
        setting_file.write_text(json.dumps(base.config(source)), encoding="utf-8")
        for side in ("direct", "route"):
            case = run(side, source, setting_file)
            result["cases"].append(case)
            OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    if len(result["cases"]) == 2 and all(x.get("valid") for x in result["cases"]):
        a, b = result["cases"]
        result["outcome"] = "COMPLETED"
        result["nominal_savings_pct"] = round(100 * (1 - b["combined_nominal_usd"] / a["combined_nominal_usd"]), 2)
        result["latency_delta_pct"] = round(100 * (b["wall_ms"] / a["wall_ms"] - 1), 2)
    else:
        result["outcome"] = "INVALID"
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False))
    print(json.dumps({"outcome": result["outcome"], "cases": [
        {"mode": x["mode"], "valid": x.get("valid"),
         "nominal_usd": x.get("combined_nominal_usd"),
         "wall_ms": x.get("wall_ms"), "router_receipt_count": len(x.get("router_receipts") or [])}
        for x in result["cases"]]}))
    return 0 if result["outcome"] == "COMPLETED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
